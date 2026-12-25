# Models

All through `src/tally/llm.py` and one provider: aicredits.in, prepaid by UPI (T9). The gateway caches by request hash,
paces calls, logs tokens, cost and latency, and refuses any model not in this table.

| Model | Role | Price per 1M tokens, in / out | Measured per call (pilot, 30 receipts) | Measured per call (full dev run, the other 70) |
|---|---|---|---|---|
| Gemini 3.5 Flash-Lite (`google/gemini-3.5-flash-lite`) | Reader 1; the image boxes (#7, T15) | $0.30 / $2.50 | Rs 0.10, median 1.8 s | Rs 0.10, median 2.9 s |
| Claude Haiku 5.5 (`anthropic/claude-haiku-5.5`) | Reader 2 (a different model family) | $0.10 / $0.50 | Rs 0.04, median 2.4 s | Rs 0.04, median 3.4 s |
| Gemini 3.8 Flash (`google/gemini-3.8-flash`) | Vote on disagreeing fields | $0.825 / $4.125 | Rs 1.19 (0.23 to 3.23), median 14.7 s, max 61.5 s | Rs 0.73 (0.21 to 3.22), median 9.5 s, max 66.8 s |

- Prices: aicredits' own `/v1/models`, 22 Dec 2026. Measured: `cost` (Rs) and `latency_seconds` in
  `data/cache/calls.jsonl`. The vote's cost is mostly hidden thinking tokens, billed but only visible in `total_tokens`.
- The dev run's column and its Rs 26.09, in PowerShell (the pilot's comes from the laptop's own `calls.jsonl`, which is not in the repo):

  ```powershell
  gh run download 51052961767 --name dev-100 --dir $env:TEMP/dev-run
  uv run python -c "import json, os, statistics as s; calls = [json.loads(line) for line in open(os.environ['TEMP'] + '/dev-run/data/cache/calls.jsonl')]; [print(m, len(c), 'calls, Rs', round(s.mean(x['cost'] for x in c), 2), 'each, median', s.median(x['latency_seconds'] for x in c), 's, max', max(x['latency_seconds'] for x in c)) for m in sorted({x['model'] for x in calls}) for c in [[x for x in calls if x['model'] == m]]]; print('Rs', round(sum(x['cost'] for x in calls), 2))"
  ```
- "Usually about 6 seconds. A vote makes it about 16, sometimes a minute." on the upload page is these medians added up, since the models are asked one
  after the other: 2.9 + 3.4 = 6.3 s, and 15.8 s with the vote's 9.5. The slowest vote took 66.8 s.
- Pilot total: Rs 16.17 for 30 receipts (70 calls). Full dev run: Rs 26.09 for the other 70 (162 calls, from
  `calls.jsonl` in the artifact of Actions run 51052961767). So Rs 42.26 per 100 receipts, about two thirds of it votes.
- Test run (#11), 25 Dec 2026: Rs 49.32 for 100 receipts, 227 calls: Flash-Lite 100 for Rs 9.67, Haiku 100 for Rs 4.73, 27 votes for Rs 34.93 (Rs 0.24 to 3.32 each). In PowerShell:

  ```powershell
  uv run python -c "import json; calls = [json.loads(line) for line in open('runs/test-100-calls.jsonl', encoding='utf-8')]; [print(m, len(c), 'calls, Rs', round(sum(c), 2), 'min', round(min(c), 2), 'max', round(max(c), 2)) for m in sorted({x['model'] for x in calls}) for c in [[x['cost'] for x in calls if x['model'] == m]]]; print('Rs', round(sum(x['cost'] for x in calls), 2))"
  ```
- Image boxes: one Flash-Lite call for each receipt in the review queue. The 4 sample receipts: Rs 0.375 in all, Rs 0.06 to 0.13
  a call, 1.6 to 2.6 s (the last 4 lines of `calls.jsonl` after `uv run --env-file .env python -m tally.boxes`, 23 Dec 2026).
- Upload (#9), one real check with the live key, 24 Dec 2026, measured once by a script that is not in the repo: Rs 0.683 and 12.5 s in all. Flash-Lite Rs 0.097, 1.6 s; Haiku Rs 0.025, 1.7 s; the vote
  Rs 0.560, 9.1 s (`learn/plans/slice-08.md`, "Trial results"). All 20 a day at the dev run's average is Rs 8.45 a day.
- Near-duplicates (#10), 25 Dec 2026: the 48 altered copies cost Rs 17.60 in 163 s (`uv run --env-file .env python -m tally.measure_duplicates`, by `data/cache/calls.jsonl`), the trial before it Rs 4.61.
  The check itself calls no model.
- Limits: 60 requests a minute (`/v1/credits`); a message over 5 MiB is refused (its 400 error), so images go as JPEG.
  It holds the price of the longest possible answer while a call runs, so `max_tokens` is capped.
- aicredits keeps request content for 7 days; the upload page says so.
- The free tiers used before 22 Dec (Google AI Studio, Munito) are in NOTES.md and T5-T8.
