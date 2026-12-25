"""The site's API: the saved sample receipts and reports, read-only, and what each visitor has alone: their uploads and
their review queue.

Only sending an upload calls a model. Never imports the CORD loader: pyarrow is not deployed.
Usage: uv run uvicorn tally.api:app --port 8000 (with DATABASE_URL set)
"""

import re
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Self

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, model_validator

from tally.receipt import (
    AMOUNT_FIELDS,
    AuditEvent,
    Decision,
    DoubtReason,
    FieldBox,
    FieldName,
    Outcome,
    ReceiptFields,
    Verdict,
)
from tally.review import changes, doubtful_items
from tally.rules import broken_rules
from tally.storage import (
    DuplicateReport,
    Sample,
    SavedReport,
    Upload,
    UploadsLeft,
    database_url,
    decide,
    delete_expired,
    list_audit_events,
    list_reports,
    list_samples,
    list_uploads,
    load_boxes,
    load_duplicate_report,
    load_image,
    load_reviews,
    load_sample,
    load_upload,
    load_upload_image,
    undo,
    uploads_left,
)
from tally.threshold import THRESHOLD
from tally.upload import read_upload

# Samples and reports change only when they are saved again: 5 minutes in the browser, a day at Vercel's edge, so most
# visitors never wake the database.
CACHED = {"Cache-Control": "public, max-age=300, s-maxage=86400"}
# No cache may hold one visitor's copy and serve it to another.
PRIVATE = {"Cache-Control": "private, no-store"}
PRIVATE_PATHS = ("/api/review", "/api/uploads", "/api/cleanup")
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
TOO_LARGE = "This file is over 2 MB. Crop the photo to the receipt, or save it smaller, and try again."
SANDBOX_SECONDS = 7 * 24 * 60 * 60  # how long a visitor's browser keeps the way to their sandbox, from the last save
# Far above any dev receipt: they keep a stranger from filling the database with one request.
MAX_ITEMS = 100
MAX_NAME_LENGTH = 200
MAX_AMOUNT = 999_999_999_999


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    database_url()
    yield


app = FastAPI(title="Tally", lifespan=_lifespan)


