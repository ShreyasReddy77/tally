# Models

All through `src/tally/llm.py` and one provider: aicredits.in, prepaid by UPI (T9). The gateway caches by request hash,
paces calls, logs tokens, cost and latency, and refuses any model not in this table.

| Model | Role | Price per 1M tokens, in / out | Measured per call (pilot, 30 receipts) |
|---|---|---|---|
| Gemini 3.5 Flash-Lite (`google/gemini-3.5-flash-lite`) | Reader 1; tried first for the image boxes (#7, T10) | $0.30 / $2.50 | Rs 0.10, median 1.8 s |
| Claude Haiku 5.5 (`anthropic/claude-haiku-5.5`) | Reader 2 (a different model family) | $0.10 / $0.50 | Rs 0.04, median 2.4 s |
| Gemini 3.8 Flash (`google/gemini-3.8-flash`) | Vote on disagreeing fields | $0.825 / $4.125 | Rs 1.19 (0.23 to 3.23), median 14.7 s, max 61.5 s |

- Prices: aicredits' own `/v1/models`, 22 Dec 2026. Measured: `cost` (Rs) and `latency_seconds` in
  `data/cache/calls.jsonl`. The vote's cost is mostly hidden thinking tokens, billed but only visible in `total_tokens`.
- Pilot total: Rs 16.17 for 30 receipts (70 calls), so about Rs 54 per 100 receipts, three quarters of it votes.
- Limits: 60 requests a minute (`/v1/credits`); a message over 5 MiB is refused (its 400 error), so images go as JPEG.
  It holds the price of the longest possible answer while a call runs, so `max_tokens` is capped.
- aicredits keeps request content for 7 days; the upload page says so.
- The free tiers used before 22 Dec (Google AI Studio, Munito) are in NOTES.md and T5-T8.
