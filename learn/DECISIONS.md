# Decisions (Tally)

Short versions of portfolio decisions D65-D67 (`C:\My-Portfolio\DECISIONS.md` has the full ones). Newest last.

## T1 - Tally: an expense-claims desk that reads receipts (D65)
- **Chosen:** a fictional company's claims desk reads employee receipts. Headline = straight-through rate on a
  frozen test split, threshold set on dev so auto-approved receipts are >= 97% fully correct, plus the curve.
  Live demo (cached samples + uploads under a daily cap), working review screen, validation checks, duplicate
  detection, idempotent upload, audit log. Out: email intake, queues, multi-tenant, login.
- **Given up:** invoices (rare labelled data) and claim forms (no public data).
- **Interview:** "Tally tells an expense team what share of receipts it can approve with no human at 97% fully
  correct, and sends the rest to a reviewer with the doubtful fields lit up."

## T2 - CORD v2, two readers, Vercel + Neon (D66)
- **Chosen:** CORD v2 (CC BY 4.0; dev 100, test 100), Jakarta setting. Two model readers + validation rules;
  confidence from reader agreement + the receipt's own arithmetic, calibrated on dev. Baselines "accept all"
  and "one reader, no checks". Scoring: numeric match, normalised text, line items as a multiset, fully correct
  = every scored field. Next.js + FastAPI function on Vercel, Neon Postgres, Langfuse.
- **Given up:** SROIE (licence unverified), OCR word scores (needs PyTorch, no free host), Docker hosting.
- **Interview:** "No free model gives probabilities any more, so I built confidence from two readers disagreeing
  and the receipt's own arithmetic, and calibrated it on a held-out split."

## T3 - Rs 0, pilot first, long runs in Actions (D67)
- **Chosen:** readers Gemini 3.8 Flash (no-billing project) + GLM-5.3-Flash `:free`; Gemini 3.5 Flash-Lite votes
  on disagreements and is the backup reader. First ticket = pilot on 30 dev receipts (go if best reader >= 70%
  fully correct and the auto-approved set is clearly cleaner). Full runs: dev once, at most one dev re-run, test
  once after the freeze, all in GitHub Actions; laptop runs <= 10 min.
- **Given up:** a Gemini Pro tie-breaker, an unlimited live demo, a custom domain.
- **Interview:** "The eval is 200 receipts, so I sized it to fit free tiers: paced, cached, and a one-day pilot
  before I built anything."

## T4 - Slice 01 building blocks (#2)
- **Chosen:** CORD loaded from one pinned parquet with `httpx` + `pyarrow` (the test file is never listed, so it
  cannot be downloaded); every model through its OpenAI-compatible chat endpoint with `httpx`; the answer held to
  the pydantic `ReceiptFields` schema via `response_format`; cache = one JSON file per request hash in
  `data/cache/`. Text matches on letters and digits only (any script), case-folded. Label strings like
  "Rp. 99.000" become whole Rupiah; cents round ("5272.73" -> 5273); a minus sign is kept on line items (a
  discount line) and dropped on the discount field, which is always positive. A malformed answer stays cached.
