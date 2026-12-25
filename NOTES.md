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

## 21 Dec 2026 - Slice 02 (#3): everything free busy at once, retry added

- 15:32 local re-probe: Nemotron still 503 (Nvidia image screening), `glm-4.6v-flash` still 429 code 1305,
  and `gemma-4-31b-it` on AI Studio (plan C) answered **503 "high demand"** on its first call. OpenRouter's free
  vision list (21 Dec): two Nvidia models and two Gemma 4 models, so no other family there.
- `llm.py` now waits 15, 60, 180 s and retries on 429/503 before giving up (commits 5b38c02, 8657870). Logged
  latency is the answering call only.
- Gemini cache warm-up (fallback A), dev-000..029: 000-004 were cached; dev-005 took 316 s including busy
  retries (71.5 s answering call), dev-006 was still waiting at the 10-minute cut. Google is busy too right now.
- Mistral tried as reader 2 (his account, Free plan): every call 402 `billing_no_api_budget_configured`. Mistral
  dropped API use from its Free plan around 5 Nov 2026 (Free now covers only its own apps; API needs prepaid
  credits). Dead end at Rs 0.
- 16:2x local: Gemma 4 31B on AI Studio 503 "high demand" again; the same model free on OpenRouter 429
  "temporarily rate-limited upstream". Every free vision route tried today was busy at the same time.
- Munito free tier (his account, phone-verified), `deepseek-ai/deepseek-v4.1-flash-1017`, Tally's prompt and
  JSON schema, dev-000..004: **3/5 fully correct**, 8.7-57.3 s per call. Misses: dev-002 the same "S-Ovaltine
  50%" name Gemini also cut, dev-004 subtotal read as None (label 41000). Swapped in as reader 2 (T6).
