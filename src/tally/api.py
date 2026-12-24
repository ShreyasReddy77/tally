"""The site's API: the saved sample receipts and reports, read-only, and the review queue each visitor works on alone.

Never imports the model gateway or the CORD loader: opening a sample costs nothing, and pyarrow is not deployed.
Usage: uv run uvicorn tally.api:app --port 8000 (with DATABASE_URL set)
"""

import re
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Self

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, model_validator

from tally.receipt import AMOUNT_FIELDS, AuditEvent, Decision, DoubtReason, FieldBox, FieldName, Outcome, ReceiptFields
from tally.review import changes, doubtful_items
from tally.rules import broken_rules
from tally.storage import (
    Sample,
    SavedReport,
    database_url,
    decide,
    list_audit_events,
    list_reports,
    list_samples,
    load_boxes,
    load_image,
    load_reviews,
    load_sample,
    undo,
)
from tally.threshold import THRESHOLD

# Samples and reports change only when they are saved again: 5 minutes in the browser, a day at Vercel's edge, so most
# visitors never wake the database.
CACHED = {"Cache-Control": "public, max-age=300, s-maxage=86400"}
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
async def _keep_reviews_private(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """No cache may hold one visitor's copy and serve it to another. Here, so that the error answers get it too."""
    response = await call_next(request)
    if request.url.path.startswith("/api/review"):
        response.headers["Cache-Control"] = "private, no-store"
    return response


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


class SampleReceipt(BaseModel):
    """One sample receipt's page: what was read, how sure Tally is of each field, and what became of the receipt."""

    receipt_id: str
    fields: ReceiptFields
    confidence: dict[FieldName, float]
    doubtful: dict[FieldName, list[DoubtReason]]
    outcome: Outcome
    score: float
    threshold: float
    mismatched_fields: list[FieldName]  # wrong against CORD's label


class ReviewSummary(BaseModel):
    """One receipt in the visitor's review queue."""

    receipt_id: str
    total: int | None  # whole Rupiah, with the visitor's edit
    doubtful_fields: int
    decision: Decision | None


class ReviewReceipt(BaseModel):
    """One receipt on the review screen: what Tally read and doubts, and the visitor's own copy of the fields."""

    receipt_id: str
    read: ReceiptFields
    fields: ReceiptFields  # as the visitor last saved them, else the same as `read`
    doubtful: dict[FieldName, list[DoubtReason]]
    doubtful_items: list[int]  # places in `read.line_items`, from 0
    boxes: list[FieldBox]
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
            outcome=sample.verdict.outcome,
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
    verdict = sample.verdict
    return SampleReceipt(
        receipt_id=receipt_id,
        fields=verdict.fields,
        confidence=verdict.confidence,
        doubtful=verdict.doubtful,
        outcome=verdict.outcome,
        score=verdict.score,
        threshold=THRESHOLD,
        mismatched_fields=sample.mismatched_fields,
    )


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


@app.get("/api/review")
def get_review_queue(visitor: Visitor) -> list[ReviewSummary]:
    """The shared samples with this visitor's reviews laid over them: looking saves nothing."""
    reviews = load_reviews(visitor) if visitor else {}
    queue = []
    for sample in list_samples():
        if sample.verdict.outcome == "review queue":
            review = reviews.get(sample.receipt_id)
            queue.append(
                ReviewSummary(
                    receipt_id=sample.receipt_id,
                    total=(review or sample.verdict).fields.total,
                    doubtful_fields=len(sample.verdict.doubtful),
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
    verdict = _load_queued(receipt_id).verdict
    review = load_reviews(visitor).get(receipt_id) if visitor else None
    return ReviewReceipt(
        receipt_id=receipt_id,
        read=verdict.fields,
        fields=(review or verdict).fields,
        doubtful=verdict.doubtful,
        doubtful_items=doubtful_items(verdict),
        boxes=load_boxes(receipt_id),
        decision=review.decision if review else None,
    )


@app.post("/api/review/check")
def check_edited_fields(fields: EditedFields) -> dict[FieldName, list[DoubtReason]]:
    """The validation rules on fields still being edited. Nothing is saved."""
    return broken_rules(fields)


@app.post("/api/review/{receipt_id}/decision", status_code=204)
def post_decision(receipt_id: str, review: ReviewDecision, visitor: Visitor, response: Response) -> None:
    """Approve or reject with the visitor's fields. Their first save makes their sandbox."""
    sample = _load_queued(receipt_id)
    # The rules may still fail: a shop's own sums can be wrong. But a claim with no amount is no claim.
    if review.decision == "approve" and "malformed" in broken_rules(review.fields).get("total", []):
        raise HTTPException(422, "A receipt needs a total above 0 to be approved.")
    visitor = visitor or secrets.token_hex(16)
    edits = changes(sample.verdict.fields, review.fields)
    if not decide(visitor, receipt_id, review.decision, review.fields, edits):
        raise HTTPException(409, f"{receipt_id} is already decided.")
    _remember(visitor, response)


@app.post("/api/review/{receipt_id}/undo", status_code=204)
def post_undo(receipt_id: str, visitor: Visitor, response: Response) -> None:
    """Put a decided receipt back in the visitor's queue, their edits kept."""
    _load_queued(receipt_id)
    if visitor is None or not undo(visitor, receipt_id):
        raise HTTPException(409, f"There is no decision on {receipt_id} to undo.")
    _remember(visitor, response)


def _load_queued(receipt_id: str) -> Sample:
    sample = load_sample(receipt_id)
    if sample is None or sample.verdict.outcome != "review queue":
        raise HTTPException(404, f"{receipt_id} is not in the review queue.")
    return sample


def _remember(visitor: str, response: Response) -> None:
    response.set_cookie(
        "tally_visitor", visitor, max_age=SANDBOX_SECONDS, path="/api", secure=True, httponly=True, samesite="lax"
    )


def _unknown(receipt_id: str) -> HTTPException:
    return HTTPException(404, f"There is no sample receipt {receipt_id}.")
