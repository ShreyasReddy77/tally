# Slice 09 - Near-duplicates (#10)

**What:** an upload with the same total, the same items and a very similar photo as one the visitor sent before is flagged, with a link to the earlier one. **Why:** the exact
same file is answered since #9, but a cropped or re-saved copy still makes a second claim. Budget Rs 30: the trial used Rs 4.61, the measurement needs about Rs 20.

```mermaid
flowchart LR
    UP["upload.read_upload<br/>the reading is there"] --> D["duplicates.py<br/>total, then items, then photo"]
    DB[("storage.py<br/>new: near_duplicates, duplicate_reports")] -->|"this visitor's own uploads"| D
    D -->|"verdict and flag, one transaction"| DB
    M["uv run python -m tally.measure_duplicates<br/>48 altered copies, 51 same-total pairs"] --> D
    M -->|"--save: the counts"| DB
    DB --> WEB["/receipt, /upload, /review, /method"]
```

## Questions for him

1. **May a flagged near-duplicate still be auto-approved?** **No, it goes to the review queue (his answer, 25 Dec).** `SPEC.md` (story 25) says only "flagged, so that the same receipt is not claimed twice". It goes there
   whatever its confidence. An approval with a flag on it still pays the claim twice. A person can approve it with one press. The published straight-through rate does not
   change: it comes from CORD receipts, not uploads.
2. **May this ticket go up to Rs 40 instead of 30, if needed?** **Yes (his answer, 25 Dec).** The measurement is about Rs 20, but one vote can cost Rs 3, and one time in four it passes the Rs 23 where the run has to stop. So it
   stops at Rs 33 instead, and what was read is not paid again.
3. **The look** of the flag and of the new part of `/method`: he sees both (desktop, phone, light, dark) before they go live, as always.

Good to know, nothing to decide: a second photo taken anew of the same paper is **not** measured. CORD has no such pair, and `/method` says so.

## Trial results (25 Dec 2026, Rs 4.61, 40 calls)

Scratch scripts, not in the repo: reasons for the choices, never numbers for the site. Every photo went through `upload.as_photo` first, as an upload does. The altered copies had
all changes at once: turned up to 3 degrees, up to 5% cut off each side, up to 4% perspective, brightness and contrast up to 25% and 20%, down to half size, blur, JPEG 40 to 85.

**1. The photo.** Points that differ between an altered copy and its original, and between two different receipts:

| Hash (4 copies of 50 photos, at 800 px, with noise) | Copies: median, 95%, most | Closest different receipts (1,225 pairs) |
|---|---|---|
| dHash, 64 points | 7, 13, 17 | 7, 11, 11 |
| **dHash, 256 points** | **46, 73, 86** | **59, 86, 86** |
| pHash, 64 points | 10, 18, 28 | 12, 14, 14 |
| pHash, 256 points | 64, 96, 138 | 82, 90, 90 |

- **Chosen: dHash with 256 points, similar at 76 or less.** Again at full upload size and without noise: 148 of 150 copies pass, 1 of 1,225 different pairs does. From 60 to 85 no other pair comes in.
- One change at a time (all 100 photos): saving again, resizing, light, grey, blur and noise move at most 41 points. Turned by 5 degrees (median 91) or 8% cut off (median 85) is mostly missed.
- Same shop, same layout (87 pairs, picked by eye): 3 pass, dev-000/019 (67), dev-051/071 (59), dev-054/089 (71). So the photo alone is not enough.
- 15 ms for each photo.

**2. Same total.** 62 pairs of different dev receipts have the same label total, so **nothing has to be made up**. 45 of the 62 are ten receipts of Rp 20,000.

| Alone, it would flag | 51 same-total pairs | 87 same-shop pairs | all 4,753 pairs of different receipts |
|---|---|---|---|
| Total | 51 | 2 | 63 |
| Items (rule below) | 1 (dev-056/074: "Thai Iced T." and "THAI ICED TEA") | 1 | 1 |
| Photo | 0 (nearest: 88) | 3 | 5 |
| **All three** | **0** | **0** | **0** |

These pairs are easy: the items alone get 50 of 51 right. They cannot show what the photo adds. That would take the same order at the same shop on two days, and dev has none. The page says so.

**3. Two readings of one receipt.** The total was the same every time.

| Items agree | Whole check, original and copy (8) | Haiku alone, original and copy (20 that could be compared) | Reader 1 and reader 2, same photo (100, free) |
|---|---|---|---|
| Strict (`matching.mismatches`) | 7 | 14 | 71 |
| One letter off (T12) | 7 | 15 | 78 |
| **Same prices, names 60% alike** | **7** | **19** | **88** |