@app.middleware("http")
async def _keep_sandboxes_private(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Here and not in the routes, so that the error answers get it too."""
    response = await call_next(request)
    if request.url.path.startswith(PRIVATE_PATHS):
        response.headers.update(PRIVATE)
    return response


@app.exception_handler(Exception)
async def _hide_our_mistake(_: Request, __: Exception) -> Response:
    """A 500 in the form of every other refusal. It is made outside the middleware, so it brings its own header."""
    return JSONResponse({"detail": "Something went wrong at Tally. Try again later."}, 500, PRIVATE)


@app.exception_handler(RequestValidationError)
async def _refuse_the_body(_: Request, error: RequestValidationError) -> Response:
    """A 422 that says the first thing wrong in one string, like every other refusal.

    Without the body sent: FastAPI repeats it, and crashes on a NaN or on half an emoji in it.
    """
    problem = error.errors()[0]
    place = ".".join(str(part) for part in problem["loc"])
    return JSONResponse({"detail": f"{place}: {problem['msg'].removeprefix('Value error, ')}"}, 422)


def _known_visitor(tally_visitor: Annotated[str | None, Cookie()] = None) -> str | None:
    """The visitor their cookie names. A value this API never made counts as no cookie."""
    return tally_visitor if tally_visitor and re.fullmatch("[0-9a-f]{32}", tally_visitor) else None


Visitor = Annotated[str | None, Depends(_known_visitor)]


class SampleSummary(BaseModel):
    """One sample receipt on the list page."""

    receipt_id: str
    outcome: Outcome
    total: int | None  # whole Rupiah
    doubtful_fields: int


class ReadReceipt(BaseModel):
    """One receipt's page: what was read, how sure Tally is of each field, and what became of the receipt."""

    receipt_id: str
    fields: ReceiptFields
    confidence: dict[FieldName, float]
    doubtful: dict[FieldName, list[DoubtReason]]
    outcome: Outcome
    score: float
    threshold: float


class SampleReceipt(ReadReceipt):
    mismatched_fields: list[FieldName]  # wrong against CORD's label


class UploadReceipt(ReadReceipt):
    near_duplicate_of: str | None  # the earlier upload it repeats


class UploadSummary(BaseModel):
    """One of the visitor's uploads. Without an outcome it is still being read."""

    receipt_id: str
    at: datetime
    calls: int  # model calls started
    outcome: Outcome | None
    total: int | None  # whole Rupiah
    near_duplicate_of: str | None


class Uploads(UploadsLeft):
    uploads: list[UploadSummary]  # newest first


class ReviewSummary(BaseModel):
    """One receipt in the visitor's review queue."""

    receipt_id: str
    total: int | None  # whole Rupiah, with the visitor's edit
    doubtful_fields: int
    near_duplicate_of: str | None  # None for every sample
    decision: Decision | None


class ReviewReceipt(BaseModel):
    """One receipt on the review screen: what Tally read and doubts, and the visitor's own copy of the fields."""

    receipt_id: str
    read: ReceiptFields
    fields: ReceiptFields  # as the visitor last saved them, else the same as `read`
    doubtful: dict[FieldName, list[DoubtReason]]
    doubtful_items: list[int]  # places in `read.line_items`, from 0
    boxes: list[FieldBox]
    near_duplicate_of: str | None  # None for every sample
    decision: Decision | None


class EditedFields(ReceiptFields):
    """The fields a visitor sends. `ReceiptFields` itself is in the setup hash, so the limits sit here."""

    @model_validator(mode="after")
    def _is_the_size_of_a_receipt(self) -> Self:
        if any(re.search("[\ud800-\udfff]", item.name) for item in self.line_items):
            raise ValueError("An item's name holds half a character.")  # once saved, it could not be sent back
        numbers = [getattr(self, amount) for amount in AMOUNT_FIELDS]
        numbers += [number for item in self.line_items for number in (item.quantity, item.price)]
        if (
            len(self.line_items) > MAX_ITEMS
            or any(len(item.name) > MAX_NAME_LENGTH for item in self.line_items)
            or any(abs(number or 0) > MAX_AMOUNT for number in numbers)
        ):
            raise ValueError(
                f"A receipt has at most {MAX_ITEMS} items, names of {MAX_NAME_LENGTH} characters and 12-digit amounts."
            )
        return self


class ReviewDecision(BaseModel):
    decision: Decision
    fields: EditedFields


@app.get("/api/samples")
def get_samples(response: Response) -> list[SampleSummary]:
    samples = list_samples()
    if samples:  # an empty list kept for a day would hide the first seed
        response.headers.update(CACHED)
    return [
        SampleSummary(
            receipt_id=sample.receipt_id,
            outcome=_outcome(sample.verdict, near_duplicate_of=None),
            total=sample.verdict.fields.total,
            doubtful_fields=len(sample.verdict.doubtful),
        )
        for sample in samples
    ]


@app.get("/api/samples/{receipt_id}")
def get_sample(receipt_id: str, response: Response) -> SampleReceipt:
    sample = load_sample(receipt_id)
    if sample is None:
        raise _unknown(receipt_id)
    response.headers.update(CACHED)
    read = _read_receipt(receipt_id, sample.verdict, near_duplicate_of=None)
    return SampleReceipt(**read.model_dump(), mismatched_fields=sample.mismatched_fields)


@app.get("/api/samples/{receipt_id}/image")
def get_sample_image(receipt_id: str) -> Response:
    image = load_image(receipt_id)
    if image is None:
        raise _unknown(receipt_id)
    return Response(image, media_type="image/jpeg", headers=CACHED)


@app.get("/api/reports")
def get_reports(response: Response) -> list[SavedReport]:
    reports = list_reports()
    if reports:  # an empty list kept for a day would hide the first save
        response.headers.update(CACHED)
    return reports


@app.get("/api/duplicates")
def get_duplicates(response: Response) -> DuplicateReport:
    """How well the near-duplicate check did when it was measured."""
    report = load_duplicate_report()
    if report is None:
        raise HTTPException(404, "The near-duplicate check has no saved measurement yet.")
    response.headers.update(CACHED)
    return report


@app.get("/api/uploads")
def get_uploads(visitor: Visitor, response: Response) -> Uploads:
    """Makes the sandbox before anything is sent: else two quick taps would be two visitors, and paid for twice."""
    visitor = visitor or secrets.token_hex(16)
    _remember(visitor, response)
    return Uploads(uploads=[_summary(upload) for upload in list_uploads(visitor)], **uploads_left().model_dump())


async def _sent_file(request: Request) -> bytes:
    """The request's body, given up as soon as it is too large, whatever its Content-Length says."""
    file = bytearray()
    async for piece in request.stream():
        file += piece
        if len(file) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, TOO_LARGE)
    return bytes(file)


