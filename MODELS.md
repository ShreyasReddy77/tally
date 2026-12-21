# Models

Rs 0 (D67). Every call goes through `src/tally/llm.py` (built in the first ticket), which caches by request hash,
paces calls, logs tokens and latency, and refuses any model with a price. Limits marked "pilot" are unknown until
the pilot reads them in each dashboard; each row then gets its source and date.

| Model | Role | Provider | Free limits | Where from |
|---|---|---|---|---|
| Gemini 3.8 Flash (`gemini-3.8-flash`, from the models list 21 Dec) | Reader 1; boxes for highlighting | Google AI Studio, new `tally` project, no billing | Pilot: AI Studio > Rate limit | - |
| `nvidia/nemotron-3.5-super-vl:free` | Reader 2 (different model family; replaces GLM, whose free image model is gone, T5) | OpenRouter, no credits bought | 20 req/min, 50 req/day (all OpenRouter free models) | OpenRouter, 21 Dec 2026 |
| Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`, from the models list 21 Dec) | Third vote on disagreeing fields; backup reader | Same AI Studio project | One secondary source: 30 req/min, 1,500 req/day | Pilot confirms |

Rule (D67, reworded in T5): if a reader's free limits can't finish the dev run within 3 days, swap it for Gemini 3.5
Flash-Lite and say so here.
Google may use free-tier inputs; the upload page says so.
