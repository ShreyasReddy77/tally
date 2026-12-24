# Slice 06 - Review screen (#7)

**What:** a visitor works the review queue: opens a receipt, sees the doubtful fields lit with their reason and their place on the photo, corrects
fields and items while the sums are checked again, then approves or rejects. **Why:** it is the human half of the system. The budget is Rs 15; the
trial used Rs 3.64 and the build needs about Rs 0.4.

```mermaid
flowchart LR
    SEED["tally.seed<br/>8 samples"] --> DB[("storage.py<br/>new: boxes, reviews, audit_events")]
    DB -->|"photo, verdict"| BOX["python -m tally.boxes<br/>(by hand, Flash-Lite)"]
    BOX -->|"place of each doubtful field"| DB
    DB --> API["api.py: /api/review..."]
    RULES["rules.broken_rules (frozen)"] --> API
    API <-->|"cookie tally_visitor"| WEB["/review, /review/{id}"]
```

## For him to decide

Answered 23 Dec 2026: "yes for all", so every recommendation below is decided. For 5 he still has to see the pages before they go live.

1. **May a receipt be approved while its sums fail?** Recommended: yes, with a plain line beside the button ("The sums still do not add up"). Sample
   dev-095 needs it: the shop printed 27,272 + 2,700 = 30,000, so the correct reading never adds up. Not without a total above 0: that is no claim.