- **Given up:** the `datasets` library (many dependencies), provider SDKs (two code paths), a SQLite cache (hard
  to read and to save back in Actions), retry in the gateway (a failed call stops the run; the re-run resumes from
  the cache; the runner in #4 decides on retry).
- **Interview:** "Every model call goes through one function that refuses non-free models and caches by request
  hash, so re-running the eval costs nothing."

## T5 - Reader 2 is Nemotron, not GLM (#3 plan, 21 Dec 2026)
- **Chosen:** `nvidia/nemotron-3.5-super-vl:free` on OpenRouter as reader 2: `z-ai/glm-5.3-flash:free` is no longer
  listed and GLM's only free model (`glm-5.3:free`) reads text only. Kept at OpenRouter's 50 req/day; the backup
  rule now swaps a reader only if its limits can't finish the dev run within 3 days. Pilot "clearly cleaner" = at
  threshold 1.0, >= 5 receipts auto-approved and their fully-correct share >= 10 points above "accept all".
- **Given up:** Gemma 4 (free, but Google: likely the same blind spots as Gemini); Flash-Lite as reader 2 (same
  family, so agreement would mean less); the "< 100 req/day" swap rule (it would have forced that).
- **Interview:** "The second reader has to fail differently from the first, so when the free GLM vision model
  disappeared I picked NVIDIA's over Google's Gemma, and accepted 50 calls a day."

## T6 - Reader 2 is DeepSeek on Munito, not Nemotron; the gateway retries (#3, 21 Dec 2026)
- **Chosen:** `deepseek-ai/deepseek-v4.1-flash-1017` on Munito's free tier (OpenAI-compatible, 200 req/min, 2M
  tokens/day, no training on inputs). Nemotron's free image calls failed for hours (Nvidia's screening was down),
  and GLM, Gemma (AI Studio and OpenRouter) and Gemini were all busy that same day. It read 3 of 5 dev receipts
  fully correct on its first try (NOTES). The gateway now waits 15/60/180 s and retries on 429/503, which reverses
  T4's "no retry in the gateway": every free provider answered busy that day, and a stopped run cost a person's time.
- **Given up:** Gemma 4 (busy, and Google like reader 1); Mistral (free plan dropped API use in Nov 2026); a $10
  OpenRouter top-up (Rs 0); arena.ai, river.ai, Opper (no free image API); a young provider's track record.
- **Interview:** "When the free NVIDIA reader went down for hours, I swapped in DeepSeek from another free
  provider, still a different family than Gemini, and made the gateway ride out the busy answers itself."

## T7 - Reader 1 is Flash-Lite; Gemini 3.8 Flash only votes (#3, 21 Dec 2026)
- **Chosen:** Gemini 3.5 Flash-Lite reads every receipt (15 req/min, 500 req/day), DeepSeek stays reader 2, and
  Gemini 3.8 Flash reads only where they disagree. 3.8 Flash's free tier is 20 requests a day (its own 429), so
  as reader 1 the 100-receipt dev run takes 5+ days and the live demo dies after 20 uploads; the MODELS.md rule
  (T5) says swap for Flash-Lite. Head-to-head on dev-000..007, fully correct: 3.8 Flash 6/8, Flash-Lite 4/8,
  DeepSeek 4/8. The whole check after the swap, all from cache: final fields 6/8 fully correct, auto-approved
  3, all right (before: 4, all right). The vote puts the strongest model exactly where the other two differ.
- **Given up:** 3.8 Flash as reader 1 over 5+ days (breaks the 3-day rule and the demo); Gemma 4 31B as reader 1
  (14.4K req/day, read dev-001 right, but 503 "high demand" on 6 of 7 tries that evening).
- **Interview:** "The best model's free tier was 20 calls a day, so I measured all three head to head and gave
  it the one job where it matters most: breaking ties. Approved receipts stayed as accurate; a few more went to
  review."

## T8 - Shrink only the images a provider refuses (#3, 22 Dec 2026)
- **Chosen:** `llm.py` shrinks an image over 10 MiB to 3/4 size (again if needed) with Pillow before any model sees
  it. Munito refused dev-027 (10.17 MiB) and read dev-003 (9.81 MiB); 4 of 100 dev receipts are over the line.
  Flash-Lite read dev-027 the same at both sizes, all fields right.
