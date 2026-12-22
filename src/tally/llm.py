"""The model gateway, the one way in to every model.

Hides the free list (any other model is refused, so nothing can charge money), a cache by request hash (a re-run
spends no quota), pacing to the free limits, and a log of tokens and latency. Providers are reached through their
OpenAI-compatible chat endpoint, so a new provider is a base URL, not new code.
"""

import base64
import hashlib
import json
import os
import time
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image
from pydantic import BaseModel

from tally import DATA_DIR

CACHE_DIR = DATA_DIR / "cache"
REQUEST_TIMEOUT_SECONDS = 120
# Free tiers answer "busy" (429/503), fail at the gateway (502/504) or time out, often and briefly: wait and try
# again before giving up the run.
BUSY_STATUSES = {429, 502, 503, 504}
RETRY_WAITS_SECONDS = (15, 60, 180)
# Munito refuses a larger image with a 400. Undocumented: 9.81 MiB was read, 10.17 MiB refused (NOTES.md, 22 Dec 2026).
MAX_IMAGE_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class Provider:
    base_url: str
    key_env: str  # name of the .env variable holding the key


@dataclass(frozen=True)
class FreeModel:
    provider: Provider
    seconds_between_calls: float


GOOGLE = Provider("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY")
MUNITO = Provider("https://api.munito.ai/inference/v1", "MUNITO_API_KEY")

# Only models with a free tier, keyed by the provider's model id. MODELS.md says where each limit comes from.
FREE_MODELS = {
    # 20 req/day binds long before any per-minute limit (MODELS.md); 6 s keeps the votes gentle.
    "gemini-3.8-flash": FreeModel(GOOGLE, seconds_between_calls=6),
    # Munito free tier: 200 req/min, 2M tokens/day (docs.munito.ai, 21 Dec 2026). shortcut: 1 s is gentler than the
    # limit because free calls run on spare capacity; tighten it if the dev run is slow on this reader.
    "deepseek-ai/deepseek-v4.1-flash-1017": FreeModel(MUNITO, seconds_between_calls=1),
    # 15 req/min, 250K tokens/min, 500 req/day (AI Studio rate-limit page, 21 Dec 2026).
    "gemini-3.5-flash-lite": FreeModel(GOOGLE, seconds_between_calls=4),
}

http = httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS)
_last_call: dict[str, float] = {}


def ask[Answer: BaseModel](model: str, prompt: str, image: bytes, answer_shape: type[Answer]) -> Answer:
    """Ask a free model about one image and get its answer in `answer_shape`, from the cache when asked before."""
    if model not in FREE_MODELS:
        raise ValueError(f"{model} is not on the free list in llm.py; Tally only calls free models (T4).")
    body: dict[str, object] = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    # shortcut: always sent as PNG (all CORD v2 images are), detect the type when uploads land (#9).
                    {"type": "image_url", "image_url": {"url": _data_url(_within_size_limit(image))}},
                ],
            }
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": answer_shape.__name__, "schema": answer_shape.model_json_schema()},
        },
    }
    request_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
    cached = CACHE_DIR / f"{request_hash}.json"
    if not cached.exists():
        _call_provider(model, body, request_hash, cached)
    answer = json.loads(cached.read_text(encoding="utf-8"))["answer"]
    return answer_shape.model_validate_json(answer)


def _call_provider(model: str, body: dict[str, object], request_hash: str, cached: Path) -> None:
    """One paced provider call; saves the raw answer to the cache and appends tokens and latency to the call log."""
    free_model = FREE_MODELS[model]
    key = os.environ.get(free_model.provider.key_env)
    if not key:
        raise RuntimeError(f"{free_model.provider.key_env} is not set; run with `uv run --env-file .env ...`.")
    wait = _last_call.get(model, 0.0) + free_model.seconds_between_calls - time.monotonic()
    if wait > 0:
        time.sleep(wait)

    for retry_wait in (*RETRY_WAITS_SECONDS, None):
        started = time.monotonic()  # latency counts the answering call only, not the busy waits
        _last_call[model] = started
        try:
            response = http.post(
                f"{free_model.provider.base_url}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {key}"},
            )
        except httpx.TimeoutException:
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

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    # The raw answer is cached even if it fails the shape: it is what the model said, and a re-run costs no quota.
    partial = cached.with_suffix(".part")
    partial.write_text(
        json.dumps({"model": model, "answer": reply["choices"][0]["message"]["content"], "usage": reply["usage"]}),
        encoding="utf-8",
    )
    partial.replace(cached)  # a crash mid-write never leaves a cut-off cache file
    log_line = {"request_hash": request_hash, "model": model, "latency_seconds": latency_seconds, **reply["usage"]}
    with (CACHE_DIR / "calls.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(log_line) + "\n")


def _within_size_limit(image: bytes) -> bytes:
    """The image itself, or a smaller copy when it is too big to send; most stay untouched, so their cache holds."""
    while len(image) > MAX_IMAGE_BYTES:
        smaller = BytesIO()
        with Image.open(BytesIO(image)) as photo:
            photo.resize((photo.width * 3 // 4, photo.height * 3 // 4)).save(smaller, "PNG")
        image = smaller.getvalue()
    return image


def _data_url(image: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(image).decode("ascii")
