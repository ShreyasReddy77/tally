# Models

Rs 0 (D67). Every call goes through `src/tally/llm.py` (built in the first ticket), which caches by request hash,
paces calls, logs tokens and latency, and refuses any model with a price. Limits marked "pilot" are unknown until
the pilot reads them in each dashboard; each row then gets its source and date.

| Model | Role | Provider | Free limits | Where from |
|---|---|---|---|---|
| Gemini 3.8 Flash (`gemini-3.8-flash`, from the models list 21 Dec) | Vote on disagreeing fields (T7; was reader 1); boxes for highlighting, #7 must fit 20/day | Google AI Studio, new `tally` project, no billing | **20 req/day** (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`) | The API's own 429 RESOURCE_EXHAUSTED, 21 Dec 2026 |
| DeepSeek V4.1 Flash (`deepseek-ai/deepseek-v4.1-flash-1017`) | Reader 2 (different model family; replaces Nemotron, whose free image calls failed for hours, T6) | Munito free tier (phone-verified, no card; runs on spare capacity at lower priority) | 200 req/min, 400K input + 60K output tokens/min; 2M tokens/day | Per-minute: Munito's own rate-limit headers on a live answer, 22 Dec 2026. Per day: docs.munito.ai, 21 Dec 2026 (the dashboard shows no limits) |
| Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`, from the models list 21 Dec) | Reader 1 (T7) | Same AI Studio project | 15 req/min, 250K tokens/min, 500 req/day | AI Studio rate-limit page, 21 Dec 2026 |

Rule (D67, reworded in T5): if a reader's free limits can't finish the dev run within 3 days, swap it for Gemini 3.5
Flash-Lite and say so here. Applied to Gemini 3.8 Flash on 21 Dec 2026 (T7).
Google may use free-tier inputs; the upload page says so.
