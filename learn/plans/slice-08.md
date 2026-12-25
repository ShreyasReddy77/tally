# Slice 08 - Upload your own receipt (#9)

**What:** a visitor drops a receipt photo on `/upload`, the real readers read it, and it opens on the receipt page the samples have: approved, or waiting in
their own review queue. **Why:** it is the only part of the site where a visitor sees the models work on something Tally has never seen. Budget Rs 5:
the trial used Rs 0.68, the live check needs about Rs 2.

```mermaid
flowchart LR
    WEB["/upload"] -->|"POST /api/uploads<br/>the file itself"| UP["upload.py<br/>decode, claim, check"]
    UP -->|"one row, one of today's 20"| DB[("storage.py<br/>new: uploads, upload_days")]
    UP --> C["check.check_receipt (frozen)"] --> G["llm.py, for a visitor:<br/>no cache file, no trace, 100 s at most"]
    WEB -->|"GET /api/uploads, each second"| DB
    DB --> R["/receipt/up-..., /review/up-..."]
    CRON["Vercel cron, once a night"] -->|"GET /api/cleanup"| DB
```

## Questions for him

1. **May the browser make a photo over 2 MB smaller before it is sent?** **Yes (his answer, 25 Dec).** A phone photo is often over 2 MB, so a visitor on a phone would
   have met a refusal first. `fitted` in `web/lib/upload.ts` draws it again at most 2,000 px long, as JPEG, upright and on white, without a dependency. A file of 2 MB
   or less is sent as it is, and the server's 2 MB limit stays.
2. **The look** of `/upload`: he sees it (desktop, phone, light, dark, and a recording of the reading) before it goes live, as always.

Good to know, nothing to decide: 20 uploads every day at the dev run's average (Rs 42.26 per 100 receipts) is Rs 8.45 a day, so somebody who uses the whole cap
daily empties the Rs 100 of `tally-live` in about 12 days. Uploads then stop with a message; the samples go on.

## Trial results (24 Dec 2026, one real check with the live key, Rs 0.68)

`trial.py` in the scratchpad, not in the repo. dev-022 at 97% size, saved as a phone would (lying on its side, with the EXIF mark that says how to turn it), then turned
upright and saved as JPEG the way this plan does it, then `check_receipt`. No trace, nothing written to the repo or Neon.

| Call | Seconds | Rs |
|---|---|---|
| Gemini 3.5 Flash-Lite | 1.6 | 0.097 |
| Claude Haiku 5.5 | 1.7 | 0.025 |
| Gemini 3.8 Flash, the vote | 9.1 | 0.560 |
| **Whole check** | **12.5** | **0.683** |

1. **The key `tally-live` works** and pays for all three models. (The vote ran with a 5,500 token limit instead of 8,000, so that the trial could not pass Rs 3; it used 1,088.)
2. **The verdict:** review queue, score 0.75. Flash-Lite read "Free Mini Candle" and "Large Box" as items without a price, Haiku did not, the vote sided with Haiku. The
   fields equal CORD's label, so a person would only have to press Approve.
3. **The same image again:** 0.01 s, no call, from the cache file. On Vercel that file does not exist, so repeats must be answered by the database.
4. **How long it can take:** the vote's slowest was 66.8 s in the dev run. Usual is about 6 s, about 16 s with a vote (MODELS.md has the command).
5. **Turning the photo is ours to do.** `llm._as_jpeg` is frozen and ignores the EXIF mark: without our step the readers get a receipt lying on its side.

## What was checked, and what it means