- **Given up:** shrinking every image (throws away the cached answers and changes what was measured so far);
  sending those receipts straight to review (counts a provider's limit as a reading failure).
- **Interview:** "Four receipts were too big for one provider, so I shrank only those, and checked that the same
  model read one of them identically before and after."

## T9 - One prepaid provider; reader 2 is Claude Haiku 5.5 (#3, 22 Dec 2026)
- **Chosen:** all three models through aicredits.in, prepaid by UPI with no card, so the credit is the hard spending
  cap. This replaces "Rs 0" for models only (T3): the free tiers stalled the pilot at 15/30 with 502s, 503s and a
  20-a-day limit. Reader 2 changes too. On dev-000..019, fully correct: Haiku 5.5 15/20 at 2.5 s, DeepSeek 12/20
  at 21 s and four times the price. Every image is sent as a full-size JPEG (replaces T8), because the
  provider refuses messages over 5 MiB. All 30 pilot receipts were read again, so no provider is mixed.
- **Given up:** Qwen 3.8 Flash (right on 15 of the 17 it answered, but 18 s a call and 3 timeouts); GPT-6 Luna and
  GLM 5.3 Flash (3 of 9 and 2 of 7); low thinking for the vote (cheaper, but got the first two votes it was tried on
  wrong). Cost: a reseller that sees the receipts, and reader 2 was picked on 20 of the pilot's own 30 receipts.
- **No saved run:** the DeepSeek, Qwen, GPT-6 Luna and GLM numbers above, and any
  comparison with them, came from a scratch script whose answers were not saved. They can't be reproduced: they are here
  only as the reason for the choice, never for the README, the site or an interview. Haiku's 15/20 can be: it is in
  the first 20 records of `runs/dev-30.jsonl`.
- **Interview:** "Free tiers blocked my pilot for two days, so I moved to a small prepaid credit, tried
  several second readers on the same receipts, and picked Claude Haiku 5.5, which got 15 of the first 20 fully right."

## T10 - Settled before the freeze (#4, 22 Dec 2026)
- **Chosen:** on tax, service charge and discount a printed 0 and a blank count as the same (7 of 100 dev labels
  print a 0 there), in scoring and when readers are compared. Merchant and date leave the spec: CORD blurs them, and
  the near-duplicate check doesn't need them. The eval workflow starts by hand only. Image boxes come from their own
  small call after the verdict, outside the freeze, Flash-Lite tried first. Each visitor gets a private copy of the
  sample review queue and audit log. With the 0 rule in, the prompt and rules are frozen as they were in the pilot.
- **Given up:** a nightly timer (a dev run now takes minutes, not days); boxes in the reader prompt (would change what
  is frozen); one shared review queue (strangers would see each other's edits).
- **Interview:** "Before freezing I fixed one scoring rule: a printed zero tax and no tax line mean the same claim, so
  counting them as an error would have measured the label's style, not the reader."

## T11 - What is frozen, and how a call is traced (#4, 22 Dec 2026)
- **Chosen:** one setup hash over the three request bodies `llm.py` really sends (for one fixed small image), the field
  names, and the source of `check.py`, `rules.py`, `matching.py`, `llm._as_jpeg` (what a large image goes through, which
  the small one can't show) and the `Verdict` class (its score). Every eval record carries it, a test pins it, and
  the test split opens only when `freeze.txt` holds it. The threshold is outside, because dev picks it afterwards.
  Tracing is one HTTP POST per model call to Langfuse, sent after the answer is saved, without the image.
- **Given up:** a version number raised by hand (easy to forget); hashing every file (a change to the report would look
  like a new setup), so even a comment in the hashed code changes the hash; the Langfuse SDK (a new dependency and a
  background thread to flush); sending a lost trace again (the call log still has its tokens and cost).
- **Interview:** "The hash covers the exact requests and the code that turns answers into a verdict, so if I touch the
  prompt after the freeze, a test fails and the test split stays shut."

## T12 - One letter off the label is not a misread (#4, 22 Dec 2026)
- **Chosen:** scored against the label, an item name one letter off (added, dropped or changed, never a digit) is the same
  item if the price and the quantity match, and a blank quantity counts as 1. Decided **after** the full dev run, before the test run,
  because no threshold reached 97%. Of the 4 approved but wrong receipts, 3 were the label's print damage or style
  ("BRE/D", "<FC Winger", a quantity left inside the name). Threshold 1.00: 62/63 (98.4%), by the strict rule
  59/63 (93.7%); the report always prints both. The rule sits in `scoring.py`, outside the setup hash: no reading, vote or
  approval changes, and nothing was paid again.
- **Given up:** the same loose match between the two readers (70 approved, but 67 right, 95.7%: a disagreement of one
  letter is a useful warning); leaving "no threshold" as the result; correcting CORD's labels by hand. Cost: a real misread
  of one letter now passes, the rule was picked on the receipts it is measured on, and one more wrong (61/63,
  96.8%) would miss 97%.
- **No saved run:** the 70 and 67 above came from a scratch script on the saved answers: only a reason for the choice, not
  for the README, the site or an interview.
- **Interview:** "My first full run missed the target, 93.7% against 97. Three of the four errors were not misreads: two
  labels copied a damaged print, one left the quantity inside the name. So I loosened two scoring rules before opening the
  test split, and I publish the strict number beside the result."

## T13 - Sample receipts: one Vercel project, one storage module, photos in the database (#5, 22 Dec 2026)
- **Chosen:** Next.js and FastAPI in one Vercel project with its Services feature: one address, no CORS, both deployed and
  rolled back together. `storage.py` uses SQLAlchemy Core, so the same tables and queries run on Neon and on the SQLite
  file of the laptop and the tests. The 8 photos sit in the database as the JPEGs the readers saw. Answers are cached for a
  day at Vercel's edge, so most visitors never wake Neon. pyarrow moved to the `dev` group: the API never reads parquet.
- **Given up:** two Vercel projects (finished features only, but two setups that can drift; the fallback if Services
  fails); psycopg and sqlite3 by hand (one dependency less, two ways to write every query); a file store for the photos (one more
  account for about 1.3 MB). Cost: Services is Beta and not deployed yet, a new seed can take a day to show, and a bug that only
  Postgres has can pass the SQLite tests.
- **Interview:** "The samples are saved results, not live calls, and a test proves that opening one never reaches a model.
  So opening a sample can't spend my credit." (Uploads do spend it, under a daily cap: T16.)

## T14 - The command that prints the result also publishes it (#6, 23 Dec 2026)
- **Chosen:** `tally.score --save` prints the report and puts its counts in a `reports` table, one row per split; the API gives
  test first, then dev, so the test run becomes the headline with no code change. A run of part of a split,
  of another setup or approved at another threshold is not saved. The curve is a line with one dot per threshold and
  straight pieces between them: confidence has five values, so five points were measured and nothing between them.
- **Given up:** letting `tally.seed` write it too (rewrites the samples each time, and needs a split option for #11); a JSON file
  in the repo (a second copy of the result that can go stale); a smooth curve (draws values nobody measured). Cost: one more
  step by hand, and a report saved without a deploy can take a day to show.
- **Interview:** "The same command that prints my result saves it for the site, so the page can't show a number the eval
  didn't give."

## T15 - The review: a copy per visitor on the first save, one set of rules, boxes from a square photo (#7, 23 Dec 2026)
- **Chosen:** the queue is the shared samples with the visitor's own `reviews` rows laid over them, named by a random `HttpOnly` cookie;
  looking writes nothing. A decision and its audit event are saved in one transaction, so there is never one without the other, and a
  second click is refused. While editing, the API runs the frozen `rules.py`. A receipt may be approved while its sums fail
  (dev-095: the shop's own print does not add up), never without a total. The doubtful line items come from the saved readings, with no
  model. The image boxes come from one Flash-Lite call per receipt, run by hand and saved: the photo goes on a square canvas and the
  model writes the line's text before its box. The trial is in `learn/plans/slice-06.md`.
- **Given up:** the rules a second time in TypeScript (faster, but the two can drift apart); copying the queue for every visitor and
  bot that only looks; finding boxes when a visitor opens a receipt (a public page would spend my credit); the box alone on the photo as
  it is (simpler, but sometimes one line off on tall photos). Cost: every check while editing is a request, a box is only a hint, and
  nothing deletes old rows until #9.
- **Interview:** "The model that finds the boxes was sometimes one line off on tall photos. I did not buy a bigger model: I put the photo on a square
  canvas, and on my four samples every box then stood on its line."

## T16 - Uploads: private rows apart from the samples, a cap that counts money, a nightly clean-up (#9, 24 Dec 2026)
- **Chosen:** uploads have their own table, and every query for one asks for the visitor too, so an id alone opens nothing. One database transaction saves
  the photo and takes one of the day's 20 places; a unique key (visitor and file hash) and the lock on the day's row settle quick taps and
  simultaneous uploads. Every reading that starts counts, also a failed one, and is given back only when surely nothing was paid (refused, or never
  connected). The frozen receipt check reads uploads unchanged: `llm.for_a_visitor` tells the gateway through a context variable to
  write no cache file, send no trace, and stop after 100 seconds. Vercel's cron job calls the clean-up every night.
- **Given up:** uploads in the samples' table (one forgotten filter would show a private photo, and samples are cached for everybody);
  sharing a reading between two visitors who send the same photo (cheaper, but the quick answer would tell that somebody else sent it); cleaning up only when somebody
  uploads (in a quiet week nothing would be deleted). Cost: one visitor can use the whole day's cap, and a provider that fails after it was paid costs the site a place.
- **Interview:** "Two taps at the same moment must not pay twice, and 25 uploads at once must not pass a cap of 20. I let the database decide both in one
  transaction, and tried it on a real Postgres, because SQLite lets only one writer in and would hide a mistake."

## T17 - Near-duplicates: three conditions, the visitor's own uploads, always to a person (#10, 25 Dec 2026)
- **Chosen:** an upload is flagged when the total is equal, the items have the same prices and names at least 60% alike, and the photos differ in at most 76 of
  256 dHash points. All three, because each alone fails: 62 pairs of different dev receipts share a total, and receipts of one shop look alike. A flagged one
  is never auto-approved, whatever its confidence (his answer): paying a claim twice costs more than one look. Compared with the visitor's own uploads only,
  because naming a stranger's would tell that somebody else sent it. No hash is stored: the earlier photo is in the database, and is only loaded when total
  and items match. The limits were picked on the odd-numbered dev receipts and fixed before 48 altered copies of the even ones were read: 44 flagged, and 0 of 51 same-total pairs.
- **Given up:** changing the rule after the 4 misses, although two come from items at Rp 0 and look easy to fix: these 48 are the measurement, not tuning data.
  pHash (missed more copies at the same number of wrong flags) and a package for it. Cost: a new photo of the same paper from another angle is likely missed, and that is not measured.
- **Interview:** "Precision is 44 of 44, but I say on the page that the test is easy: the items alone get 50 of the 51 pairs right. The hard case is the same
  order at the same shop on another day, and the data has none."

## T18 - The test run: once, whole, from `main`, and published as it came (#11, 25 Dec 2026)
- **Chosen:** the words for a miss, the guards and `freeze.txt` were public on `main` before the first test receipt was read. The eval workflow then read the 100 test
  receipts from `main`, with a cache per split, so a stopped run goes on without paying twice. The test split is read whole or not at all, so there is one file of records and it is never
  overwritten. The score command takes the threshold from dev and has no option for another. Two receipts are the same only when their labels are equal and their photos similar.
  The result is a miss: 61 of 70 approved receipts fully correct (87.1%), 57 of 70 by the strict rule, against 62 of 63 (98.4%) on dev. Nothing was changed after it.
- **Given up:** a fix and a second test run (the prompt broke its own rule in 4 of the 9 wrong receipts, but a second look would make test a tuning set); an excuse beside the number, although in
  3 of the 9 the label differs from the print. Cost: the headline misses its own target.
- **Interview:** "In all nine mistakes both readers agreed and the sums passed. Two readers that make the same mistake are not caught by comparing them, and dev did not
  show it: maybe too small, maybe too tuned."