- The strict rule loses copies over "1 MINERAL 600 ML" and "MINERAL 600 ML". The one miss of the whole check is dev-055, a price read as 60,000 and as -60,000.
- **The real repeats:** dev-027/044 is flagged. dev-016/038 is **not**, though the photos are 0 points apart: the item's name was read as nothing and as "3". Reported, not tuned away.

**4. Cost.** The 8 whole checks cost Rs 0.10 to 2.03 each. For 48: about Rs 20 (dev run: Rs 42.26 per 100), but votes vary: drawing 48 receipts 20,000 times from the saved
costs (a vote on a third of them) passes Rs 23 one time in four, Rs 28 one time in twenty. Rs 25.39 of the 30 is left, and the live check needs about 2 of it. About 3 minutes on the laptop at 4 receipts at once, so no Actions run.

## The rule (fixed now, before the measurement)

1. **Total:** both have one and they are equal.
2. **Items:** the same prices, order ignored, blanks and zeros left out; and the names, normalised, sorted and joined, are at least 60% alike (`difflib`, standard library).
3. **Photo:** at most 76 of 256 dHash points differ.

**Tuned on the odd-numbered dev receipts, measured on the even ones.** The 48 copies are of the even receipts without dev-038 and dev-044, the second photos of the two real repeats. The 51 pairs
are the same-total pairs that are not both odd. To be honest about it: the trial looked at the readings and photos of all 100 once, and the 51 pairs are free, so their result is known already (0 flagged).
**What is new in the measurement is the 48 copies, none of which was read before.** Whatever comes out is published. No change to the rule after it without saying so on the page.

## Checks first (K2)

`tests/test_duplicates.py`: `TestClient`, SQLite in `tmp_path`, the provider faked at the HTTP edge. The test photos are drawn patterns: blank ones are all alike.

| Acceptance criterion | Check | Expected |
|---|---|---|
| 1. Flagged and shown | `test_an_altered_copy_of_an_earlier_upload_is_flagged`: a photo, then the same one smaller and re-saved | The second names the first in `near_duplicate_of`: on its page, in the list and in the queue; the first has none |
| 1. To a person (question 1) | `test_a_near_duplicate_is_never_auto_approved`: the readers agree and the sums pass | `review queue` everywhere; it opens on the review screen, can be approved, rejected and undone |
| 1. Shown | `agent-browser` at 1280 and 360 px, light and dark | The words and the link stand on the receipt page, the list, the queue and the review screen |
| 2. Different items | `test_a_receipt_with_the_same_total_and_other_items_is_not_flagged`: the altered copy itself, same price, other name, so only the items can tell | Not flagged, auto-approved |
| 3. Measured and saved | `test_the_measurement_is_saved_and_run_again_for_nothing`: a small CORD file, faked readers; run twice | Records saved, the same counts twice, no call the second time. A finished file is never overwritten |
| 3. The real run | `uv run --env-file .env python -m tally.measure_duplicates` | Counts, precision, recall and its own command printed; copied into NOTES |
| 4. Method page | `agent-browser`: `/method` with the counts in the database, and with none | The numbers of the command, "synthetic", the command itself |

| Edge case | Check |
|---|---|
| Each condition is needed | `test_all_three_have_to_match`: other total; no total on both; same total and items with another photo: none flagged |
| Readings that differ a little | `test_small_reading_differences_are_the_same_items`: "1 MINERAL 600 ML" and "MINERAL 600 ML", a blank quantity |
| Privacy (T16) | `test_another_visitors_receipt_is_never_named`: B sends A's altered photo: not flagged, no trace of A in the answer |
| Third copy | `test_a_third_copy_names_the_first` |
| Earlier one gone | `test_an_expired_upload_is_no_earlier_receipt`; and a flagged one stays flagged after the earlier one is deleted |
| Uploads from before this ticket | `test_an_upload_from_before_the_flag_opens_and_is_compared`: drop the new tables, open the database again: the old upload opens, and a copy of it is flagged |
| Clean-up | `test_the_clean_up_deletes_the_flag_with_its_upload`; `duplicate_reports` joins `test_the_clean_up_never_touches_samples_reports_or_boxes` |
| Deleted meanwhile | `test_a_reading_that_ends_after_its_upload_is_gone_saves_no_flag` |
| Who is measured | `test_only_even_receipts_are_measured_and_no_repeat` |
| Nothing frozen moved | `test_setup_is_still_the_frozen_one` passes untouched |