| Question | Found (24 Dec 2026) | So |
|---|---|---|
| Time | Hobby: 300 s, default and maximum ([docs](https://vercel.com/docs/functions/limitations)). `services.api.functions."**/*.py".maxDuration` can set less ([docs](https://vercel.com/docs/services/config-reference)) | `vercel.json` needs no duration. The gateway gives up after 100 s by itself |
| Request size | 4.5 MB, then Vercel's own 413, before our code | The page makes a photo over 2 MB smaller first, and shows our words for any 413 |
| Bundle | 500 MB for Python. Our packages for Linux: 61 MB. Vercel installs with `uv sync --no-dev` ([source](https://github.com/vercel/vercel/blob/main/packages/python/src/uv.ts)), so no pyarrow. `httpx` and `pillow` are deployed already | No new package. `python-multipart` is not needed: the file is sent as the request body |
| Disk | Read-only; `llm.py` writes `data/cache` | A visitor's call writes no file |
| Tracing | `trace_call` sends the whole answer: every item and amount, and an id made from the image | A visitor's call is never traced, in code, not only because the keys are missing on Vercel |
| Logs | A database error prints the values of the statement: the fields, part of the photo | `hide_parameters=True` on the engine (tried: the value is gone). One log line per call: the upload's id, the model, tokens and Rs or why it failed, seconds. No answer, no hash |
| aicredits.in | "We normally keep request and response content (prompts and responses) for 7 days and then delete it" ([privacy](https://aicredits.in/privacy)). It does not say how long Google and Anthropic keep it | The warning says exactly that |
| Nightly clean-up | Vercel cron is free on Hobby, once a day, some time in the chosen hour, may miss a night | Used. **Why it is needed:** if rows went only when somebody uploads, a quiet week would make "deleted after 7 days" untrue. His "no nightly timer" was about eval runs |
| Neon free | 1 GB, and 6 hours of restore history | 140 photos (20 a day, 7 days) are at most 0.5 GB. A deleted row can be restored for 6 more hours |
| HEIC | Pillow cannot read it. WebKit reports say an iPhone turns HEIC into JPEG when `accept` lists JPEG and not HEIC | `accept="image/jpeg,image/png,image/webp"`, and words for the rest. To be seen on a real iPhone |

## Checks first (K2)

`tests/test_upload.py`, through `TestClient` with SQLite in `tmp_path`, the provider faked at the HTTP edge. `web/lib/upload.test.ts` for the words.

| Acceptance criterion | Check | Expected |
|---|---|---|
| 1. Over 2 MB | `test_a_file_over_2_mb_is_refused`: 2 MB + 1 byte, once with and once without a `Content-Length` | 413 and the words below; no call, no row. Exactly 2 MB passes the size check. The page makes a larger photo smaller first (`upload.test.ts`, and `agent-browser` for the drawing itself) |
| 1. Not an image | `test_a_file_that_is_not_a_photo_is_refused`: text named .jpg, PDF, GIF, HEIC header, empty, a cut-off JPEG, PNG and WebP | 415 and the words; no call, no row, still 20 left |
| 2. Same image twice | `test_the_same_image_again_gives_the_same_receipt` | Same id, one row, 2 calls in all, 19 left |
| 2. Double tap | `test_a_second_tap_while_the_first_is_read_spends_nothing`: the fake provider holds the first call | Second answer 202 with the same id; 2 calls in all |
| 3. Two visitors | `test_an_upload_shows_only_for_the_visitor_who_sent_it`: B asks for A's list, receipt, photo, review, decision and undo | Empty, then 404 each time, word for word the 404 of an id that never was |
| 4. Seven days | `test_uploads_older_than_7_days_are_deleted`: `storage.datetime` faked | At 7 days minus a minute all is there. After: the clean-up removes the upload, its photo, its review and its audit events |
| 5. Cap | `test_the_21st_upload_of_the_day_is_refused`, and the 1st of the next UTC day is taken | 429 and the words; no call |
| 5. All at once | `test_simultaneous_uploads_never_pass_the_cap`: 25 threads, 25 images. On a real Postgres too: `test_simultaneous_claims_never_pass_the_cap` in `tests/test_postgres.py` | Never more than 20 read |
| 6. Warning | `agent-browser`: the text stands above the drop box and beside "Read it", at 1280 and 360 px | Seen before anything is sent |
| 7. Live (V6) | Going live, step 5 | Verdict read, Rs written down |

| Edge case | Check |
|---|---|
| Another visitor sends the same image | `test_the_same_image_from_another_visitor_is_read_anew`: new id, new calls, one more of the 20. Nothing in the answer tells that the image is known |
| Never cached | `test_upload_answers_are_never_cached`: `private, no-store` on every `/api/uploads` answer, photo and refusals too |
| Review works on it | `test_an_upload_in_the_review_queue_can_be_approved_rejected_and_undone`: the queue, then each step, then the audit log. B's queue does not have it |
| Auto-approved | `test_an_approved_upload_has_a_receipt_and_is_not_in_the_queue` |
| Provider down | `test_when_the_readers_do_not_answer_nothing_is_kept`: 402, 503, lost connection: 503 and the words, no row, still 20 left, the same photo can be sent again |
| Fails after a paid answer | `test_a_reading_that_was_partly_paid_counts`: reader 2 fails, or a call times out: no row, 19 left |
| Slow provider | `test_a_visitors_check_gives_up_in_time`: clock faked: no call starts after 100 s, no 15 to 180 s waits |
| Reading killed half way | `test_a_dead_reading_can_be_sent_again`: a row with no verdict, 5 minutes old, is replaced and not listed. `test_the_clean_up_deletes_readings_that_died_and_no_other` |
| Sent again meanwhile | `test_a_reading_that_ends_after_it_was_sent_again_leaves_the_new_one_alone` |
| Fails after midnight | `test_a_reading_that_fails_after_midnight_gives_its_place_back_to_the_day_before` |
| Turned photo | `test_a_phone_photo_is_turned_upright_and_loses_its_metadata`: the stored JPEG is upright and has no EXIF (so no GPS) |
| Bomb | `test_a_photo_with_too_many_pixels_is_refused_before_it_is_decoded` |
| See-through, 16-bit grey | `test_a_see_through_photo_is_laid_on_white`, `test_a_photo_in_16_bit_grey_keeps_its_greys` |
| Many large photos at once | `test_photos_are_decoded_one_at_a_time` |
| Large photo | `test_a_large_photo_is_kept_at_2000_pixels` |
| No trace, no file | `test_an_upload_leaves_no_trace_and_no_cache_file`: Langfuse keys set, fake Langfuse gets nothing, `CACHE_DIR` stays empty |
| Logs | `test_a_database_error_never_prints_a_receipt`, `test_a_failed_call_leaves_one_line_that_says_why` |
| Clean-up cannot hurt | `test_the_clean_up_never_touches_samples_reports_or_boxes`: clock 10 years ahead: these four tables are row for row the same |
| Reviews of samples | `test_old_reviews_and_audit_events_are_deleted`; a review decided again on day 5 stays until day 12 |
| Clean-up and a decision at once | `test_a_decision_saved_while_the_clean_up_runs_is_kept`, on Postgres only |
| Clean-up twice | The second one answers 204 and changes nothing |
| Pages stay free | `test_samples_are_served_with_no_model_call` gets `/api/uploads`. The old import test becomes `test_api_starts_without_pyarrow` |
| Nothing frozen moved | `test_setup_is_still_the_frozen_one` passes untouched. `test_llm.py` passes untouched: the eval's gateway behaves as before |
| Web words | `upload.test.ts`: the refusals, the pill for each step, the size check |

Commands: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src tests`, `uv run pytest -q`; in `web/`: `npx biome ci`, `npm test`, `npm run build`.
155 Python tests pass today. For each new test, break the line it guards once and see it fail.

## Database

Two new tables. No old table changes, so no migration; the `shortcut:` comment in `storage._open` loses its "#9".

| Table | Columns |
|---|---|
| `uploads` | `id` (key), `visitor`, `content_hash`, `image` (our JPEG), `verdict` JSON (null while it is read), `calls` (model calls started), `at` (UTC, ISO text). Unique: `visitor` + `content_hash` |
| `upload_days` | `day` (key, UTC date), `used` |

- **Its own table, not `receipts`:** samples are public and cached for a day at the edge. A private photo must not stand where one forgotten filter shows it.
- **The id:** `up-` and 12 random hex characters. It is no secret and never needs to be: every query asks for the visitor too.
- **The hash** is the SHA-256 of the file as it was sent.
- **One transaction claims an upload:** insert the row; make today's `upload_days` row if there is none (`ON CONFLICT DO NOTHING`); `UPDATE ... SET used = used + 1 WHERE
  day = today AND used < 20`. No row changed: the cap is reached, and everything rolls back. A clash on the unique key: this visitor sent it before, and nothing
  is spent. Tried on SQLite with 16 threads: the same image 8 times gave 1 claim; 40 more images gave 19 and 21 refusals.
- **#10 is not blocked:** the photo, the total and the items of all a visitor's uploads are there to compare; an image hash can be worked out from the photo or get its own table.

## Approach, part A: Python

**`llm.py`**, not in the frozen part (the hash covers the request and `_as_jpeg`):
- `_call_provider` only calls and returns the answer with its log line. `ask` then does what it did: save the file, log, trace.
- `for_a_visitor(on_call)`, a context manager over a `ContextVar`, because `check_receipt` is frozen and cannot hand anything down. Inside it `ask` reads and writes
  no cache file, sends no trace, prints the short log line, gives each call only what is left of `VISITOR_SECONDS = 100`, and retries a busy provider once after 3 s, never
  a timeout (it may have been paid). `on_call` runs as each model call starts.

**`upload.py`** (new). Hides everything between a file and a receipt:
- `as_photo(file) -> bytes`: `Image.open(..., formats=("JPEG", "PNG", "WEBP"))`, so the content decides, never the name or type, and no other decoder is reachable.
  Refuses over 50 million pixels from the header alone. Then upright (`ImageOps.exif_transpose`), white where it is see-through, RGB, at most 2,000 px on the long side, JPEG 90, which drops EXIF and GPS.
  One photo at a time: decoding 50 megapixels takes hundreds of MB.
  Why 2,000: pure noise at that size is 3.6 MB, under aicredits' 5 MiB as base64 and Vercel's 4.5 MB answer. 85 of the 100 dev photos are not larger.
- `read_upload(visitor, file) -> storage.Upload`: decode, claim (known already: answer that one), `check_receipt` inside `for_a_visitor`, save the verdict. If anything
  stops it, a `finally` drops the row, so no half-made receipt is left. Decoding comes before the claim: a refused file costs nothing.

**What counts against the 20:** every reading that starts, also a failed one, because the money may be gone. Given back only when it surely is not: the first call was
refused or never connected. A repeat never counts. The day is UTC: Windows has no time zone data without a new package, and the page shows the time on the visitor's own clock.

**`storage.py`:** `claim_upload`, `count_call`, `finish_upload`, `drop_upload`, `list_uploads`, `load_upload`, `load_upload_image`, `uploads_left`, `delete_expired`.
All reads leave out what is older than 7 days, so a missed night never shows an expired receipt.

**`delete_expired()`** takes no argument, so nothing can point it at anything. It names three tables: the expired uploads, and readings that died, with their reviews and events; then `audit_events` older
than 7 days; then `reviews` with no event left. `reviews` has no time of its own, but every decision and undo writes an event in the same transaction, so its last event is its age.

**`api.py`** (`/api/uploads` joins the `private, no-store` rule):

| Route | Gives |
|---|---|
| `GET /api/uploads` | `uploads` (id, time, calls, outcome and total, or null while it is read), `cap` (the 20), `left_today`, `opens_at` (next UTC midnight). **Sets the cookie**, else two first taps would be two visitors and two payments. Saves nothing |
| `POST /api/uploads` | The file is the body, read piece by piece and stopped past 2 MB. 200 with the id; 202 while the same image is still read; 413, 415, 429, 503 |
| `GET /api/uploads/{id}` | The shape of a sample, without `mismatched_fields`: there is no label |
| `GET /api/uploads/{id}/image` | The JPEG |
| `GET /api/cleanup` | 204. Open to all, since it takes nothing and only does what is due. No secret to keep |

`/api/review`, `/{id}`, `/decision` and `/undo` look in the visitor's uploads too; their own stand on top of the queue. The POST is a plain `def`: when the visitor closes the page
the reading runs on, is saved, and is on their list when they come back.

**`vercel.json`:** `"crons": [{ "path": "/api/cleanup", "schedule": "0 20 * * *" }]`.

**The words** (one constant each; the page has the same for what it checks itself):

| When | Words |
|---|---|
| Over 2 MB, also after the browser made it smaller | "This file is over 2 MB. Crop the photo to the receipt, or save it smaller, and try again." |
| Not a photo | "Tally cannot read this file as a photo. Use a JPEG, PNG or WebP. An iPhone's HEIC photo has to be saved as JPEG first." |
| Too many pixels | "This photo is over 50 megapixels. Save it smaller and try again." |
| Cap | "All 20 uploads of today are used." The page adds "New ones open at {time}. The samples are always open." |
| Readers fail | "The AI readers did not answer. Tally kept nothing of your photo. Try again later, or open a sample receipt." The same for busy, no credit and timeout: which of them it was does not help a visitor. When the page only sees the reading disappear, it says "The AI readers did not finish. Try again later, or open a sample receipt.": a killed one keeps its photo until the night |

## Approach, part B: web

**Where:** a page of its own, `/upload`. **Found by:** "Upload" in the header from 768 px up ("Audit log" moves to 1024 px, its button on `/review` stays), and at every width
a pill "Upload your own receipt" under the sample row. A button, not a link in a sentence: that was missed in #8. The approved first screen does not change.

**Changed 24 Dec, his wish:** glowing waves (`waves.tsx`, `lib/waves.ts`) take the place of the dots, with the same moods. Read "dots" below as "waves".

**One light on the page:** the dots. The page frame is `ReviewPage`'s. The drop box is dark glass with a hairline rim, in both themes ref 3's panel in the site's own blues and lilacs.

| State | What is there |
|---|---|
| Idle | Title "Upload a receipt". The warning. The box: "Drop a receipt photo here", pill "Choose a photo", "JPEG, PNG or WebP. A photo over 2 MB is made smaller before it is sent." Dots low along the bottom edge. "{n} of 20 uploads left today" |
| Dragging | The dots rise to a hill under the pointer, as in ref 3; the rim lights. "Drop it" |
| Refused file | The words above in the box (`role="alert"`), the choose pill stays |
| Chosen | Ref 4: the photo stands in the box, "Read this receipt?", pills "Cancel" and "Read it". Nothing has been sent, so a wrong drop costs nothing |
| Reading | The photo stays. Once, thin light runs from it into the pill. The dots gather and sweep from side to side. The pill counts the calls that really started: "Sending", "Reader 1/2", "Reader 2/2", then only if there is one "The readers differ: a third model votes". Below: "Usually about 6 seconds. A vote makes it about 16, sometimes a minute." After 110 s without an answer the page stops waiting and offers "Try again" |
| Result | `/receipt/{id}`, the page the samples have: the outlines fill in to the photo, the printer prints, the orb gives the outcome, "Review this receipt" |
| Cap reached | Shown before a file is chosen: the words with the time, and "See the samples" as the main pill |
| Readers down | The words, "Try again" with the photo still there, "Choose another photo", "See the samples" |
| Page did not load | As everywhere: the notice with "Try again" |

Under the box "Your uploads", when there are any: id, outcome, total, time, each a link; one still being read says so and is asked for again each second. It is the only way back to
an auto-approved upload.

**The warning** (24 Dec: he wants the gateway's name off the page): "Your photo goes through an outside AI gateway to Google and Anthropic. The gateway says it normally keeps
what it is sent for 7 days; Google and Anthropic have their own rules. Tally keeps the photo and its reading in its database for 7 days, shows them only in this browser, and then deletes them in a nightly clean-up.
Do not upload anything private."

**Phone (360 px):** the same page in one column, the box full width, no word of dropping; the phone's own picker offers camera or photos. **Keyboard:** a real
`<input type="file">` behind the pill; after choosing, the focus is on "Read it"; Esc cancels; after a refusal it is back on the pill. **Screen reader:** the pill is
`role="status"` and speaks once per step; the dots are `aria-hidden`. **Reduced motion:** the dots stand still as a low hill, no light runs, the words still change.

**What the shared parts need:** `imageUrl` and the receipt address look at `up-` in `lib/api.ts`, the one place; `mismatched_fields` becomes optional, and without it `paper.tsx` leaves out the CORD line and says "Read
once, when you uploaded it."; the "no such receipt" words for an upload: "Uploads are kept for 7 days, and only the browser that sent one can open it."; from an upload the header's
way back is "Your uploads". No wave from `/upload`: it belongs to home and a receipt.

| File | Change |
|---|---|
| `src/tally/upload.py` (new), `llm.py`, `storage.py`, `api.py`, `vercel.json` | Part A |
| `tests/test_upload.py`, `tests/test_postgres.py` (new, with a job in `ci.yml`), `test_api.py`, `conftest.py` (a provider that can hold a call) | Checks |
| `web/app/upload/page.tsx`, `components/upload-view.tsx`, `components/dots.tsx`, `lib/dots.ts`, `lib/upload.ts` with its test (new) | The page. The dots are a 2D canvas built like `orb.tsx`, on `whileVisible`, `onTheme`, `prefersStill` |
| `web/lib/api.ts`, `reading.ts`, `components/paper.tsx`, `printer.tsx`, `receipt-view.tsx`, `site-header.tsx`, `app/page.tsx`, `globals.css` | The small changes above |
| `web/lib/blend.ts` (new), `stage.tsx`, `lib/orb.ts`, `app/layout.tsx` | One copy of the drawings' small sums; the footer credits only the sample photos to CORD |
| `web/next.config.ts` | `experimental.proxyTimeout: 120_000`: locally Next.js gives up on the API after 30 s, and a vote can take longer |

**Docs:** README, `SPEC.md` (the two tables, the clean-up), `ARCHITECTURE.md`, `GLOSSARY.md` (Upload, Daily cap), `DECISIONS.md` (T16: private rows apart from samples, what counts, the cron),
MODELS.md and NOTES (trial and live run), `.env.example` (that Vercel's `AICREDITS_API_KEY` is the live key).

## Build order (tests green and a commit after each)

**Part A:** 1. `llm.for_a_visitor`, `test_llm.py` untouched. 2. `as_photo`. 3. Tables, claim, cap. 4. Routes, sandbox, review. 5. Clean-up and cron. Then once on a throwaway Postgres: the
claim with 25 threads and the clean-up, since SQLite hides row locks (since the first review: `tests/test_postgres.py`, also in CI).
**Part B:** 6. Words, address, receipt page for an upload. 7. The page with all states, against a faked provider. 8. Dots and light, next to the ref 3 and ref 4 sheets. 9. Entry points,
keyboard, 360 px, reduced motion, docs. Then he sees it.

## Going live

1. His ok on the look. Merge waits for it.
2. In Vercel, Production only, as a Secret: `AICREDITS_API_KEY` = the value of `AICREDITS_LIVE_API_KEY`, without quote marks. He allowed the copy (22 Dec); there is no Vercel CLI on the
   laptop, so by the dashboard. **No** `LANGFUSE_` keys there. `DATABASE_URL` is there already.
3. From the laptop, one read through `storage` with Neon's address, so the two tables exist before two cold functions race to create them.
4. Merge. In Vercel's dashboard the cron job is listed.
5. Live check, about Rs 2 (three readings, at most the trial's Rs 0.68 each): one new photo of a dev receipt whose readers differ; read the fields against the photo, the seconds, the Rs from the log line (Hobby logs are short-lived:
   read them at once); send it again (nothing spent); approve and undo it; a second browser profile gets a 404; `X-Vercel-Cache` never HIT; a 3 MB and a 6 MB photo are made smaller and read.
6. The next day: the cron ran. Its first real work is on 31 Dec, on the test visitors' rows from the live checks of #7 and #8.
7. Wrong: Vercel's instant rollback. The new tables harm nothing.

## Choices

| Question | Chosen | Instead of, because |
|---|---|---|
| Real progress | The page asks its list each second | Streaming the answer: closing the page could then lose a paid reading |
| What the pill counts | Model calls started | A percentage or a timer that means nothing |
| Ask before reading | One more press | Sending on drop: a wrong file would be with three companies and cost one of 20 |
| Boxes for an upload | **No, not in #9** | One more Flash-Lite call (about Rs 0.09, 2 s) for each queue receipt, a second thing that can fail, and private rows in `boxes`, which the clean-up must never touch. The review screen works without. Later: `find_boxes` fits as it is |
| Same photo from two visitors | Read and paid twice | Sharing the reading would be cheaper, but the quick answer would tell that somebody else sent it |
| Clean-up | Cron, and expired rows are never read | On each upload only: nothing would be deleted in a quiet week |
| `crons`, not `schedules` | It is not in Beta | Vercel calls `crons` legacy and will move it itself |

**Assumptions (K1):** 1. 2 MB is 2 x 1024 x 1024 bytes. 2. A deleted upload takes its audit events along, also those younger than 7 days: they hold its amounts.
3. A photo that is no receipt is read like any other and lands in the queue with no total.

**Stays out:** near-duplicates (#10), a cap per visitor, deleting an upload by hand, HEIC and PDF, several files at once, accounts.

**Risks:** 1. One visitor can use all 20 of a day; the spec has no cap per visitor. 2. Not known: which status aicredits sends when a key's own budget is empty. Every one ends in the
same words, but 429 is tried twice. 3. Not known until live: whether Vercel lets a function finish after the visitor left (its schema says cancelling is off by default), and whether the cron reaches a
service through the rewrite. 4. A reading of over 100 items can be rejected but not approved: the review's own limit.
