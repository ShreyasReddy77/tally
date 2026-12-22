"""The model gateway, the one way in to every model.

Hides the allowed list (any other model is refused, so a typo can't pick an expensive one), a cache by request hash
(a re-run costs nothing), pacing to the provider's limit, a log of tokens, cost and latency, and tracing. Every
model is reached through aicredits.in, an OpenAI-compatible reseller paid from prepaid credit, so spending stops when
it does.
"""

import base64
import hashlib
import json
import os
import threading
import time
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image
from pydantic import BaseModel

from tally import DATA_DIR, tracing

CACHE_DIR = DATA_DIR / "cache"
BASE_URL = "https://api.aicredits.in/v1"
KEY_ENV = "AICREDITS_API_KEY"  # name of the .env variable holding the key
# Checked and priced one by one before they are added (MODELS.md).
ALLOWED_MODELS = {"google/gemini-3.5-flash-lite", "anthropic/claude-haiku-5.5", "google/gemini-3.8-flash"}
SECONDS_BETWEEN_CALLS = 1.0  # 60 requests a minute, from its /credits endpoint (22 Dec 2026)
# The provider holds the price of the longest possible answer while a call runs. Without a cap a few calls at once
# held the whole balance and the rest got 402 "insufficient balance" (NOTES.md, 22 Dec 2026).
MAX_ANSWER_TOKENS = 8000
JPEG_QUALITY = 90
REQUEST_TIMEOUT_SECONDS = 120
# Providers answer "busy" (429/503), fail at the gateway (502/504), time out or drop the connection, often and briefly:
# wait and try again before giving up the run.
BUSY_STATUSES = {429, 502, 503, 504}
RETRY_WAITS_SECONDS = (15, 60, 180)

http = httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS)
_lock = threading.Lock()  # the runner checks several receipts at once: guards the pacing slot and the call log
_next_call = 0.0


def ask[Answer: BaseModel](model: str, prompt: str, image: bytes, answer_shape: type[Answer]) -> Answer:
    """Ask an allowed model about one image and get its answer in `answer_shape`, from the cache when asked before."""
    if model not in ALLOWED_MODELS:
        raise ValueError(f"{model} is not on the allowed list in llm.py; add it only with its price checked (T4).")
    body = request_body(model, prompt, image, answer_shape)
    request_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
    cached = CACHE_DIR / f"{request_hash}.json"
    if not cached.exists():
        _call_provider(model, body, request_hash, cached, tracing.trace_id(image))
    answer = json.loads(cached.read_text(encoding="utf-8"))["answer"]
    return answer_shape.model_validate_json(answer)


def request_body(model: str, prompt: str, image: bytes, answer_shape: type[BaseModel]) -> dict[str, object]:
    """Exactly what the provider is sent. The cache key and the setup hash are both built from it."""
    return {
        "model": model,
        "max_tokens": MAX_ANSWER_TOKENS,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": _data_url(_as_jpeg(image))}},
                ],
            }
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": answer_shape.__name__, "schema": answer_shape.model_json_schema()},
        },
    }


def _call_provider(model: str, body: dict[str, object], request_hash: str, cached: Path, trace: str) -> None:
    """One paced provider call; caches the raw answer, logs its tokens, cost, latency and end reason, then traces it."""
    key = os.environ.get(KEY_ENV)
    if not key:
        raise RuntimeError(f"{KEY_ENV} is not set; run with `uv run --env-file .env ...`.")

    for retry_wait in (*RETRY_WAITS_SECONDS, None):
        _wait_for_slot()
        started = time.monotonic()  # latency counts the answering call only, not the busy waits
        try:
            response = http.post(
                f"{BASE_URL}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {key}"},
            )
        except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError):
            if retry_wait is None:
                raise
            time.sleep(retry_wait)
            continue
        if response.status_code not in BUSY_STATUSES or retry_wait is None:
            break
        time.sleep(retry_wait)
    response.raise_for_status()
    latency_seconds = round(time.monotonic() - started, 2)
    reply = response.json()
    choice = reply["choices"][0]
    answer = choice["message"].get("content")  # a paid reply without one is cached too, never paid twice

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    # The raw answer is cached even if it fails the shape: it is what the model said, and a re-run costs no quota.
    partial = cached.with_suffix(".part")
    partial.write_text(json.dumps({"model": model, "answer": answer, "usage": reply["usage"]}), encoding="utf-8")
    partial.replace(cached)  # a crash mid-write never leaves a cut-off cache file
    log_line = {
        "request_hash": request_hash,
        "model": model,
        "latency_seconds": latency_seconds,
        "finish_reason": choice.get("finish_reason"),  # tells an answer cut off at MAX_ANSWER_TOKENS from a full one
        **reply["usage"],
    }
    with _lock, (CACHE_DIR / "calls.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(log_line) + "\n")
    tracing.trace_call(trace, answer, log_line)


def _wait_for_slot() -> None:
    """Hold this call until SECONDS_BETWEEN_CALLS after the one before it, across threads."""
    global _next_call
    with _lock:
        slot = max(time.monotonic(), _next_call)
        _next_call = slot + SECONDS_BETWEEN_CALLS
    time.sleep(max(0.0, slot - time.monotonic()))


def _as_jpeg(image: bytes) -> bytes:
    """The same image at full size as a JPEG: the provider refuses messages over 5 MiB, and CORD v2 PNGs reach 11."""
    jpeg = BytesIO()
    with Image.open(BytesIO(image)) as photo:
        photo.convert("RGB").save(jpeg, "JPEG", quality=JPEG_QUALITY)
    return jpeg.getvalue()


def _data_url(jpeg: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