2. **Writing to the live database** (as he allowed for #6): three new empty tables and one `boxes` row for each of the 4 queue samples. Nothing that is
   there changes. `boxes` is also a table the SPEC does not list. Recommended: yes to both.
3. **Undo.** Reject gets ref 5's hold and an undo. Recommended: the same Undo after approve. Undo puts the receipt back in the visitor's queue with the
   edits kept, and is an audit event itself.
4. **How long a visitor's edits stay.** Recommended: 7 days, the same as uploads. The cookie ends after 7 days now; deleting the rows comes with #9's
   deletion of uploads. Until then nothing is deleted.
5. **The look** of the two pages: he sees them (desktop, phone, light, dark) before they go live.

## Checks first (K2)

Python tests go through `TestClient` with SQLite in `tmp_path`; the provider is faked at the HTTP edge. `tests/test_review.py`, `tests/test_boxes.py`.

| Acceptance criterion | Check | Expected |
|---|---|---|
| 1. Private copy, two visitors | `test_one_visitors_review_never_shows_for_another`: A edits and approves dev-001; B's queue and B's dev-001 are as seeded, and B can still reject it | Pass |
| 2. Queue lists receipts not auto-approved | `test_review_queue_lists_only_receipts_not_auto_approved` (dev-000 is not in it, `/api/review/dev-000` is a 404) | Pass |
| 3. Lit with reason | `test_review_receipt_gives_reasons_and_the_items_the_readers_differ_on`; `web/lib/review.test.ts` on the 4 real samples | dev-008: items 2 and 3 lit, item 1 not |
| 3. Boxes | `test_boxes_are_fractions_of_the_photo` (a non-square photo, so the square canvas is undone), `test_only_doubtful_fields_with_a_value_are_asked_for`, `test_saved_boxes_reach_the_review_receipt`; by eye on the 4 photos | Each box on its printed line |
| 4. Edits re-run the rules | `test_edited_fields_are_checked_by_the_validation_rules`: total corrected, item added, item removed. By eye: clear dev-021's discount | dev-021: all 5 sum doubts go out |
| 5. Approve and reject save and write an audit event | `test_approve_saves_the_edits_and_writes_an_audit_event`, `test_reject_saves_the_edits_and_writes_an_audit_event`: read back through the API and `storage.list_audit_events` | One event: receipt, decision, old and new values, time |
| 6. Keyboard, 360 px, F5 | `agent-browser`: open dev-021 from `/review`, correct it, add and remove an item, approve, reject dev-008, undo: no mouse. 1280 and 360 px, light, dark, reduced motion | No sideways scroll, focus always visible and never lost |

Edge cases:

| Case | Check |
|---|---|
| Vercel's edge must never keep one visitor's copy | `test_review_answers_are_never_cached`: `private, no-store` on every `/api/review` answer, the 404s too |
| Double click, two tabs | `test_a_decided_receipt_is_not_decided_again`: 409, still one event |
| Undo | `test_undo_puts_the_receipt_back_with_its_edits`; a second undo is a 409 |
| No valid total | `test_approve_needs_a_total`: 422, nothing saved; reject still works |
| Sums fail, approve anyway | `test_approve_is_allowed_while_the_sums_fail` |
| Rubbish or huge input | `test_oversized_edits_are_refused`: 422 |
| A made-up cookie | `test_a_malformed_visitor_cookie_gets_a_new_sandbox` |
| Only looking | `test_opening_the_queue_sets_no_cookie`: the first save makes the visitor |
| No boxes saved, or the model finds none, answers off-shape, or gives a box outside the photo | `test_a_box_that_makes_no_sense_is_dropped`, `test_an_off_shape_answer_saves_no_boxes`; the screen works without boxes |
| Seeding again | `test_seeding_again_drops_the_old_boxes_and_keeps_reviews`: boxes point at the items of the old verdict |
| A sample costs nothing | `/api/review` paths join `test_samples_are_served_with_no_model_call`; `test_api_starts_without_the_model_gateway_or_pyarrow` stays as it is |
| A late answer of the check | By eye with a slow API: the last edit wins, an older answer never overwrites it |
| Typed amounts | `review.test.ts`: "194,726", "194.726", "Rp 194726", "-7,800" and blank are read; "12.5" and "abc" are refused |
| Four states (F6) | By eye on both pages: loading, empty (all checked), error with "Try again", success. A failed save keeps every edit on screen |
| Nothing frozen moved | `test_setup_is_still_the_frozen_one`: 570a4017...5efb96c |

Commands: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src tests`, `uv run pytest -q`; in `web/`: `npx biome ci`, `npm test`,
`npm run build`. All pass (88 Python tests pass today). For each new test, break the line it guards once and see it fail.

## Trial results (23 Dec 2026, 38 calls, Rs 3.64, all Gemini 3.5 Flash-Lite)

Scripts and pictures: scratchpad `ticket-7/` (`trial.py`, `endtoend.py`), not in the repo. Command for each round, from the project folder:
`uv run --env-file .env python <scratchpad>/ticket-7/trial.py google/gemini-3.5-flash-lite <A|B|S> dev-008 dev-021 ...`. Cost: the sum of `cost` in the
trial's own `calls.jsonl`, Rs 0.096 a call; median 1.8 s, slowest 3.6 s.

1. **Of the 8 samples, 4 are in the review queue:** dev-008, 021, 028, 095.
2. **How it is asked decides whether it works.** Same 4 receipts, same model, judged against the word positions CORD's own labels hold ("right": the box
   is within half a line of the printed line):

   | Way of asking | Right | Wrong | None |
   |---|---|---|---|
   | A. The box alone | 8 | 4 | 0 |
   | B. The printed line's text first, then its box | 8 | 3 | 1 |
   | **S. As B, with the photo on a square canvas** | **11** | **0** | **1** |

   The wrong ones all sat about one line off. On a tall photo the model's up-and-down scale drifts; a square canvas (black added right or below) stops it.
3. **On 11 other queue receipts that S was not picked on:** 32 fields asked, by eye 29 right, 3 wrong, 0 none. By the half-line rule S got 1 wrong and B 4
   (three more "wrong" in both are the scorer's: items with no price, boxed correctly). The wrong ones: dev-002, a tilted receipt, where the box starts on the
   right line and ends on the next (2), and dev-004, where the same amount is printed on two lines (1). A 12th, dev-022, had nothing to ask for.
4. **The planned path end to end** (stored JPEG, square canvas, only fields with a value): 11 asked on the 4 samples, 11 right, seen on the photos
   (`e2e-sheet.png`). Two doubtful blanks on dev-095 and the blank discount on dev-008 get no box: nothing is printed for them.
5. **A doubtful line item can be pointed at without a model.** The verdict keeps every model's reading. An item that is missing from one of them, by the
   frozen comparison, is the doubtful one: "AMOUNT" and "MIKA KECIL" on dev-008, "chapsal twister donnut" on dev-028. Line items are doubtful
   on 32 of the 37 queue receipts, so this matters. The box call takes the item's name and price and finds its line.
6. **What a reviewer meets:** dev-021's sums fail because one discount was read twice, as an item and as the discount; clearing the discount makes
   every rule pass. dev-095 can never pass (question 1). dev-008 and dev-028 already add up; only the readers differ.
7. The cookie came through Next.js's `/api` rewrite and back; `Secure` works on localhost in curl. `TestClient` sends a `Secure` cookie back only with
   `base_url="https://testserver"`. Eight decisions at the same moment on SQLite: one saved, seven refused.
8. An unknown `/api` address on the live site, so the function without its database, answers from the laptop in 0.23 to 0.78 s. Fast enough for a check after a pause in typing.

**Limits:** 15 receipts, dev only, each asked once or twice, "right" by eye is one person's look. No costlier model was tried, since Flash-Lite was good enough.
The numbers are the reason for a choice, not for the README or the site: the trial's answers are not in the repo.

## Approach

**Tables** (all new; `create_all` adds them, the old ones do not change, so no migration)

| Table | Columns | Why |
|---|---|---|
| `boxes` | `receipt_id` (key), `boxes` JSON | One row per receipt; an empty list means asked, none found |
| `reviews` | `visitor` + `receipt_id` (key), `fields` JSON, `decision` (approve, reject or null) | The visitor's own copy, written on the first save. Null after an undo |
| `audit_events` | `id` (counts up), `visitor`, `receipt_id`, `action` (approve, reject, undo), `changes` JSON, `at` | Only ever added to. #8 reads it, newest first by `id` |

No foreign key to `receipts`: `tally.seed` deletes and writes its rows again, and Neon would refuse that once a review points at one. `at` is UTC as ISO text,
because SQLite forgets a time zone and Postgres does not.

**The private copy is made on the first save, not on the first look.** The queue is the shared samples with this visitor's `reviews` laid over them. A visitor
sees the same as with four copied rows, but looking writes nothing.

**The cookie:** `tally_visitor`, 32 random hex characters (`secrets.token_hex(16)`), `HttpOnly`, `Secure`, `SameSite=Lax`, `Path=/api`, 7 days, set again on every save. A value
that is not 32 hex characters counts as no cookie. #9 uses the same one for uploads.

**Python**

- `receipt.py`: `Decision`, `AuditAction` (`Literal`s), `FieldBox` (field, item index or null, left, top, width, height as shares of the photo), `Change` (field, old, new),
  `AuditEvent`. The old `shortcut:` comment above `FIELD_NAMES` goes; the tuple stays as it is.
- `review.py` (new, pure, no gateway): `doubtful_items(verdict)`: the items missing from a reading or without a price; if none stands out, all of them.
  `changes(old, new)`: amounts one by one; items by what is gone and what is new, paired by name, then by quantity and price, then in order, so an edited item reads as old to new.
- `boxes.py` (new): `find_boxes(photo, verdict) -> list[FieldBox]` hides the square canvas, the prompt and the answer's shape, and goes through `llm.ask`.
  It drops a box that is empty or outside the photo. `python -m tally.boxes` runs it for every sample in the review queue and saves the rows. A second run
  comes from the cache.
- `storage.py`: `save_boxes`, `load_boxes`, `load_reviews(visitor)`, `decide(...)`, `undo(...)`, `list_audit_events(visitor)`. `decide` and `undo` write the review and
  its event in one transaction: update where nothing is decided, else insert; a clash on the key means decided already. `save_sample` also deletes that receipt's boxes.
- `api.py`: the routes below, all `private, no-store`.

| Route | Gives |
|---|---|
| `GET /api/review` | Each queue sample: id, total, count of doubtful fields, this visitor's decision or null |
| `GET /api/review/{id}` | `read` (Tally's fields), `fields` (the visitor's, else the same), `doubtful`, `doubtful_items`, `boxes`, `decision` |
| `POST /api/review/check` | Fields in, `broken_rules(fields)` out. No database, no cookie |
| `POST /api/review/{id}/decision` | `{"decision": "approve", "fields": {...}}`; 409 when decided, 422 without a total |
| `POST /api/review/{id}/undo` | Back in the queue; 409 when there is nothing to undo |

Edits are limited at the API: 100 items, names of 200 characters, amounts up to 12 digits (dev's largest receipt is far below). The limits sit in a subclass in
`api.py`: `ReceiptFields` itself is in the setup hash.

**The rules while editing:** the screen sends the draft to `/api/review/check` 250 ms after the last key and drops an answer to an older draft. The rules stay in
one place, the frozen `rules.py`. While waiting, the last answer stays and the status says "Checking the sums"; if it fails: "The sums were not checked" with
"Try again". The server runs them once more on a decision.

**What is lit** (`web/lib/review.ts`, pure, tested): "readers differ" stays on a field or item until it is changed; "sum fails" and "not a valid amount" always come from the
last check. The words are those of `reading.ts`.

**Web** (no new dependency, existing tokens only)

- `/review`: "Waiting" and "Checked by you", each a plain list of rows: receipt, total, doubtful fields or decision. A checked one has Undo, so
  an empty queue is no dead end. Loading keeps the height of 4 rows.
- `/review/{id}`: photo left and standing still, form right; at 360 px the photo stays on top (about a quarter of the screen) and the form scrolls under it.
- **The photo:** each box is a thin outline with a little air around it (the model cuts the letters close). When a field with a box has the focus, the photo zooms to that
  box: a transform worked out from the shares (`zoomOn`, tested), no transition with reduced motion. That is what makes 360 px usable. A field without a box
  shows the whole photo. "Open photo" is a plain link to the image.
- **The form:** real `<label>`, `<input>` and `<fieldset>`. A lit field carries its reason as text, tied with `aria-describedby`, so never by colour alone. Amounts show as
  "194,726" and "Rp" stands beside them. An item's price has the full phone keyboard, because the number pads have no minus.
- **Status line** (`role="status"`): "Everything adds up" or "The sums still do not add up".
- **Reject:** press and hold for 1.2 s fills the pill left to right in the blue-lilac of the site, no fire. Let go early, or press it by keyboard: a question opens in place,
  "Reject this receipt? It leaves your queue.", with Reject and Cancel; Esc cancels.
- **After a decision** the form gives way to "Approved" or "Rejected", with Undo and "Next receipt" (or "Back to the queue").
- The header gets "Review" beside "Method"; the outcome of a queue sample on `/receipt/{id}` gets "Review this receipt".

**By keyboard:** Tab goes through everything in reading order. Enter in a field goes to the next lit one, and after the last to Approve, so it never approves by accident.
After adding an item the focus is in its name, after removing one on the next item, after a decision on "Next receipt".

**Docs:** README (`tally.boxes` in the run steps, the review pages), MODELS.md (the box call's cost), NOTES, `ARCHITECTURE.md`, `SPEC.md` (the `boxes` table, after his
answer), `DECISIONS.md` T15, `GLOSSARY.md`: Image box, Sandbox, Review, Audit event.

## Build order (each step ends with tests green and a commit)

1. Shapes, `review.py`, tables and storage, with the seed-again test. Setup hash checked.
2. The five routes and the cookie, criteria 1, 2, 4 and 5.
3. `boxes.py`; then the real run on a scratch SQLite file: seed, `tally.boxes` (about Rs 0.4), boxes looked at on the photos (V6).
4. `lib/review.ts` with its tests, then `/review` and the form without a photo zoom.
5. Photo with boxes and zoom, 360 px, hold-to-reject, undo, links from the header and the receipt page.
6. The keyboard walk, four states, light, dark, reduced motion. Docs. Then he sees the screens.

## Going live, never broken

Old code ignores the new tables, and new code works with no boxes, so there is no gap:

1. Review done, tests green, his ok on questions 2 and 5. From that commit, on the laptop: `uv run --env-file .env python -m tally.boxes` (with `PGHOSTADDR`, PROGRESS.md
   "Next step" 4). It creates the three tables **before** the new API runs, so two cold functions never race to create them, and saves 4 rows from the cache.
   The samples are not seeded again.
2. Merge to `main`; Vercel swaps API and pages together.
3. Check live: two browser profiles as two visitors, one approve, one reject with undo, `X-Vercel-Cache` never HIT on `/api/review`, 1280 and 360 px.
4. If it is wrong: Vercel's instant rollback. The extra tables harm nothing.

## Choices

| Question | Chosen | Instead of, because |
|---|---|---|
| Rules while editing | The API runs `rules.py` | A TypeScript copy is faster, but it is a second set of rules that can drift from the frozen one |
| Private copy | Written on the first save | Copying 4 rows for every visitor and bot that only looks |
| Boxes of a sample | Made by hand once, saved | A call when a visitor opens it: spends credit on a public page |
| Which items are doubtful | From the saved readings | Asking a model, or changing the frozen field list |
| What an edit was | One event per decision with all its changes | One event per key press: a log nobody can read |
| Photo component | A new plain one | `photo.tsx` belongs to the wave and the outline effect, which the review screen leaves out |

**Assumptions (K1):** 1. Hold-to-reject belongs here, not to #8: this ticket has the reject button, #8 only shows events. 2. "Saves the edits" means on approve or reject
(story 19); a draft is not kept over a reload. 3. An approved receipt is not compared with CORD's label here: a real desk has none.

**Stays out:** the audit log page and its route (#8; `storage.list_audit_events` is there for it), uploads and deleting old rows (#9), what each reader read shown next to a
field, dragging or correcting a box, reordering items, single-letter shortcuts, comments, a claim of accuracy for the boxes on the site.

**Risks:** 1. A box can be one line off on a tilted photo; it is a hint, and the four samples are checked by eye. 2. Someone could fill the database by saving without a
cookie: the size limits slow that down, nothing stops it until #9 deletes old rows. 3. SQLite tests can miss a Postgres-only bug: run steps 1 and 2 once on a throwaway
Postgres, as in #6. 4. At 360 px the phone's own keyboard covers part of the form; that needs a real phone to be sure.
