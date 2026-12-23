"""The site's API: the saved sample receipts and reports, read-only.

Never imports the model gateway or the CORD loader: opening a sample costs nothing, and pyarrow is not deployed.
Usage: uv run uvicorn tally.api:app --port 8000 (with DATABASE_URL set)
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel

from tally.receipt import DoubtReason, FieldName, Outcome, ReceiptFields
from tally.storage import SavedReport, database_url, list_reports, list_samples, load_image, load_sample
from tally.threshold import THRESHOLD

# Samples and reports change only when they are saved again: 5 minutes in the browser, a day at Vercel's edge, so most
# visitors never wake the database.
CACHED = {"Cache-Control": "public, max-age=300, s-maxage=86400"}


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    database_url()
    yield


app = FastAPI(title="Tally", lifespan=_lifespan)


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


def _unknown(receipt_id: str) -> HTTPException:
    return HTTPException(404, f"There is no sample receipt {receipt_id}.")