Commands: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src tests`, `uv run pytest -q`; in `web/`: `npx biome ci`, `npm test`, `npm run build`. For each new test, break the line
it guards once and see it fail. Existing upload tests send blank photos with equal fields: where one visitor sends two, the second is now flagged. Change such a test only if it asserts the old outcome.

## Approach: Python

**Compared with the visitor's own uploads only.** Another visitor's would tell that somebody else sent it (T16). The samples are shown to everybody and are nobody's claim: "you sent this before"
would be untrue.

**No image hash is stored.** Total and items are compared first, from the saved verdicts. Only a match loads the earlier photo, which is in the database already, and works out both hashes. So **no old table
changes, nothing is migrated, and uploads already on Neon are compared like new ones.**

| New table (`create_all` makes it) | Columns |
|---|---|
| `near_duplicates` | `receipt_id` (key), `earlier_id`. No row: not flagged, which is every upload of today |
| `duplicate_reports` | `command` (key), `report` JSON. One row, replaced by each `--save`. Not in `reports`: the live API reads every row there as a split's report |

**`duplicates.py`** (new). Hides how two receipts are found to be the same claim: `same_total`, `same_items` (two `ReceiptFields`), `similar_photos` (the points two photos differ by, from `points_apart`), the three limits as named constants.
Each is its own function, because the measurement counts each one alone. `normalise_text` comes from `matching.py`, unchanged.

**`upload.py`:** after `check_receipt`, `_earlier_receipt(visitor, photo, fields)` goes through `list_uploads` from the oldest on, skips those still being read, and gives the first match's id or none.
It compares what Tally read, not what the visitor corrected. `shortcut:` two copies read at the same moment in two tabs do not see each other, a lock per visitor if that is seen.

**`storage.py`:** `finish_upload(receipt_id, verdict, near_duplicate_of)` writes both in one transaction, the flag only if the upload is still there. `Upload` gets `near_duplicate_of`, by an outer join in
`_load_uploads`. `_delete_uploads` deletes the flags of its uploads too. `save_duplicate_report`, `load_duplicate_report`.

**`api.py`:**
- `near_duplicate_of: str | None` on the upload's receipt page, `UploadSummary`, `ReviewSummary` and `ReviewReceipt`. A sample's page does not get it.
- `_outcome(verdict, near_duplicate_of)`: "review queue" when flagged, else the verdict's. The **one** place, used by the receipt page, the list, the queue and `_load_queued`. The saved verdict and `check.py` stay as they are.
- `GET /api/duplicates`: the saved counts, cached like `/api/reports`; 404 and not cached before the first save.

**`measure_duplicates.py`** (new, T14's way: one command prints and publishes). Needs the CORD loader, so the API never imports it.
- `altered(photo, seed)`: the trial's changes, seeded with the receipt's id. **No noise:** Pillow's cannot be seeded, so a second run would send other bytes and pay again.
- Without a saved file it makes the 48 copies, reads each with `check_receipt` (cache on, `RECEIPTS_AT_ONCE`), and saves `runs/duplicates-48.jsonl`: an eval record with the points the photos differ by.
  With one it only counts. A stopped run goes on from the cache. The originals' readings are those of `runs/dev-100.jsonl`
  (read at full size; an upload is at most 2,000 px, which makes 15 of the 100 smaller).
- Prints for the copies, the 51 pairs and the 2 real repeats: pairs, flagged by total, by items, by photo, by all three. Then precision, recall, every miss with its reason (M4), its own command.
- `--save` puts the counts in the database. Precision and recall are worked out when shown, as in the report.

**`scoring.py`:** only the `shortcut:` comment that waits for #10. Equal labels are exactly the two known repeats in dev, so nothing is built; it now says "compare the photos (`duplicates.py`) when #11's test run has equal labels".

## Approach: web

**Changed 25 Dec, his wish** ("too boxy or table format and too plain"); the table, the counts as sentences and "no new component" below are the first version. Now: both lists are paper slips with their
photos behind them (`slip.tsx`), a near-duplicate is a pair of photos joined by a line, the earlier one being the link (`near-duplicate.tsx`), and `/method` draws the counts as tally marks. Words and API are the same but for
"as the one you sent before": the id stands on the photo. Approved by him the same day.

| Where | What the visitor sees |
|---|---|
| Receipt page, first under "Why a person checks it" | **near-duplicate** - "Same total, same items and a very similar photo as {up-...}, which you sent before." The id is the link |
| "Your uploads" on `/upload` | "Review queue, near-duplicate" |
| Review queue row | "Near-duplicate" in place of "0 doubtful fields"; beside the count when there are doubtful fields too |
| Review screen, above the form | The same sentence with the link. Approve and Reject as always |

After 7 days the earlier one is gone and the link opens the page that says so already ("Uploads are kept for 7 days..."). No new colour, no new component: the styles of the doubt list and rows.

**`/method`**, a chapter "Near-duplicates" after "Two baselines", from `GET /api/duplicates` (loading, error with retry; no saved counts: the words without numbers). Braces are counts from the API:

> **An upload is flagged when it has the same total, the same items and a very similar photo as one you sent before.**
> Of {48} altered copies of dev receipts, {n} were flagged (recall {x}). Of {51} pairs of different receipts with the same total, {n} were flagged. So {n} of {n} flags were right (precision {x}).
> This test is synthetic. Tally made the copies itself: turned, cropped, lighter or darker, smaller and saved again. The pairs are real receipts that Tally put together.
> The pairs are easy: their items alone would have flagged {1}, their photos alone {0}. The same order at the same shop on another day is not among them, and neither is a second photo taken anew of the same paper.
> Two receipts really are in the dev split twice: {1} of the 2 was flagged. The limits were picked on the other half of the dev receipts.
> *The command*

| File | Change |
|---|---|
| `src/tally/duplicates.py`, `measure_duplicates.py` (new), `upload.py`, `storage.py`, `api.py`, `scoring.py` (comment), `runs/duplicates-48.jsonl` | Above |
| `tests/test_duplicates.py` (new), `test_upload.py` | Checks |
| `web/lib/api.ts`, `components/receipt-view.tsx`, `upload-view.tsx`, `review-queue.tsx`, `review-view.tsx`, `method-view.tsx` | Above |

**Docs:** `GLOSSARY.md` (Near-duplicate, Altered copy), `DECISIONS.md` T17 (own uploads only, no stored hash, the rule, to a person), `SPEC.md` (the two tables, "same items" as defined here, the answer to question 1),
`ARCHITECTURE.md`, README (the command), MODELS.md (cost), NOTES.

## Build order (tests green and a commit after each)

1. `duplicates.py`. 2. Flag in storage, upload, clean-up. 3. API and outcome. 4. The command with its tests, faked. 5. **The paid run**, after its code is committed. 6. Web, then he sees it. 7. Docs.

**The paid run:** `env -u AICREDITS_API_KEY uv run --env-file .env python -m tally.measure_duplicates` in Git Bash. Watch the summed `cost` in `data/cache/calls.jsonl`. **At Rs 33 stop
with Ctrl+C and ask him**; what was read is not paid again. Never publish a part of the 48: leaving out the late ones would be choosing.

## Going live

1. His ok on the look.
2. From the laptop, `--save` with Neon's address (the way is in `PROGRESS.md`). This makes both tables before two cold functions race to, and publishes the counts. The live API does not know the tables and is not touched.
3. Merge. Old uploads open as before.
4. Live check, about Rs 1 to 2: one dev receipt, then an altered copy of it: flagged, in the queue, the link opens the first. The copy from a second browser session: not flagged. `/method` shows the command's numbers.
5. Wrong: Vercel's instant rollback. The new tables harm nothing; flags left by the old clean-up hold two ids and no receipt data.

## Choices

| Question | Chosen | Instead of, because |
|---|---|---|
| Photo hash | dHash, a few lines on Pillow | pHash: misses more copies at the same number of wrong ones. A package: not needed |
| When to compare | Once, as the reading is saved | At each look: the list is asked for every second |
| Non-duplicates | Real same-total pairs | Edited photos or swapped totals: less honest, and not needed |
| Copies | One strong mix each | One change each: re-saving alone always passes and would flatter the recall |

**Assumptions (K1):** 1. "Earlier" is any upload of the last 7 days, also a rejected one: the person sees it and decides. 2. "About 50" is 48 and 51.

**Stays out:** samples as earlier receipts, a photo turned by 90 degrees without the EXIF mark, a "not a duplicate" button (Approve is that), a setting for the limits.

**Risks:** 1. The outcome now has two sources, the verdict and the flag. A place that reads `verdict.outcome` directly would still say auto-approved: grep for it in `api.py`. 2. The paid run may stop for money, at Rs 33.
3. A new photo of the same paper is likely missed when the angle or the background differs much.
