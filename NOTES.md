# Notes

Running log: what was tried, what worked, what did not.

## 21 Dec 2026 - Setup

- Folder made by hand per D63: `uv` package `tally` under `src/`, Python 3.12 (`>=3.12,<3.14`), dev tools ruff,
  mypy strict, pytest. CI runs lint, format, types and tests on every push. No runtime dependencies yet; tickets
  add them.

## 21 Dec 2026 - Slice 01 (#2): one reader on 5 dev receipts

- CORD v2 dev labels, read raw (100 receipts): all images are PNG, 0.3-12.3 MB. Money strings come in many forms
  ("16,500", "23.000", "Rp. 99.000", "Rp 8000.00", "-5,000", "123 500", once "Discount(0%)"); quantities as "1",
  "1x", "x2", "2 X", "1Prs", "1.00". A lone item is a dict, not a list. One receipt (dev-029) has no total label.
- Real run, `uv run --env-file .env python -m tally.read dev --limit 5`: **gemini-3.8-flash: 4/5 fully correct**.
  The one miss (dev-002) is a name: label "S-Ovaltine 50%", read "S-Ovaltine". Latency per call 7-84 s
  (`data/cache/calls.jsonl`); total tokens exceed prompt + completion, so the model spends thinking tokens.
  The same command again took 1.7 s with no new line in the call log (all cache hits).
- Code review fixes: label minus signs were dropped everywhere (dev-021 has a line "Discount BCA 15%" at
  "-Rp 34,363"), cents were cut not rounded (dev-077 tax "Rp 5272.73"), accented letters were dropped from
  names. All three now have tests. The prompt gained the rounding and minus-sign lines, so the real run was
  repeated: **gemini-3.8-flash: 4/5 fully correct**, the same dev-002 name miss. Google answered **503 Service
  Unavailable** on 3 of the 8 calls this took; each re-run resumed from the cache. Retry on 503 belongs in the
  runner (#4). Latency this time 32-114 s per call (last 5 lines of `data/cache/calls.jsonl`).

## 21 Dec 2026 - Slice 02 (#3): pilot run blocked by an Nvidia outage

- `uv run --env-file .env python -m tally.run dev --limit 30` stopped on the first Nemotron call, twice:
  OpenRouter **503**, raw provider error `"content safety screening is temporarily unavailable"` (provider Nvidia,
  the only one behind `nvidia/nemotron-3.5-super-vl:free`). A probe showed text requests (with or without the JSON
  schema) answer 200; any request with an image gets the 503. So it is Nvidia's image screening, not our request.
  No quota lost: Gemini's dev-000 answer was already cached, and the run saves nothing until the end.
- Looking for a better reader 2 while waiting: no free DeepSeek model exists (OpenRouter list, 21 Dec: V4.1 Flash
  reads images but is paid only). Z.ai's own API (key `ZAI_API_KEY`, no card): `glm-4.6v-flash` is the free
  vision model (not in its `/models` list, but callable); `glm-4.6v` and `glm-5.3-flash` answer "Insufficient
  balance". `glm-4.6v-flash` answered **429 code 1305 "service may be temporarily overloaded"** on 7 of 7 tries
  over ~4 min, 14:15-14:20 local.
