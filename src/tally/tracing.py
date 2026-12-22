"""Tracing: one Langfuse trace per receipt, one observation in it per model call, sent as a plain OpenTelemetry POST.

Never sent: the image. Without LANGFUSE_PUBLIC_KEY nothing is sent at all.
"""

import hashlib
import json
import os
import secrets
import sys
import time
from typing import Any

import httpx

TRACE_TIMEOUT_SECONDS = 10

http = httpx.Client(timeout=TRACE_TIMEOUT_SECONDS)


def trace_id(image: bytes) -> str:
    """The receipt's trace id, made from its image so that all its calls sit in one trace."""
    return hashlib.sha256(image).hexdigest()[:32]


def trace_call(trace: str, answer: str, call: dict[str, Any]) -> None:
    """Send one model call, given its line in the call log.

    A failed send loses that trace, never the run. Half-set keys do stop the run: a public key without
    LANGFUSE_SECRET_KEY or LANGFUSE_BASE_URL is a KeyError.
    """
    public_key = os.environ.get("LANGFUSE_PUBLIC_KEY")
    if not public_key:
        return
    ended = time.time_ns()
    attributes = {
        "langfuse.observation.type": "generation",
        "langfuse.observation.model.name": call["model"],
        "langfuse.observation.output": answer,
        # Hidden thinking is billed as output but shows only in the total.
        "langfuse.observation.usage_details": json.dumps(
            {"input": call["prompt_tokens"], "output": call["total_tokens"] - call["prompt_tokens"]}
        ),
        # The Rupees really paid: Langfuse's own USD cost comes from its price list, not aicredits.in's.
        "langfuse.observation.metadata.cost_inr": str(call.get("cost")),
        "langfuse.observation.metadata.request_hash": call["request_hash"],
    }
    span = {
        "traceId": trace,
        "spanId": secrets.token_hex(8),
        "name": "model call",
        "kind": 3,  # OpenTelemetry's "client": a call to another service
        "startTimeUnixNano": str(ended - int(call["latency_seconds"] * 1e9)),
        "endTimeUnixNano": str(ended),
        "attributes": [{"key": key, "value": {"stringValue": value}} for key, value in attributes.items()],
    }
    try:
        response = http.post(
            f"{os.environ['LANGFUSE_BASE_URL'].rstrip('/')}/api/public/otel/v1/traces",
            json={"resourceSpans": [{"scopeSpans": [{"spans": [span]}]}]},
            auth=(public_key, os.environ["LANGFUSE_SECRET_KEY"]),
            headers={"x-langfuse-ingestion-version": "4"},  # without it a trace can take 10 minutes to show up
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        sys.stderr.write(f"trace lost for {call['model']} {call['request_hash']}: {error}\n")
