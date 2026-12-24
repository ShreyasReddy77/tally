# Slice 07 - Audit log page (#8)

**What:** a visitor opens the audit log and sees everything they approved, rejected or undid: the receipt, each changed field with its old and new
value, and when. **Why:** it shows that the desk keeps a record (story 35). Budget Rs 0: no model call. #7 already saves the events, so this is one
route that reads them and one page.

```mermaid
flowchart LR
    DESK["/review, /review/{id}<br/>approve, reject, undo (#7)"] --> DB[("storage.py<br/>audit_events")]
    DB -->|"list_audit_events(visitor)"| API["new: GET /api/review/audit"]
    API -->|"cookie tally_visitor"| WEB["new: /review/audit"]
    WEB -->|"receipt id"| DESK
```

**For him to decide:** nothing before the build. He sees the page (screens below) before it goes live.

## Trial results (24 Dec 2026, the 8 real samples, scratch SQLite, no model call, Rs 0)

`trial.py` in the scratchpad (`ticket-8/`, not in the repo) drove the real API through `TestClient`, then read `list_audit_events`.

1. **An event:** `{"receipt_id":"dev-021","action":"approve","changes":[{"field":"discount","old":34363,"new":null}],"at":"2026-12-24T09:24:47.214223Z"}`.
   The time is UTC with a `Z`. Undo has no changes; neither has a decision on an untouched receipt (dev-095, dev-008's reject).
2. **Items:** changed is `old` and `new`, added is `old: null`, removed is `new: null`. An added item can have no name, quantity or price.
3. **One surprise:** dev-008 with "AMOUNT" removed and "KOPI" added gave *one* change, AMOUNT to KOPI: `review.changes` pairs what is left over in order.
   The event cannot tell this from a rewritten item, so the page shows old and new and never says "edited". `review.py` stays as it is.
4. **Order** is by row id, newest first. Three events at exactly the same time (clock faked) still came back in the reverse of the order they were saved in.
5. **Two visitors** each got only their own events. An unknown visitor got `[]`. Somebody who only looked has no cookie.
6. **Size:** the log holds only one visitor's own events, and one event is short (see 1).

## Checks first (K2)

New tests go in `tests/test_review.py`, through `TestClient` with SQLite in `tmp_path`, using its `new_visitor`, `decide` and `undo`.

| Acceptance criterion | Check | Expected |
|---|---|---|
| 1. Only their own events | `test_one_visitors_audit_log_never_shows_for_another`: A approves dev-001, B rejects it, each reads the log | A: one approve. B: one reject |
| 2. Newest first | `test_audit_log_lists_events_newest_first`: approve, undo, reject | reject, undo, approve; the times never go up |
| 2. Same instant | `test_events_of_the_same_instant_are_listed_last_saved_first`: the same with the clock fixed (`storage.datetime`) | The same order. Fails if the query sorts by `at` |
| 3. What an event holds | `test_audit_log_gives_the_receipt_the_changes_the_decision_and_the_time`: total 32,000 to 25,000, one item added; the whole JSON compared | `receipt_id`, `action`, `changes` with `old` and `new`, `at` ending in `Z` |
| 3. How it is written | `web/lib/review.test.ts`, "a change is written with its old and new value": the changes of trial 1 to 3 | The words in the table under "The page" |
| 3. The time | `web/lib/review.test.ts`, "a time is shown on the visitor's own clock, with its zone": `process.env.TZ` set to Jakarta | `2026-12-24T17:30:00Z` is "25 Dec 2026, 00:30 GMT+7" |
| 4. Browser (F5) | `agent-browser`, screens below | No sideways scroll, focus always visible |

| Edge case | Check |
|---|---|
| No cookie, or a made-up one | `test_audit_log_of_somebody_who_only_looked_is_empty`: 200, `[]`, and no cookie is set |
| One visitor's log in a cache | The route joins `test_review_answers_are_never_cached`: `private, no-store` |
| Costs nothing | `/api/review/audit` joins the paths of `test_samples_are_served_with_no_model_call` |
| "audit" taken for a receipt id | Every test above gets a 404 if the route stands below `/api/review/{receipt_id}` |
| Long content | By eye at 360 px: a 200-character name without spaces, 12-digit amounts, an event with 100 added items |
| Four states (F6) | By eye: loading (slow API), empty, error with "Try again" (API stopped), success |

Commands: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src tests`, `uv run pytest -q`; in `web/`: `npx biome ci`, `npm test`,
`npm run build`. All pass (148 Python and 43 web tests pass today). For each new test, break the line it guards once and see it fail.

**Screens for him:** the full log and the empty log, each at 1280 and 360 px, light and dark (8 pictures), and `/review` with its new link. The full log
has an approve with changes, one without, a reject, an undo, and an item added, changed and removed. Reduced motion is checked, not pictured.

## Approach

**API** (`src/tally/api.py`): `GET /api/review/audit` answers `list[AuditEvent]`, the shape `receipt.py` already has: `list_audit_events(visitor) if
visitor else []`. It stands above `/api/review/{receipt_id}`. Under `/api/review` the middleware already makes it `private, no-store`.
`storage.py`, `review.py` and `receipt.py` do not change, so neither does the setup hash.

**No limit on the list:** it holds one visitor's own clicks. Someone who scripts thousands of events only slows their own
page. Deleting old rows comes with #9.

**Page** (`/review/audit`): the review queue's look, with its light at the top, its large heading and its rows on hairlines. No table, no new
colour, no new motion: the heading comes in as on `/review`, the rows with the existing `appear`, and reduced motion already stops both.

- Intro: "Every decision you made on a receipt, newest first. The old value is always what Tally read. Only you see this log."
- One row per event: the receipt id (a link to `/review/{id}`), the decision with its icon ("Approved", "Rejected", "Undone"), the time. Below
  them, one line per change: the field, the old value in the soft ink, the forward arrow, the new value in the accent colour. For a screen
  reader "Tally read" and "changed to" stand before the values. At 360 px the time and the changes go under the id.
- Time: the visitor's own clock with its zone, "24 Dec 2026, 14:54 GMT+5:30", in a `<time>` that holds the UTC value. Not Jakarta's time: the
  visitor wants to recognise what they just did.
- Empty: "Nothing decided yet", one sentence, and a pill "Open the queue". Failed: "The log did not load" with "Try again".

| Change | Label | Old | New |
|---|---|---|---|
| Amount changed | Total | Rp 32,000 | Rp 25,000 |
| Amount cleared, or filled in | Discount, or Tax | Rp 34,363, or "none read" | "blank", or Rp 0 |
| Item changed (renamed too) | Item | 1 × MIKA KECIL, Rp 0 | 2 × MIKA KECIL, Rp 0 |
| Item added | Item added | "none read" | 1 × KOPI, Rp 5,000 |
| Item removed | Item removed | AMOUNT, -Rp 7,800 | "removed" |
| No name, or no price | | "no name", "no price" in their place | the same |
| No changes: approve, reject | "Nothing changed" | | |
| No changes: undo | "Back in the queue, as you left it" | | |

**The way in** (changed after he could not find it, 24 Dec): "Audit log" in the header from 768 px up, and a button on `/review`. First plan:
**The way in:** `/review` says under its intro, in every state: "What you decide is kept in your audit log", with the link. Not in the header: at
360 px it has no room for a fifth link. On `/review/audit` the header already shows "Review queue" as the way back.

**Files:**

| File | Change |
|---|---|
| `src/tally/api.py` | The route |
| `tests/test_review.py`, `tests/test_api.py` | The tests above |
| `web/lib/api.ts` | Types `AuditAction`, `Change` (item or amount, told apart by `field`), `AuditEvent`; `useAuditLog` |
| `web/lib/review.ts`, `review.test.ts` | `ACTION_LABELS` (`DECISION_LABELS` plus undo), `changeWords`, `showTime`, with their tests |
| `web/components/review-list.tsx` (new) | The page frame (light, heading, intro) and the loading rows, moved out of `review-queue.tsx`, so both pages share them |
| `web/components/review-queue.tsx` | Uses them; the link |
| `web/components/audit-log.tsx`, `web/app/review/audit/page.tsx` (new) | The page and its title |
| `web/components/site-header.tsx` | Only the comment on `isReview`, which says "only the address of a receipt" |
| `web/app/globals.css` | One utility for a change line, if Tailwind's own classes are not enough |

**Docs:** README (the log, after `/review`), `GLOSSARY.md` (new term **Audit log**: one visitor's audit events, newest first), `ARCHITECTURE.md` (the
route and the page), NOTES (what the live check showed).

**Build order:** 1. Route and its tests. 2. Words and time with their tests. 3. Page, link, four states. 4. Docs, screens, then he sees it. One commit each.

**Going live:** no new table, nothing written, no environment change. Merge after his ok; Vercel swaps API and page together. Then on the live site, in
two browser profiles: approve one receipt with a change and undo it, read both logs, and see `X-Vercel-Cache` never HIT. Wrong: Vercel's instant rollback.

**Stays out:** filters, search, paging, export, grouping by day, "undo" from the log, a manager's log over all visitors, deleting old events (#9),
telling a removed item plus an added one from a changed one.

**Risks:** 1. The cookie ends 7 days after the last save, and the log looks empty from then on. 2. Order goes by row id: two tabs deciding two receipts in
the same few milliseconds on Postgres can come back a moment out of order. Nobody can see it at minute precision.