- Pilot chunks, evening: 8/30 receipts (dev-000..007), about one per 10-minute chunk. Then Gemini 3.8 Flash
  answered 429 on every retry. Not "busy": RESOURCE_EXHAUSTED, **free tier = 20 requests per day per model**,
  "retry in 20h". 13 answered Gemini 3.8 Flash calls are in the log, so about 7 of today's 20 went to busy or failed
  attempts or probes (the log doesn't show which). The dev run is 100 receipts, so 3.8 Flash alone needs 5+ days:
  the MODELS.md rule (swap for Flash-Lite if a reader can't finish the dev run in 3 days) is triggered.
  Same moment: Flash-Lite answered 200; Gemma 4 31B 503 "high demand". No rate-limit headers on Google's answers.
- AI Studio rate-limit page (his read, 21 Dec): Flash-Lite 15 req/min, 250K tokens/min, 500 req/day (65 used);
  Gemma 4 31B 30 req/min, 16K tokens/min, 14.4K req/day.
- Head-to-head, dev-000..007, each model alone, fully correct: Gemini 3.8 Flash 6/8, Flash-Lite 4/8 (dev-003 kept
  "@28,000" in a name, dev-004 an add-on "- Sedang" as an item), DeepSeek 4/8. All three miss dev-002 (the "50%"
  in a name) and dev-007 (a club-card discount line). Gemma 4 31B: dev-001 right, 503 on the other 6 tried.
  (scratch script; command: read_receipt per model + scoring.mismatches against the label.)
- Swap applied (T7): Flash-Lite reader 1, 3.8 Flash votes. The whole check on dev-000..007, all from cache (0 new
  calls): final fields 6/8 fully correct, auto-approved 3 (000, 001, 006), all fully correct. Before the swap:
  auto-approved 4 (plus 003), all fully correct. Same accuracy on what is approved; dev-003 now goes to review.

## 22 Dec 2026 - Slice 02 (#3): pilot at 15/30, two different Munito failures

- Gemini 3.8 Flash's daily quota reset at 13:30 IST; the pilot then finished dev-009..014 in one 10-minute chunk
  (15/30). dev-015 needs the vote, and 3.8 Flash answered 503 on every try from 14:00 to 14:20.
- Flash-Lite has read all 30. DeepSeek has 17: from about 14:06 almost every image got 502 `upstream_error`
  "Generation failed before the first token. Retry the request." dev-000, which it read on 21 Dec, now fails the
  same way, and a text-only call answers 200: Munito's side, not our images.
- dev-027 is different: **400 "invalid or oversized base64 media"**, twice. It is 10.7 MB; dev-003 at 10.3 MB was
  read fine, so the limit looks like 10 MiB per image (inferred, not documented). Retrying can't fix it, and it
  stops the run.
- Fix (T8): images over 10 MiB are shrunk to 3/4 size in `llm.py`. dev-027, 044, 059 and 085 go from 10.2-11.7 MiB
  to 4.1-4.7 MiB. Flash-Lite's reading of dev-027 is identical before and after, no mismatch with the label (scratch
  script: `read_receipt` at both sizes + `scoring.mismatches`). DeepSeek now answers dev-027 with the same 502 as the
  rest instead of the 400, so its reading of a shrunk image is still unchecked.

## 22 Dec 2026 - Slice 02 (#3): pilot done through aicredits.in: GO

- `uv run --env-file .env python -m tally.run dev --limit 30`, then `uv run python -m tally.score dev runs/dev-30.jsonl`:
  - Flash-Lite 20/30 (67%), Claude Haiku 5.5 22/30 (73%) fully correct
  - auto-approved 17/30 (57%), of which fully correct **17/17**
  - baselines: accept all 23/30 (77%), one reader with no checks 20/30 (67%)
- **Go**, by the written rule: best reader 73% (needs >= 70%); at threshold 1.0, 17 auto-approved (needs >= 5) and
  100% fully correct, 23 points above accept all (needs >= 10).
- Read with care: 17 receipts is a small sample, and Haiku was picked as reader 2 on 20 of these same 30.
- Next threshold down (0.75): 23 approved, 21 right (91%), below the 97% target. The full dev run decides.
- The 7 receipts Tally got wrong, all in review:
  - extra words kept or cut in an item name: dev-002 ("50%" cut), dev-025 ("1Prs", "1Glsl" kept; 7 names)
  - a non-item line read as an item: dev-007 (club card), dev-008 ("AMOUNT")
  - an unreadable item name: dev-016 (also a subtotal the label leaves out)
  - the label leaves out something the readers found, or the reverse: dev-021 (discount), dev-029 (total, "0" discount)
- What did not work on the way:
  - DeepSeek on aicredits does not think unless sent `reasoning_effort: "high"`; without it, 2 of 8 fully correct.
  - Many calls at once got **402 "insufficient balance"** with Rs 44 left: the price of the longest possible answer is
    held during each call. Fixed with a `max_tokens` cap and 4 receipts at once.
  - PNGs over about 3.7 MB are refused (5 MiB message limit). As JPEG at quality 90, dev-000..019 go from 40.9 to 4.5 MiB.
- Comparison of reader 2 candidates: scratch script, same prompt and schema, scored with `scoring.mismatches`; T9 has it.
  The answers of DeepSeek, Qwen, GPT-6 Luna and GLM were not saved (nor DeepSeek's 2 of 8 above), so those numbers
  can't be reproduced and must not be published. Haiku's 15/20 can be, from `runs/dev-30.jsonl`.

## 22 Dec 2026 - Slice 03 (#4): the eval workflow, proven on 31 receipts

- First try (Actions run 51043601460) stopped at dev-030 with "Network is unreachable", Rs 0 spent. A trial on three
  runners (run 51044217079, `curl` to `api.aicredits.in`, no key): one connected in 0.2 s, two timed out on every IPv4
  try. IPv6 failed on all three. From the laptop both work. So the provider does not answer some runners' addresses;
  why is not known.
- Fix: the workflow checks the connection first and stops in seconds. Re-running the job gets another runner.
- Second try (run 51044508164): green. 31 records with one setup hash, the 30 pilot verdicts unchanged, the first try's
  cache restored, only dev-030 paid for: 2 calls, Rs 0.18 (sum of `cost` in the artifact's `calls.jsonl`). Both calls are
  in Langfuse with model, tokens, cost and answer, no image.

## 22 Dec 2026 - Slice 03 (#4): the full dev run: no threshold reaches 97%

- Actions run 51052961767 from `main` (`limit=100`), 100 records with setup hash `570a4017...5efb96c`. 162 new calls,
  Rs 26.09 (sum of `cost` in the artifact's `calls.jsonl`); the 30 pilot receipts came from the cache. Every answer
  ended by itself (`finish_reason` "stop"), none was cut off.
- `uv run python -m tally.score dev runs/dev-100.jsonl`, at commit 96256b2 (the scoring changed after it, next section):
  - Flash-Lite 67/100, Claude Haiku 5.5 77/100 fully correct
  - at the strictest threshold (1.0): auto-approved 63/100, of which fully correct **59/63 (93.7%)**, target 97%
  - baselines: accept all 79/100, one reader with no checks 67/100
- So the written rule picks **no threshold**. The pilot's 17/17 was a small sample: the other 70 receipts
  brought 4 wrong ones among 46 approved.
- The 4 approved but wrong, each checked against its photo. Both readers gave the same answer, so no check could fire:
  - dev-030: the print head skips part of a letter. The label copies the damage ("BRE/D", "S/USAGE"), the readers say
    "BREAD", "SAUSAGE".
  - dev-092: the same, "<FC Winger HC" in the label, "KFC Winger HC" read.
  - dev-056: "Thai Iced T..x1". The label keeps "x1" in the name with no quantity, the readers also give quantity 1.
  - dev-049: no line says "total", only "CASH 81.400". The label leaves the total blank, the readers give 81,400
    (74,000 + 7,400 tax).
- The 17 wrong ones in review: the pilot's 7, and 10 new (read from the records, not the photos):
  - a line that is not an item read as one: dev-055 (card payment), dev-091 (add-on), dev-096 (member discount)
  - a code, price or quantity kept in the name: dev-058, dev-087, dev-089
  - names: dev-038 (unreadable), dev-059 ("Garlc" read as "Garlic"), dev-041 (names over two lines split up)
  - service charge and discount mixed up: dev-094

## 22 Dec 2026 - Slice 03 (#4): the label comparison loosened, threshold 1.00

- Changed after seeing the dev result, before any test receipt was read (T12). No model call, Rs 0, same setup hash.
- `uv run python -m tally.score dev runs/dev-100.jsonl`:
  - threshold 1.00: auto-approved 63/100, of which fully correct **62/63 (98.4%)**; by the strict rule 59/63 (93.7%)
  - Flash-Lite 73/100, Claude Haiku 5.5 83/100; baselines: accept all 83/100, one reader with no checks 73/100
  - next threshold down (0.75): 83 approved, 77 right (92.8%), below the target
- Now right: dev-030, dev-056 and dev-092 (approved), dev-059 (in review). Still approved but wrong: dev-049, the total
  no line names.
- Tried on the saved answers and not taken: the same loose match between the readers. It approves 70, but only 67 are right
  (95.7%): dev-025 and dev-058 slip through. From a scratch script, so not for the README or the site.

## 22 Dec 2026 - Slice 04 (#5): the sample receipts, seed and API

- 8 dev receipts, chosen by eye (`learn/plans/slice-04.md` says why each), go from `runs/dev-100.jsonl` into a database.
  No model call, Rs 0, same setup hash. To run it (README has the same commands):
  `$env:DATABASE_URL = "sqlite:///data/tally.db"`, `uv run python -m tally.seed` (prints "saved 8 samples"),
  `uv run uvicorn tally.api:app --port 8000`.
- Real run on SQLite: all 8 receipts and photos answer 200, an unknown id 404 with a message and no cache header. The file is
  1.4 MB (`Get-Item data/tally.db`).
- The same seed, twice, on a throwaway Postgres 16 in Docker: 8 rows, and byte for byte the same answers as SQLite on the list,
  the 8 receipts and the 8 photos.
- One difference: an id holding a NUL character (`/api/samples/%00`) is a 404 on SQLite and a plain 500 on Postgres,
  which refuses that character. Left as it is: no link on the site makes one.
- An empty list is not cached. Otherwise a visit before the first seed would keep the site empty for a day.

## 22 Dec 2026 - Slice 04 (#5): the site

- `web/` shows the 8 saved readings: the samples at `/`, one receipt at `/receipt/dev-021`. README says how to run it.
- `/`: a horizon drawn in WebGL, three figures counted from the API's answer, and the samples as cards passing behind glass.
  Opening one raises the horizon as a wave; behind it the photo fills in from its own outlines.
- A receipt: a printer prints the saved reading line by line. A doubtful line glows, stronger with more doubt, with its
  confidence and the reason in words. "Tear off" brings the printer back to Ready, "Print receipt" plays it again. An orb shows
  the lowest confidence. The last line says how the reading compares with CORD's label.
- Reduced motion, or a browser without WebGL 2, gets the same pages standing still: the cards in a row that scrolls, no wave.
- Did not work, and what replaced it:
  - One flat link per card, placed by the card's middle. The glass moves each edge by a different amount, so on a phone a tap on
    one card opened its neighbour, and on a wide screen half-seen cards had no link. Each link now takes the outline the
    glass gives its card; `npm test` in `web/` checks it at seven widths, 320 to 1920 px.
  - The wave ignored a photo that failed to load and showed the one before it. Now it ends, the page says so with a
    "Try again", and the reading prints anyway.
  - "not printed" for a blank field. On dev-008 the photo does print a discount: one of the three readings missed
    it and one put it among the items. So a blank says "none read".
  - An error state can hide behind the browser's cache: the API's good answers live 5 minutes. Test it in a fresh browser session.
  - `agentRules: false` alone does not stop `next dev` from writing `web/AGENTS.md`; `experimental.agentUpgrade: false` is needed too.
- A broken web address such as `/receipt/%E0%A4%A` is a bare 500 from Next.js itself; a `proxy.ts` does not see it either. A
  rewrite in `next.config.ts` catches it first and gives our 404 page. Tried with `next start`, not yet on Vercel.

## 23 Dec 2026 - Slice 04 (#5): live on Vercel and Neon

- https://tally-eight-flame.vercel.app shows the 8 saved readings, no sign-in. No model call, Rs 0.
- First deploy: pages fine, every `/api/samples` request a 500. Most likely `DATABASE_URL` was pasted into Vercel with the quote
  marks it has in `.env`: a quoted address does the same on the laptop. Vercel's own log was not read. `SETUP.md` now warns about it.
- Measured from the laptop with `curl -w "%{http_code} %{time_total}"`: a sample comes from Vercel's cache
  (`X-Vercel-Cache: HIT`) in 0.13 to 0.19 s. One request that must ask the database, after 6.5 idle minutes: 0.99 s, and 0.26 s right after.
- Seen in a browser at 1280 and 360 px, light and dark, and with reduced motion: no sideways scroll, no page error. With the
  API failing, both pages said so with "Try again". The 12 script and style files hold no database address.
- `/receipt/%E0%A4%A` is a bare "400 Bad Request" on Vercel, not our 404 page as with `next start`. No link on the site makes one.

## 23 Dec 2026 - Slice 05 (#6): the report saved for the site, and two photos that are in the dev split twice

- `uv run python -m tally.score dev runs/dev-100.jsonl --save` (with `DATABASE_URL` set) prints the report and puts its counts in
  the database; `/api/reports` serves them. No model call, Rs 0, same setup hash, same numbers as on 22 Dec.
- New line in the report: "different receipts among them: 62". The 63 approved receipts are 62 different ones.
- Two photos are in the dev split twice, seen side by side: dev-027 and dev-044 (both approved), dev-016 and dev-038 (both in
  review). So the 100 dev receipts are 98 different ones. They stay in: the split is CORD's. The count goes by equal
  labels, and no other dev receipts have equal labels; this prints 98:
  `uv run python -c "from tally.cord import load_split; print(len({r.label.model_dump_json() for r in load_split('dev')}))"`.
  In the test split equal labels could be two real receipts, so #11 looks at each pair before publishing.
- Saved twice on a throwaway Postgres 16 in Docker: one row, and byte for byte the same `/api/reports` answer as SQLite.
- A run of 5 of the 100 receipts with `--save` prints its report, then stops with "Not saved" and exit code 1.

## 23 Dec 2026 - Slice 05 (#6): the result on the first page, and the method page

- `/` shows the result between the hero and the samples: the straight-through rate, the curve with its table, both baselines. A
  new page, `/method`, says how it was measured. Every measured number comes from `/api/reports`, also the ones inside sentences.
- The word "reached" or "missed" comes from the counts: 32 of 33 is 96.97%, which prints as "97%" and still misses.
- The curve is 5 dots with straight pieces between them: confidence has five values, so nothing was measured in between.
- The box around the result has a fixed smallest height per screen width, a little more than its words and chart need. So
  the samples below it stand still while the report loads, fails or arrives.
- Found on the way: the samples part itself grew when its buttons came (25 px at 1280x800), and Back from a receipt then
  stood that much off. Its loading state now keeps the room for them.
- The wave now plays only between home and a receipt. Before, it would have come down on every way back to `/`, also from the
  method page, with the last receipt's photo in it.

## 23 Dec 2026 - Slice 05 (#6): after the first review

- The second reader alone gets 83 of 100 receipts fully correct, the same count as accept all (the `anthropic/claude-haiku-5.5`
  line of `uv run python -m tally.score dev runs/dev-100.jsonl`). So on dev the first reader and the vote made no more receipts
  right than that one reader. The count is now saved with the report and stands in the numbers on `/method`.
- `--save` also refuses a run with another setup hash or none, and one whose outcomes do not fit today's threshold.
- "See the samples" scrolled, but the next Tab went back up to the result: the router moves the page and not the focus. Now the
  focus goes along. "Try again" does the same, since the pressed button goes away. A part of the page can take the focus only
  while it has it: with a fixed `tabindex="-1"`, a click on its words sent the next Tab back to its top.
- Seen in a browser at 1280 and 360 px, light and dark: `/` and `/method`, no sideways scroll. Slow, failed and normal report:
  the samples did not move in any frame (0 px), and Back from a receipt came to the exact place, also after "See the samples".
- With the browser's letters at 24 px, the comparison and the curve's table fit 360 px. At 32 px they still do not.

## 23 Dec 2026 - Slice 05 (#6): the result in the hero, and light on the method page

- The hero's three figures were counts of the samples (8 picked, 4 approved, 4 to a person). Beside a 63% result, "4 of 8" read like a second,
  worse rate. They are now the result from `/api/reports`, with "Dev split: receipts used for tuning" under them.
- `/method` looked plain next to the other pages. It now opens under the same living horizon, a thread of its light runs down beside the
  words and lights a mark at each chapter, and the words rise as they come into view. The scroll part is CSS only
  (`animation-timeline: view()`): a browser without it, or with reduced motion, shows everything at once, lit.
- No count-up on the numbers: on the way it would show numbers that nobody measured.
- Seen in a browser at 1280 and 360 px, light and dark, also with reduced motion, the report failing, 24 px letters and a 780x360 screen: no sideways scroll.

## 23 Dec 2026 - Slice 05 (#6): the method page, crafted

- The big header read like a second home page, and the numbers and rules like tables. The horizon left the page: the title now stands
  right above the result, and the page starts with it.
- The numbers are a tally, as in the logo: one mark per receipt, from the counts in `/api/reports`. A mark that is not fully correct is broken
  as well as peach, so it does not differ by colour alone. Both baselines and the second reader alone are drawn the same way.
- How a receipt is read is a line: two readings join, are checked, and part again. Leading sentences are set in Newsreader (this page only).
- Each scoring rule stands under a real pair, CORD's label beside Tally's reading, with the difference marked. The old example for names ("s ovaltine 50")
  came from a test and not from a receipt, so it went. The row "Shop name and date" went too: "The weak spot" says the same.
  The six pairs come from:

```
uv run python -c "
import json, pyarrow.parquet as pq
from tally.cord import CORD_DIR
labels = pq.read_table(CORD_DIR / 'dev.parquet', columns=['ground_truth']).column(0).to_pylist()
runs = [json.loads(line) for line in open('runs/dev-100.jsonl', encoding='utf-8')]
for n in (77, 29, 0, 86, 30, 56): print(runs[n]['receipt_id'], json.loads(labels[n])['gt_parse'], runs[n]['verdict']['fields'], sep='\n  ')
"
```
- Seen in a browser at 1280 and 360 px, dark, and 1280 px light; 320 to 1600 px and 24 px letters: no sideways scroll. The failing report, "Try again" and
  reduced motion work.

## 23 Dec 2026 - Slice 05 (#6): less work for the browser, the same look

- `/method` repainted all the time: the light on the thread moved by `background-position`. It now moves by `transform` inside a mask that stands
  still. In a one-second profile of the still page (1280x800, headless, on the laptop): 1,572 paints before, 0 after.
- The glow was a blur filter; it is now a gradient with the same shape. Frozen pictures before and after differ by a few levels of 255 in the
  glow. The one visible change: the dark ring around each chapter's mark is clean, because the glow now lies under it.
- `/` loaded all 8 sample photos for a visitor who never scrolled. They now load when the row is less than 1.25 screens away: 766 KB instead of
  1,875 KB at the top. Scrolling down, the row was painted while still 2.1 screens from the top, at 1280 and 360 px.
- The photo behind "Read a receipt" is still fetched early, else the wave would rise without it.
- What did not work at first: on 2 of 15 direct visits to `/#samples` the cards stayed empty. The page scrolls there by itself, so Chrome sent two
  entries at once ("not near", then "near") and the code read the first. It now reads the last one, also where the animations start and stop
  (`whileVisible`). After the fix: 30 of 30 visits painted, and also with an old entry forced in front of every first answer.
- Seen in a browser at 1280 and 360 px, light and dark, by a separate reviewer: `/` and `/method`, with failing and slow requests; axe finds nothing.

## 23 Dec 2026 - Slice 05 (#6): live

- Saved with `uv run --env-file .env python -m tally.score dev runs/dev-100.jsonl --save`. https://tally-eight-flame.vercel.app/api/reports gives the same
  counts as the command prints. `/`, `/method` and the API answer the second request from Vercel's edge (`X-Vercel-Cache: HIT`); a receipt page is made
  for each visit, its data and photo come from the edge.
- Seen live in a browser at 1280 and 360 px, light and dark: `/`, the result, the samples, `/method` and one receipt. No sideways scroll, no page errors.

## 23 Dec 2026 - Slice 06 (#7): the review, its API and the image boxes

- `/api/review` gives the 4 samples in the review queue, each with the visitor's own edits and decision; approve, reject and undo write an audit event.
  No model call when a visitor opens or edits one. Same setup hash (`570a4017...5efb96c`).
- `uv run --env-file .env python -m tally.boxes`, on a SQLite file with the 8 samples: dev-008 2 boxes, dev-021 5, dev-028 1, dev-095 3. 4 calls, Rs 0.375
  (sum of `cost` in the last 4 lines of `data/cache/calls.jsonl`). The second run printed the same and called nothing.
- Drawn on the photos and looked at: all 11 stand on the right line. They are tight: on dev-095 the top or bottom of some letters is cut off. The
  doubtful blanks (the discount on dev-008, service charge and discount on dev-095) get none, since they have no value to look for.
- Did not work in the trial before it: the photo as it is. On a tall photo the model's up-and-down scale drifts, and some boxes sat about one line
  off. On a square canvas far fewer do (`learn/plans/slice-06.md`).
- Eight decisions, then eight undos at the same moment: one of each is saved, with one audit event. On SQLite that is a test
  (`uv run pytest -q -k same_moment`). On a throwaway Postgres 16 in Docker, in PowerShell from the project folder:

```powershell
docker run -d --rm --name tally-pg -e POSTGRES_PASSWORD=x -p 54377:5432 postgres:16-alpine
Start-Sleep 5
$env:DATABASE_URL = "postgresql+psycopg://postgres:x@localhost:54377/postgres"
uv run python -c "
from concurrent.futures import ThreadPoolExecutor
from tally import storage
from tally.receipt import ReceiptFields
fields = ReceiptFields(line_items=[], subtotal=None, tax=None, service_charge=None, discount=None, total=1)
storage.list_audit_events('me')
with ThreadPoolExecutor(8) as pool:
    print('decisions saved', sum(pool.map(lambda _: storage.decide('me', 'dev-021', 'approve', fields, []), range(8))))
    print('undos saved', sum(pool.map(lambda _: storage.undo('me', 'dev-021'), range(8))))
print('audit events', [event.action for event in storage.list_audit_events('me')])
"
docker stop tally-pg
Remove-Item Env:DATABASE_URL
```

  It prints `decisions saved 1`, `undos saved 1` and `audit events ['undo', 'approve']`.
- FastAPI repeats the whole body in a 422, and answers 500 when it holds a NaN or half an emoji, which it cannot write back. Our 422 now only says what is wrong.

## 23 Dec 2026 - Slice 06 (#7): the review pages

- `/review` lists what waits and what the visitor decided, with Undo. `/review/{id}` is the reading's paper with every line open for a correction, beside the
  photo. No new dependency, and no sum rule in TypeScript: the page asks `/api/review/check` 250 ms after the last key.
- Clearing the discount of dev-021 puts out all 5 failed sums. "Readers differ" stays on its subtotal: that doubt goes only when the value is changed.
- The review says "readers differ" where the receipt page says "no two agree" (the items of dev-008): `/api/review/{id}` does not send the
  confidence that tells the two apart.
- Did not work at first: after Approve the focus stood on Undo, so a second Enter took the decision back. React had reused the button
  in the same place. The two rows of buttons now have a key each, and a held-down Enter presses nothing.
- Did not work at first: "Try again" after a failed check, and on a photo that did not load, dropped the focus, because the button goes away. It now moves on.
- A box drawn as a border got thicker as the photo zoomed. It is a shadow, divided by the zoom, so the line stays as thin.
- The photo zooms until the box nearly fills its pane, at most 6 times (`MAX_ZOOM`). That is what makes the print readable at 360 px.
- Seen in a browser, built site: the whole walk by keys alone (correct dev-021, add and remove an item, approve, undo, approve, reject dev-008, undo) at 1280 px
  dark with reduced motion and at 360 px light; both pages at both sizes in both themes. No sideways scroll. axe: 0 violations; it cannot judge the contrast on the gradients.
- Also seen: a check that answers after a newer one is dropped; a failed check, save, undo, queue, receipt and photo; a receipt decided in another tab; no total.

## 23 Dec 2026 - Slice 06 (#7): what the first review found

- The form stayed open while a decision was saved: an edit made in that moment was lost, and the page showed a total that the server did not hold.
  It is locked now until the answer is there. Two quick Undos on `/review` lost one, because the second started from an old list.
- "Hold to reject" rejected on a short tap with two fingers: the second finger started a second timer, and only that one was stopped.
- The audit event paired the wrong items when one was removed and another edited. Items of the same name are now paired first, then
  those of the same quantity and price, then the rest in order. Two cases can still pair wrongly when another item is removed: a renamed item whose
  quantity and price are on two items (dev-095), and an item renamed and repriced at once.
- An item doubtful only because the sums fail said "readers differ" (dev-002, dev-005 and dev-007; no sample does). "Sum fails" now stands on the list
  as a whole and goes out with the last check; "readers differ" is only said where the verdict says so.
- After an undo and a reload an edited item keeps its box while its name is the same. A renamed one still loses it: the saved copy does not say
  which line it was.
- At 360 px the focus went behind the buttons or the photo on "Add an item" and "Remove": only the inputs kept their distance. Now everything in the form does.
- Did not work: measuring this right after each Tab. The page scrolls smoothly, so nearly every control looked hidden. With reduced motion it stands still at once.
- A second tap on Approve landed on "Next receipt", so nobody saw Undo. Taps in the first half second after a save now do nothing.
- Every 422 is one sentence now. Before, a refused body was a list, and the page said "try again" to something that never works.
- Seen in a browser, built site, 1280x800, 360x740, 360x640 and 320 px, light and dark: Tab and Shift+Tab through dev-008, dev-021 and dev-095 with every
  control fully in sight on the three phone sizes (light only); a slow and a failed save; no sideways scroll. The two-finger tap was made by a script, not by a hand on a phone.

## 24 Dec 2026 - Slice 06 (#7): what the second review found

- The guard against a second tap stood only behind a save. A double tap on "Hold to reject" landed on the question's Reject, one on Cancel landed on
  Approve, one on an Undo in the queue took the row below it too, and one on an item's x removed two. The guard is shared now
  (`web/lib/second-tap.ts`) and starts whenever a press puts other buttons in the same place.
- Seen in a browser, built site, with 320 to 480 ms between the taps: the queue's Undo and the item's x at 1280 and 360 px, Hold and Cancel at 1280 px.
  Two taps more than half a second apart count as two presses, so they still go through.
- After a reject that was not saved the focus went to Approve, so "try again" with Enter approved. It goes back to "Hold to reject".
- At 360 px the page jumped by 0.22 (layout shift) when the form of dev-021 came in. The loading state is as tall as a form now: 0.000.

## 24 Dec 2026 - Slice 06 (#7): what the third review found

- At 360x740 a double tap on Approve opened creativecommons.org: the page gets shorter, and the footer's licence link moved under the finger. The guard
  stood only on the receipt's own section. It covers the whole window now.
- A finger that stayed on "Hold to reject" for a second after the button was full pressed Undo when it let go, so the reject was taken back at once. The click
  that ends a full hold is now dropped, however late it comes.
- Seen in a browser, built site, light, touch events from a script (Chromium, not a hand on a phone), 360x740: Approve twice at 100, 200, 300 and 450 ms on dev-008 and
  at 200 ms on the other three; Hold, Cancel, Undo, an item's x and the queue's Undo twice at 200 to 250 ms; holds of 1.4 to 3.5 s; a failed save, by touch and by keys.
- Left as it is: the guard drops every press in that half second, so a very quick Enter, Enter on "Hold to reject" asks but does not reject, and a quick click on
  another row's Undo is ignored. The next press works.
- Layout shift while dev-021 and dev-028 load at 360x740: 0 (`PerformanceObserver` on `layout-shift`, two loads each).

## 24 Dec 2026 - Slice 06 (#7): live

- `main` at c1341c1, CI green, Vercel deployed. `python -m tally.boxes` ran against Neon first: 4 rows, 11 boxes, all from the cache.
- Seen live with two browser sessions as two visitors: one (1280x800) gave an item of dev-008 a quantity and approved; the other (360x740) still had
  all 4 waiting, held "Hold to reject" on the same receipt with the mouse, and took it back with Undo. Neon then held 3 audit events of 2 visitors: approve with
  its one change, reject, undo. No page errors, no sideways scroll at 360 px. `/api/review`: `private, no-store`, never a HIT in 4 requests.
- Not checked: a real phone, a screen reader. Live only in the dark theme; light was checked on the built site before the merge.

## 24 Dec 2026 - Slice 07 (#8): the audit log page

- Built as planned, with one line the plan does not name: "Events" and their count stand above the rows, like "Waiting" on `/review`. The loading state has a
  title in that place, so without it the rows would jump up when they come in.
- Did not look right at first: at 360 px a changed item broke in the middle of its new value ("Rp 0" alone on the next line). Now the new value goes under the
  old one as a whole, with its arrow.
- Also at first: Tab to a row at the bottom edge of the window cut off the lower side of its focus ring. The link keeps 12 px of distance now.
- `/review` before and after, compared by script at 1280 and 360 px, light and dark: the same picture above the new line, and the rows are the same 32 px lower.
- Seen in a browser, built site, local SQLite: approve with and without changes, reject by holding, undo, an item added, changed and removed, all by real presses. Two
  sessions, two logs. Loading (an API that never answers), empty, failed, and "Try again" by keyboard. No animation with reduced motion.
- Long content, sent through the API and not typed: a 200-character name without spaces, 12-digit amounts, an event with 98 added items. No sideways scroll at 320, 360 and 1280 px.

## 24 Dec 2026 - Slice 07 (#8): what the first review found

- Stale log: open it, type a receipt's address, approve, press the browser's Back. The browser put the old page back and "Nothing decided yet" stood there.
  `/review` had the same since #7. Both lists ask again now when that happens (seen on both). A receipt's form does not: it would lose what was typed. A second tab still
  shows the old list until a reload.
- An item with no quantity called "2 KOPI" and two of "KOPI" were written the same. A quantity has a "×" now: "2 × KOPI".
- "With your edits kept" stood on every undo, also where nothing was edited. It says "as you left it" now.
- The footer jumped out of sight when the log came in: layout shift 0.107 at 360x740 with 5 events. Did not work: keeping only the loading state a screen
  tall, because then an empty log pulled the footer up (0.130). Now every state is that tall: 0.000 with 5 events and with none, at 1280x800 and 360x740
  (`PerformanceObserver` on `layout-shift`, built site, one load each, light and dark).
- Not a bug: `agent-browser fill` with an empty text does not count as an edit. Clearing the discount with real keys (Delete, Backspace, cut) is saved.
- He tried the page on his laptop and could not find the log: its only way in was a small link in a line of text on `/review`. Now "Audit log" stands in the header from
  768 px up, and `/review` has a button "Open your audit log" at every width. The local copy he saw also had no saved report, so home and `/method` had no figures.

## 24 Dec 2026 - Slice 07 (#8): what the second review found

- Nothing that blocks. Seen in Chromium: Back brought both lists out of the browser's memory (`pageshow.persisted` true) and both showed the new decision without a
  reload. The header fits at 1280, 1024, 768, 767 and 360 px, light and dark.
- Left as it is: on windows taller than a laptop's the footer still moves a little when the log is slow (0.035 at 820x1180, 13 events, API slowed to 1.5 s,
  `PerformanceObserver` on `layout-shift`). A name changed only by a space at its end is logged, but looks the same before and after.

## 24 Dec 2026 - Slice 07 (#8): live

- `main` at db15701, CI green, Vercel deployed. No new table, nothing seeded.
- Seen live with two browser sessions as two visitors: one (1280x800) went to the log from the header, gave an item of dev-008 a quantity, approved and undid it, and
  read both events, newest first; the other (360x740) had an empty log then, approved dev-028, pressed the browser's Back, and read its one event without a reload.
  No page errors, no sideways scroll at 360 px. `/api/review/audit`: `private, no-store`, never a HIT in 4 requests.
- Not checked: a real phone, a screen reader, Safari, Firefox. Live only in the dark theme; light was checked on the built site before the merge.

## 24 Dec 2026 - Slice 08 (#9): uploads, the Python half

- Trial before building (one real check with the live key, measured once by a script that is not in the repo, `learn/plans/slice-08.md`): dev-022 lying on its side, turned upright by us, 12.5 s and Rs 0.683. It went to
  the review queue (score 0.75): Flash-Lite read two free extras as items, the vote sided with Haiku, and the fields equal the label.
- A script (run once, not in the repo) broke small JPEG, PNG and WebP files at random: Pillow raised many kinds of error, `AttributeError` and `struct.error` among
  them. So any error while decoding means "not a photo".
- Did not work: turning a photo with `ImageOps.exif_transpose` alone. It writes the EXIF back, and fails on a tag with an unusual type, so a good photo
  would be refused. Now the metadata is dropped before the photo is turned.
- On a throwaway Postgres 16 (Docker), tried once by hand with the provider faked: many images at once never passed the cap, and the same image many times at once
  was read once. The cap has a test since the first review: `tests/test_postgres.py`.
- Also there: a decision saved while the clean-up runs was deleted by it. The clean-up now locks the old reviews first, and the decision stays. SQLite cannot show this.
- Not checked: Neon, Vercel's cron and time limit, a real phone.

## 24 Dec 2026 - Slice 08 (#9): uploads, the web half

- Built and seen against a faked provider (saved readings of dev-014 and dev-022, answers after about 2, 2 and 9 s), local SQLite, built site, Chromium. No model was called.
- Did not work: `color-scheme: dark` on the upload box, to keep it dark in the light theme. The build turns `light-dark()` into variables that are worked out once, at
  the root, so the box stayed light. It names the dark colours again itself.
- Did not work: scrolling to the box as soon as a photo is chosen. The photo had no height yet, so the page stopped in the wrong place. It has a fixed height now.
- Did not work: letting the hill of dots rise as high under the mouse as under a held photo. It ran behind the words. It stops below them now.
- An upload's id is 15 characters, a sample's 7: it broke the columns of the queue and the list, and pushed the receipt page sideways at 360 px. The rows give it more room, and on
  a phone the printer's header cuts it with "...".
- Layout shift while `/upload` loads at 1280x800: 0.008 (`PerformanceObserver` on `layout-shift`, one load, empty list).
- Not checked: real models through the page, Vercel (its time limit and its own limit on a body's size), a real phone, a screen reader, Safari, Firefox.
- 24 Dec, his wish: waves instead of the grid of dots (`web/lib/waves.ts`). Did not work: making the glow by shrinking the picture 14 times in one step. It skipped most of each thin
  line and left bright spots; halving it five times gives an even glow. It ran smoothly on the laptop.
- First real reading through the page (local site, SQLite, the `tally-live` key): dev-034, 6 s, Rs 0.147, both readers agreed, auto-approved, and every field equals the photo.

## 25 Dec 2026 - Slice 08 (#9): what the first review found

- A see-through PNG with black ink became all black, and a photo in 16-bit grey all white, and both would have been paid for. See-through parts are white now, and the greys stay.
- A model call that failed left nothing in the log: a wrong key, no credit, a busy provider and a timeout all looked the same. Each call now leaves one line with the
  upload's id, the model, and its cost or what went wrong.
- A reading killed half way kept its photo for up to 7 days, although the page says nothing was kept. The nightly clean-up takes it too now.
- After such a crash "Try again" waited about 5 minutes with no way out. The page now stops waiting after 110 s (the API gives its readers 100), and "Choose another
  photo" stands beside "Try again".
- The lock that keeps a decision while the clean-up runs had no test: SQLite lets one writer in at a time, so taking it out changed nothing. `tests/test_postgres.py`
  now stops a decision half way on a real Postgres, in CI too. Without the lock it fails: the decision is gone.
- Several tests could not fail. Each one added since was seen failing with the line it guards broken.
- "Usually 5 to 15 seconds" on the page came from nowhere. It is now the dev run's medians, with the command in MODELS.md.
- One 49 megapixel PNG took 628 MB to decode (measured once by hand in the review), so photos are decoded one at a time. That lock holds for one process: Vercel may start more.
- Also fixed: a cap reached after choosing a photo is said aloud, a very wide photo stays in the box, the footer credits only the sample photos to CORD.
- Left as it is: a photo's id is cut in the printer's header at 360 px; of two dropped files only the first is taken, without a word.

## 25 Dec 2026 - Slice 08 (#9): the browser makes a large photo smaller

- His yes to question 1 of the plan. A photo over 2 MB is drawn again in the browser, at most 2,000 px long, after "Read it" is pressed and before it is sent. In that
  time there is no Cancel and no other photo can be chosen, as while it is sent, so an old photo cannot come back.
- Seen in Chromium on the built site with a faked provider, by the hash of what was sent and the photo in the database: a JPEG and a PNG lying on their side came out
  upright, a see-through PNG on white, a file of exactly 2 MB was sent byte for byte, and one byte more was made smaller. The same file in two separate browser sessions gave the
  same hash. A broken file, a JPEG cut off half way and a photo of pure noise (still over 2 MB) were refused in the page's words, and nothing was sent.
- Did not work: making it smaller inside `readPhoto`. Its first look at the list then came later for every photo, small ones too, and two tests saw it. It is a step of its own now.
- The drawing asks for no graphics card (`willReadFrequently`), so that a repeat has the same bytes. Another browser, or a new version of it, may give other bytes: then the
  same photo is read again and takes one more of the 20.
- A very long, thin photo loses most of its width at 2,000 px: 700 x 16,000 becomes 88 x 2,000. The API does the same to a small file, so this is not new.
- Not checked: Safari, Firefox, a real phone and its memory.

## 25 Dec 2026 - Slice 08 (#9): what the second review found

- A good photo over 2 MB was called "not a photo" on a browser that cannot draw it smaller: one `catch` stood round everything. Only a photo that does not decode is called that now.
- Leaving the page while a photo was made smaller still sent it, and spent one of the 20. Nothing is sent now once the visitor has left.
- After a reading that was killed the page could say "Tally kept nothing of your photo" while the photo waited for the nightly clean-up. It no longer says so there.
- "Try again" stood in the words but not on a button, when the answer was lost and the day's last upload was used.
- A see-through photo was black on the dark box before sending. It lies on white there too now.
- When the server took the question but never answered, a page stayed empty without end. Every page that loads its data now says after 30 s that it did not load.
- Left as it is: a 16-bit grey PNG with a see-through colour still comes out black; a very long photo is unreadable at 2,000 px and nothing warns of it.

## 25 Dec 2026 - Slice 08 (#9): seen on the live site

- Each number here was seen once, in Chromium through the live page (`agent-browser`, https://tally-eight-flame.vercel.app/upload), the real models, three dev receipts. The times are the page's own request.
- First try: all five uploads ended in "The AI readers did not answer" after about 1.4 s, and none counted for the cap. After the key in Vercel was looked at again and `main` redeployed, it worked.
  The reason was not read in Vercel's log; a refused key is the likely one.
- dev-053: 18.1 s, 3 models asked, sent to review for its line items. dev-018 as a 3 MB file: sent as 229 KB, 5.3 s, 2 models, auto-approved. dev-042 as a 6 MB file: sent as 369 KB, 5.2 s, 2 models,
  auto-approved. All fields of dev-018 and dev-042 equal CORD's label. dev-053 has two items at Rp 0 that are on the photo and not in the label.
- The same photo again: the same receipt after 0.8 s, still 19 of 20 left. Another visitor: 404 for the reading and the photo, and an empty list. `X-Vercel-Cache` was MISS each time.
- Approve and undo worked, both are in the audit log, and the receipt was back in the queue.
- Not checked: the cost of these three in Rs (Vercel's log was not read), the first nightly clean-up, a real phone, Safari, Firefox, a screen reader.

## 25 Dec 2026 - Slice 09 (#10): the near-duplicate check measured

- `uv run python -m tally.measure_duplicates` (records in `runs/duplicates-48.jsonl`, 163 s, Rs 17.60 by `data/cache/calls.jsonl`; the trial before it Rs 4.61). The rule was fixed before the run.
- 48 altered copies of dev receipts (synthetic, made by the command): 44 flagged, recall 91.7%. 51 pairs of different receipts with the same label total: 0 flagged, so 44 of 44 flags are right.
- Alone, on the copies: total 48, items 45, photo 47. On the 51 pairs: total 51, items 1, photo 0. The pairs are easy: the items alone get 50 of 51 right.
- The 4 misses. dev-022 and dev-036: one reading has extra items at Rp 0, and their names pull the names below 60% alike (the prices leave zeros out, the names do not).
  dev-016: the item name read as nothing and as "3". dev-056: photos 78 points apart, the limit is 76.
- Of the two receipts that are in dev twice, dev-027/044 is flagged and dev-016/038 is not, for the same item name.
- Not changed after seeing this: the rule was fixed first, and these 48 are the measurement.

## 25 Dec 2026 - Slice 09 (#10): seen on the live site

- Seen once, in Chromium through the live page (`agent-browser`, https://tally-eight-flame.vercel.app), the real models, one dev receipt and its altered copy, both made by the code of `tally.measure_duplicates`.
- dev-018: auto-approved. Its copy in the same browser: read the same, confidence 1.00, and still sent to the review queue as a near-duplicate; the link opens the first receipt.
- The same copy from a second browser session: auto-approved, not flagged, and that session gets 404 for both receipts of the first one. This is as decided: a visitor's uploads are compared with their own only.
- `/method` shows the numbers of the command: 44 of 48 copies, 0 of 51 pairs, 1 of 2 repeats.
- Not checked: the cost of these three readings in Rs, a real phone, Safari, Firefox, a screen reader.

## 25 Dec 2026 - Slice 10 (#11): the loader meets the labels of CORD's train split

- He agreed first: labels only, no photo, no model, Rs 0. Train is neither dev nor test, and nothing was tuned on it.
- `uv run --with huggingface_hub python -c "import pyarrow.parquet as pq; from huggingface_hub import HfFileSystem; from tally.cord import REVISION, _label; hub = HfFileSystem(); labels = [text for file in hub.glob(f'datasets/naver-clova-ix/cord-v2@{REVISION}/data/train-*') for text in pq.read_table(file, columns=['ground_truth'], filesystem=hub)['ground_truth'].to_pylist()]; print(len([_label(text) for text in labels]), 'of', len(labels), 'labels read')"`: 800 of 800 labels read.
- Before the fix (the same command at 65e5590~1, with each error caught and counted) 21 of the 800 stopped the loader: 14 with an amount or a quantity written as a list, 6 with an item without a name, 1 with the sub_total section twice. Dev has none of these shapes.
- Others were read without an error, but wrong: cents the loader did not know ("39,200.0" as 392,000, a quantity "1.0" as 10 and "1.00x" as 100) and a rate before the amount ("10% 4,818" as 104,818).
- The rules, fixed before any test label was read: the first subtotal (a later one has the tax or the discount in it), else the last number that is not 0; a missing name is an empty name. By the one-letter rule only a reading with no name, or a name of one letter, matches it.
- Dev's 100 labels come out the same as before, and so does its score: 62/63.
- Left: a label with a typing error ("57,0000") stays as it is written, a weight with three digits ("0.264X") is read as 264, a number after the cents ("1.00 x 2", made up) is read as one with them, and a rate after the amount ("4,818 10%", seen in no label) is read as one number.

## 25 Dec 2026 - Slice 10 (#11): the GitHub secret works, on 5 dev receipts

- `gh workflow run eval.yml --ref ticket-11-test-run-headline -f split=dev -f limit=4` (run 51777882033, 31 s): 8 calls, Rs 0.50. No receipt needed a vote this time, so the third model was not proven yet.
- The same with `limit=5` (run 51778435365) took the first four from the saved answers and asked 3 new questions, one of them a Gemini 3.8 Flash vote. 11 calls and Rs 1.04 in all, none twice, by the `calls.jsonl` in its artifact.

## 25 Dec 2026 - Slice 10 (#11): the test run, read once. The target is missed

- Frozen at c92a1ef, then `gh workflow run eval.yml --ref main -f split=test -f limit=100` (run 51785225004, first attempt, 6 min 28 s). 100 records with one setup hash, 227 calls, none twice, every answer complete, Rs 49.32
  by `runs/test-100-calls.jsonl`: Flash-Lite 100 calls Rs 9.67, Haiku 100 calls Rs 4.73, 27 votes Rs 34.93. Nothing was changed after it.
- `uv run python -m tally.score test runs/test-100.jsonl`, without its list of receipts:

```
command: uv run python -m tally.score test runs/test-100.jsonl
setup hash: 570a40177b7c270d65e13b76a56f550eb5f6db0a50ba695cc8f550a0a5efb96c
threshold: 1.00 (picked on dev, unchanged)
straight-through rate at it: 70/100 (70.0%)
google/gemini-3.5-flash-lite: 66/100 (66.0%) fully correct
anthropic/claude-haiku-5.5: 79/100 (79.0%) fully correct
auto-approved: 70/100 (70.0%), of which fully correct 61/70 (87.1%)
  different receipts among them: 70
  by the strict rule (T12 loosened the scoring after the full dev run): 57/70 (81.4%)
baseline accept all: 76/100 (76.0%) fully correct
baseline one reader, no checks: 66/100 (66.0%) fully correct
curve (receipt score >= threshold: auto-approved, of which fully correct):
  1.00: 70/100 (70.0%), 61/70 (87.1%)
  0.75: 87/100 (87.0%), 71/87 (81.6%)
  0.50: 92/100 (92.0%), 74/92 (80.4%)
  0.25: 94/100 (94.0%), 76/94 (80.9%)
  0.00: 100/100 (100.0%), 76/100 (76.0%)
repeats (equal label, similar photo): 0
failures by type (Tally's fields):
  line_items extra: 37
  line_items missed: 26
  total wrong: 5
  subtotal wrong: 3
```

- Dev was 62/63 (98.4%), so dev flattered Tally: 9 of the 70 approved test receipts are not fully correct, against 1 of 63.
- The 9, each looked at beside its photo and the raw label (sorted by eye):
  - Tally broke its own rule, 4: an add-on read as an item (test-007, test-078), the quantity left in the item's name (test-018 "Propolis Cair 1", test-080 "1 Viet Milk Coffee"). test-018 also has a printed subtotal that the label does not give.
  - The item code read as part of the name, 2 (test-012, test-067). It is printed on the same line and the prompt says "exactly as printed", but the label keeps it apart.
  - The label differs from the print, 3: a missing price (test-026), the total filed as "total_etc" (test-037), "Superice Cauburry" for a print that reads like "SpcPrice Cadburry" (test-050).
- In all 9 both readers agreed and the sums passed, so the confidence was 1.00: two readers that make the same mistake are not caught. No threshold helps, 1.00 is the highest.
- The total equals the label on 69 of the 70 approved receipts. The other is test-037, whose label has no total (the photo says 20.000, as read). This was counted after the result and is no replacement for it: the target was every field.
  `uv run python -c "from tally.cord import load_split; from tally.receipt import EvalRecord; labels = {r.id: r.label for r in load_split('test')}; records = [EvalRecord.model_validate_json(line) for line in open('runs/test-100.jsonl', encoding='utf-8')]; approved = [r for r in records if r.verdict.outcome == 'auto-approve']; print(len(approved), 'approved, total differs on', [r.receipt_id for r in approved if r.verdict.fields.total != labels[r.receipt_id].total])"`
- The 15 wrong ones in the review queue: discount lines read as items (test-031, 033, 039, 061), add-ons as items (008, 096), quantity or unit price in the name (043, 070, 071), a total taken from the cash or card line where the label has none
  (039, 057, 076), and a name that differs from the label (009, 016, 051, 059). test-009 also has a total that the label does not give, test-096 lacks the subtotal.
- The loader does not know `itemsubtotal`, the only place where the label of test-012 has its prices. Not fixed: test-012 stays wrong by its item codes, and the other two receipts with that key have a `price` too, so no count changes.
- Inside the test split no receipt repeats. One photo is in both splits: test-038 is dev-059 (0 of 256 points apart), approved and right. The other 6 pairs with the same total and items are 98 or more points apart. It stays in the count, the split is CORD's.
  `uv run python -c "from tally.cord import load_split; from tally.duplicates import points_apart, same_items, same_total; dev, test = load_split('dev'), load_split('test'); [print(a.id, b.id, points_apart(a.image, b.image), 'of 256 points apart') for a in dev for b in test if same_total(a.label, b.label) and same_items(a.label, b.label)]"`

## 25 Dec 2026 - Finish: one review of the whole project

- Two reviews of everything since aaacdbc, one against the standards, one against the 56 stories: nothing that blocks. 54 stories are met. Story 2 is met in part, the target was missed; story 12 too, an upload gets no boxes.
- Three lines could be broken with every test still green: the test report's straight-through rate, a 502 counted as unpaid, the cookie renewed by an upload. Each has a test now that was seen to fail.
- The dev run's call log was only in a GitHub artifact that goes on 22 March 2027. It is `runs/dev-100-calls.jsonl` now, and the command in MODELS.md gives the same Rs 26.09 and medians from it.
- The README named two scoring rules as later than the dev run. The way a label with several numbers is read came later too (65e5590), and it says so now.

## 25 Dec 2026 - Ship gate: secrets, and the words

- Every commit and file in the git history (1,164 objects) and the live site's 18 scripts and styles, searched by a script that is not in the repo for the keys in
  `.env` and for the usual key shapes: no secret found. The only hits are throwaway `localhost` test databases. The keys replaced on 24 Dec were searched by shape only.
- README has a screenshot, "Design decisions" and "What didn't work". New: `learn/STUDY-GUIDE.md`, `docs/VIDEO-SHOT-LIST.md`, and `INTERVIEW.md` has its 15 questions.

## 25 Dec 2026 - Ship gate: a rollback, a secret scan in CI, the live site

- Rollback practised on the live site: an invisible mark on `/method` was live 35 s after its push, and gone 33 s after the push of its `git revert`. Steps in SETUP.md, step 6. Vercel's own Instant Rollback was not tried.
- CI scans the whole git history for secrets with gitleaks (job `secrets`): 193 commits, none found. It does catch one: a made-up key, committed and then deleted in a throwaway repo, failed the scan.
- Known holes in the packages, looked up once: npm none; Python one, CVE-2026-137940 in Pillow 13.0.0, with no fixed version yet. It needs Pillow's ImageMath, which Tally never uses.
  Not in CI: it would turn red with nothing for us to change.
- The live site walked along the shot list at 1280 px: receipt, review with a corrected discount, approve, undo, reject, audit log, result. At 360 px all 7 pages opened with nothing wider than the screen, and one approval was saved. No page errors.
  No upload was sent, because it costs money. The shot list was wrong once: a receipt prints by itself, "Print receipt" shows only after "Tear off".