@app.post("/api/uploads", responses={202: {"model": UploadSummary}})
def post_upload(file: Annotated[bytes, Depends(_sent_file)], visitor: Visitor, response: Response) -> UploadSummary:
    """Read a photo sent as the body. 202 while the same photo, sent before, is still being read.

    Not `async`: it runs in a thread of its own, so the reading ends and is saved even when the visitor has left.
    """
    visitor = visitor or secrets.token_hex(16)
    upload = read_upload(visitor, file)
    _remember(visitor, response)
    if upload.verdict is None:
        response.status_code = 202
    return _summary(upload)


@app.get("/api/uploads/{receipt_id}")
def get_upload(receipt_id: str, visitor: Visitor) -> UploadReceipt:
    upload = load_upload(visitor, receipt_id) if visitor else None
    if upload is None or upload.verdict is None:
        raise _unknown_upload(receipt_id)
    read = _read_receipt(receipt_id, upload.verdict, upload.near_duplicate_of)
    return UploadReceipt(**read.model_dump(), near_duplicate_of=upload.near_duplicate_of)


@app.get("/api/uploads/{receipt_id}/image")
def get_upload_image(receipt_id: str, visitor: Visitor) -> Response:
    image = load_upload_image(visitor, receipt_id) if visitor else None
    if image is None:
        raise _unknown_upload(receipt_id)
    return Response(image, media_type="image/jpeg")


@app.get("/api/cleanup", status_code=204)
def get_cleanup() -> None:
    """Called every night by Vercel's cron job, which can only GET. Open to all: it only ever does what is due."""
    delete_expired()


@app.get("/api/review")
def get_review_queue(visitor: Visitor) -> list[ReviewSummary]:
    """The visitor's uploads, then the shared samples, with their reviews laid over them: looking saves nothing."""
    reviews = load_reviews(visitor) if visitor else {}
    receipts: list[Upload | Sample] = [*(list_uploads(visitor) if visitor else []), *list_samples()]
    queue = []
    for receipt in receipts:
        verdict, near_duplicate_of = receipt.verdict, _near_duplicate_of(receipt)
        if verdict and _outcome(verdict, near_duplicate_of) == "review queue":
            review = reviews.get(receipt.receipt_id)
            queue.append(
                ReviewSummary(
                    receipt_id=receipt.receipt_id,
                    total=(review or verdict).fields.total,
                    doubtful_fields=len(verdict.doubtful),
                    near_duplicate_of=near_duplicate_of,
                    decision=review.decision if review else None,
                )
            )
    return queue


@app.get("/api/review/audit")  # above the next route, which would take "audit" for a receipt
def get_audit_log(visitor: Visitor) -> list[AuditEvent]:
    """Every decision and undo of this visitor, newest first."""
    return list_audit_events(visitor) if visitor else []


@app.get("/api/review/{receipt_id}")
def get_review_receipt(receipt_id: str, visitor: Visitor) -> ReviewReceipt:
    verdict, near_duplicate_of = _load_queued(receipt_id, visitor)
    review = load_reviews(visitor).get(receipt_id) if visitor else None
    return ReviewReceipt(
        receipt_id=receipt_id,
        read=verdict.fields,
        fields=(review or verdict).fields,
        doubtful=verdict.doubtful,
        doubtful_items=doubtful_items(verdict),
        boxes=load_boxes(receipt_id),
        near_duplicate_of=near_duplicate_of,
        decision=review.decision if review else None,
    )


@app.post("/api/review/check")
def check_edited_fields(fields: EditedFields) -> dict[FieldName, list[DoubtReason]]:
    """The validation rules on fields still being edited. Nothing is saved."""
    return broken_rules(fields)


@app.post("/api/review/{receipt_id}/decision", status_code=204)
def post_decision(receipt_id: str, review: ReviewDecision, visitor: Visitor, response: Response) -> None:
    """Approve or reject with the visitor's fields. Their first save makes their sandbox."""
    verdict, _ = _load_queued(receipt_id, visitor)
    # The rules may still fail: a shop's own sums can be wrong. But a claim with no amount is no claim.
    if review.decision == "approve" and "malformed" in broken_rules(review.fields).get("total", []):
        raise HTTPException(422, "A receipt needs a total above 0 to be approved.")
    visitor = visitor or secrets.token_hex(16)
    edits = changes(verdict.fields, review.fields)
    if not decide(visitor, receipt_id, review.decision, review.fields, edits):
        raise HTTPException(409, f"{receipt_id} is already decided.")
    _remember(visitor, response)


@app.post("/api/review/{receipt_id}/undo", status_code=204)
def post_undo(receipt_id: str, visitor: Visitor, response: Response) -> None:
    """Put a decided receipt back in the visitor's queue, their edits kept."""
    _load_queued(receipt_id, visitor)
    if visitor is None or not undo(visitor, receipt_id):
        raise HTTPException(409, f"There is no decision on {receipt_id} to undo.")
    _remember(visitor, response)


def _load_queued(receipt_id: str, visitor: str | None) -> tuple[Verdict, str | None]:
    """The verdict on a sample or on this visitor's own upload, and the earlier upload it repeats. Another visitor's is as
    unknown as one that never was."""
    receipt = load_sample(receipt_id) or (load_upload(visitor, receipt_id) if visitor else None)
    if receipt and receipt.verdict:
        near_duplicate_of = _near_duplicate_of(receipt)
        if _outcome(receipt.verdict, near_duplicate_of) == "review queue":
            return receipt.verdict, near_duplicate_of
    raise HTTPException(404, f"{receipt_id} is not in the review queue.")


def _near_duplicate_of(receipt: Sample | Upload) -> str | None:
    """A sample is nobody's claim, so it repeats none."""
    return receipt.near_duplicate_of if isinstance(receipt, Upload) else None


def _outcome(verdict: Verdict, near_duplicate_of: str | None) -> Outcome:
    """What becomes of a receipt: a near-duplicate waits for a person however sure Tally is of its fields, since an approval
    would pay the claim twice. Every route takes the outcome from here, never from the verdict."""
    return "review queue" if near_duplicate_of else verdict.outcome


def _read_receipt(receipt_id: str, verdict: Verdict, near_duplicate_of: str | None) -> ReadReceipt:
    return ReadReceipt(
        receipt_id=receipt_id,
        fields=verdict.fields,
        confidence=verdict.confidence,
        doubtful=verdict.doubtful,
        outcome=_outcome(verdict, near_duplicate_of),
        score=verdict.score,
        threshold=THRESHOLD,
    )


def _summary(upload: Upload) -> UploadSummary:
    verdict = upload.verdict
    return UploadSummary(
        receipt_id=upload.receipt_id,
        at=upload.at,
        calls=upload.calls,
        outcome=_outcome(verdict, upload.near_duplicate_of) if verdict else None,
        total=verdict.fields.total if verdict else None,
        near_duplicate_of=upload.near_duplicate_of,
    )


def _remember(visitor: str, response: Response) -> None:
    response.set_cookie(
        "tally_visitor", visitor, max_age=SANDBOX_SECONDS, path="/api", secure=True, httponly=True, samesite="lax"
    )


def _unknown(receipt_id: str) -> HTTPException:
    return HTTPException(404, f"There is no sample receipt {receipt_id}.")


def _unknown_upload(receipt_id: str) -> HTTPException:
    return HTTPException(404, f"There is no upload {receipt_id}.")
