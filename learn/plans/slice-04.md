# Slice 04 - Sample receipt page (#5)

**What:** the first web path. A visitor picks one of 8 sample receipts and watches its saved reading print line by line
beside the photo, doubtful lines lit, then sees the outcome. FastAPI reads the samples from a database that one command seeds.
**Why:** it shows what Tally does in seconds, with no model call, and it sets the design for every later page.

```mermaid
flowchart LR
    RUN["runs/dev-100.jsonl"] --> SEED["python -m tally.seed<br/>(laptop, by hand)"]
    CORD["data/cord/dev.parquet"] --> SEED
    SEED --> DB[("storage.py<br/>Neon, or a SQLite file")]
    DB --> API["api.py: /api/samples..."]
    API --> WEB["web/: / and /receipt/[id]"]
```

**Order:** part A runs on the laptop and ends with **his ok on the first real screen** (desktop and 360 px, light and
dark). Part B, the deploy, waits for his Neon and Vercel accounts. Budget Rs 0: no model call anywhere.

## Checks first (K2)

| Acceptance criterion | Check | Expected |
|---|---|---|
| 1. API: list, one receipt | `test_sample_list_gives_each_sample_with_its_outcome_and_total`, `test_sample_receipt_gives_fields_confidences_reasons_and_outcome`, `test_sample_photo_is_the_stored_jpeg`, `test_unknown_sample_is_a_404_with_a_message` | Pass, through `TestClient`, SQLite in `tmp_path` |
| 1. Storage and seed | `test_seed_saves_chosen_dev_receipts_with_photo_and_verdict`, `test_seeding_twice_keeps_one_copy`, `test_missing_database_url_is_named_in_the_error` | Pass |
| 2. No model call | `test_samples_are_served_with_no_model_call` (the fake `provider`: `calls == []` after all three endpoints), `test_api_starts_without_the_model_gateway_or_pyarrow` (imports `tally.api` in a new process, looks at `sys.modules`) | Pass |
| 2. Samples are saved results | `test_every_sample_is_in_the_saved_dev_run` (`SAMPLE_IDS` against `runs/dev-100.jsonl`) | 8 ids, both outcomes present |
| 3. The page | By eye, each sample: lines print, the count ends at n/n, doubtful lines lit with value and reason. Again with reduced motion on: all lines at once | Screenshots at 1280 and 360 px, light and dark |
| 3. Four states (F6) | Loading (slow network), empty (unseeded database), error with a working "Try again" (API stopped), success; unknown id | Never a dead end: every state links back to the samples |
| 4. Deployed | Part B, the live checks | Same screenshots on the live URL, no sign-in |
| Nothing else moved | `test_setup_is_still_the_frozen_one`; the 57 tests of today, unedited | Pass, same hash |

`uv run ruff check`, `uv run ruff format --check`, `uv run mypy src tests`, `uv run pytest -q`; in `web/`: `npx biome ci`,
`npm run build` (it also type-checks). For each new test, break the line it guards once and see it fail (playbook rule 1).

## Trial results (22 Dec 2026, Rs 0, scratch scripts, nothing in the repo)

1. **Verdicts** (`runs/dev-100.jsonl`, 100 records x 6 fields): confidence 1.0 on 533 fields, 0.75 on 23, 0.5 on 31, 0.25
   on 7, 0 on 6. So only **five values** exist, and the page needs no gradient. Reasons: failed sum 38 times, disagreement 36,
   malformed 1. Per receipt: 63 with no doubt, 25 disagreement only, 5 failed sum only, 6 both, 1 disagreement + malformed.
2. **Photos:** all 100 portrait, height/width 1.33 to 2.12, 418 to 2376 px wide, no rotation tag. As stored: PNG,
   303 KB to 11.7 MB, median 1.6 MB. As JPEG at width 1000 or less (quality 80): 24 to 264 KB, median 105 KB.
3. **The 8 samples as the readers saw them** (`llm._as_jpeg`, full size, quality 90): 74 to 253 KB each, **1.3 MB together**.
   Small enough, so no resizing code.
4. **A failed sum lights blank fields too:** dev-095 doubts the service charge and the discount, neither of which is printed.
   The page must show a blank doubtful field as "none read", or the count of doubts looks wrong.
5. **One Vercel project with Services runs this repo as it is.** Vercel's own `vercel dev --local` (CLI 69.7.0, no
   login, Linux container `node:24`) served Next.js at `/` and FastAPI at `/api/samples` on one port, Python 3.12.16.
   - `"entrypoint": "tally.api:app"` is **refused** (ENTRYPOINT_NOT_FOUND, because of `src/`); `"src.tally.api:app"` works.
   - The same command **fails on Windows** (EPERM on a symlink). Not needed: uvicorn plus `next dev` with a rewrite
     works on Windows (tried), so that is the local setup.
6. **pyarrow does not break the 500 MB limit, but it is most of the weight:** installed for Linux, all dependencies are
   226 MB, pyarrow alone 165 MB. Vercel's builder runs `uv sync --no-dev` (read in `@vercel/python` 44.0.0), so moving
   pyarrow to the `dev` group leaves about 61 MB. CI and the eval workflow install `dev` by default, so nothing changes there.
7. **One storage module covers both databases:** the same SQLAlchemy Core code (create, replace twice, read JSON and bytes)
   gave the same rows on SQLite and on a throwaway Postgres 16. SQLAlchemy 2.1 takes Neon's plain `postgresql://...` address
   and uses psycopg 3. The SQLite file could be deleted on Windows straight after.
8. **Versions that built together:** Next.js 16.5.3, React 19.3.1, Tailwind 4.3.5, TypeScript 6.0.3 (npm's `latest`
   is 7.1.2, but this set resolved to 6), Biome 2.6.11, FastAPI 0.168.4, SQLAlchemy 2.1.10, psycopg 3.3.10.

### Read in the official docs today

- Services (one project, several frameworks): current for new projects, **Beta on all plans**; the older
  `experimentalServices` is refused for new ones. Docs of 16 Dec 2026: https://vercel.com/docs/services
- Python 3.12 (default) to 3.15, `uv.lock` read as it is, 500 MB limit: https://vercel.com/docs/functions/runtimes/python .
  Request body limit 4.5 MB, so #9's 2 MB fits: https://vercel.com/docs/functions/limitations . Node 26 (default), 24, 22.
- Vercel Hobby: free, 1,000,000 function calls, 4 CPU-hours, 100 GB transfer a month, personal non-commercial use:
  https://vercel.com/docs/plans/hobby . "No card" is **not** stated on a Vercel page I found; if it asks for one, stop.
- Neon Free: permanent, no card, 1 GB storage (https://neon.com/pricing); 5 GB transfer a month, sleeps after 5 minutes
  (https://neon.com/docs/introduction/plans), wakes in a few hundred ms (https://neon.com/docs/introduction/scale-to-zero).
- Neon for serverless: use the **pooled** address (`-pooler` in the host) and no second pool in the app; psycopg 3 for Python:
  https://neon.com/docs/connect/choose-connection , https://neon.com/docs/guides/python

## The samples (dev only, each photo looked at)

| Id | Outcome | Why it is here |
|---|---|---|
| dev-000 | auto-approve | Clean: 3 items and a total, no tax line |
| dev-008 | review, 0 | A 40% item discount: no two of the three readings agree on the items, and the discount needed a vote |
| dev-014 | auto-approve | Clean with tax, a tall narrow receipt (2.12) |
| dev-021 | review, 0.25 | Tax, service and a discount printed among the items: disagreement and a failed sum |
| dev-028 | review, 0.75 | One letter: "donut" against "donnut", settled by the vote |
| dev-049 | auto-approve | **Approved, yet not fully correct:** no line says "total", only CASH 81.400, so the label leaves it blank |
| dev-069 | auto-approve | Clean with service charge and tax |
| dev-095 | review, 0.5 | The readers agree, but the receipt itself does not add up: 27,272 + 2,700 is not 30,000 |

Shop names, addresses and dates are blurred by CORD in all 8; no name, face, phone or card number is readable. Left out for
that: dev-034 (four card digits), dev-041 (a phone number), dev-013, dev-065 and dev-078 (readable shop logos).

## Approach, in build order

### Part A: on the laptop

1. `pyproject.toml`: pyarrow moves to `dev`. New, with the reason for each:
   - `fastapi`: the API named in the spec. `uvicorn` (dev): runs it locally; Vercel brings its own.
   - `sqlalchemy`: one set of tables and queries for Neon and SQLite. `psycopg[binary]`: the Postgres driver Neon recommends.
2. `src/tally/storage.py` (new): "Hides the database: Neon in production, a SQLite file on the laptop and in tests."
   - Tables, as the spec names them: `receipts` (`id` text key, `image` bytes: JPEG) and `verdicts` (`receipt_id` key and
     foreign key, `verdict` JSON: the whole saved `Verdict`, `mismatched_fields` JSON list). Nothing for #7 or #9 yet.
   - `class Sample(BaseModel)`: `receipt_id`, `verdict: Verdict`, `mismatched_fields: list[FieldName]`.
   - `save_sample(sample, image)` (creates missing tables; replaces that id only, in one transaction, so a later upload or edit is
     never wiped), `list_samples() -> list[Sample]` (by id), `load_sample(id) -> Sample | None`, `load_image(id) -> bytes | None`.
   - `DATABASE_URL` is read at each use, and a missing one raises an error that names it. `NullPool`: a connection per
     request, closed after it (Neon does the pooling, Windows can delete the file).
3. `src/tally/seed.py` (new): `SAMPLE_IDS` and `seed(sample_ids, run: Path)`. It joins saved records with `load_split("dev")`,
   makes the JPEG with `llm._as_jpeg` (as `freeze.py` already borrows it) and gets `mismatched_fields` from
   `scoring.label_mismatches`. The split is written in the code, so the test split cannot get in.
4. `src/tally/api.py` (new), GET only, plain `def`. It imports `receipt`, `threshold` and `storage`, never `llm` or `cord`.

   | Path | Answer |
   |---|---|
   | `/api/samples` | `list[SampleSummary]`: `receipt_id`, `outcome`, `total: int \| None`, `doubtful_fields: int` |
   | `/api/samples/{receipt_id}` | `SampleReceipt`: `receipt_id`, `fields: ReceiptFields`, `confidence`, `doubtful`, `outcome`, `score`, `threshold`, `mismatched_fields` |
   | `/api/samples/{receipt_id}/image` | `image/jpeg` |

   Unknown id: 404 `{"detail": "There is no sample receipt dev-999."}`. Good answers carry `Cache-Control: public, max-age=300,
   s-maxage=86400`, so most visitors never wake Neon, and samples still open while it is down. Errors are not cached.
5. `web/` (new): Next.js App Router, TypeScript strict, Tailwind 4, Biome (one package for lint and format,
   instead of ESLint and its plugins). No component, animation or theme library. `engines.node` 24.x.
   - `next.config.ts`: rewrites `/api/*` to `127.0.0.1:8000` (local only: Vercel routes it earlier), `agentRules: false`
     (else `next dev` writes its own `AGENTS.md` into the repo).
   - `lib/api.ts`: the two answer types, and `useApi<T>(path)` returning `loading | error + retry | missing | ready`.
   - `app/globals.css`: the tokens, the only place with hex (F1). `app/layout.tsx`: fonts, header, credit footer.
   - `app/page.tsx`: the sample list. `app/receipt/[id]/page.tsx`: photo and paper. `components/paper.tsx`: the printing.
6. `.github/workflows/ci.yml`: a second job `web` (Node 24, `npm ci`, `npx biome ci`, `npm run build`).
7. Docs: README and NOTES (how to run it), `DECISIONS.md` T13 (one project with Services, SQLAlchemy, images in the database),
   `GLOSSARY.md` (sample receipt), `ARCHITECTURE.md`, `CLAUDE.md` map (`web/`), F6 copied into `CODING_STANDARDS.md`.
8. **Stop: he looks at the real screen.** Then review, merge to `main`; #5 stays open for part B.

To run it locally (three PowerShell windows, or in the background):

```powershell
$env:DATABASE_URL = "sqlite:///C:/Tally/data/tally.db"; uv run python -m tally.seed
$env:DATABASE_URL = "sqlite:///C:/Tally/data/tally.db"; uv run uvicorn tally.api:app --port 8000
npm --prefix web run dev
```

### The receipt page

> **Replaced by v2 (22 Dec 2026).** The bar at the edge, the flat tint, the token table and "Read again" below are v1, which
> he rejected. Now: a horizon wipes the screen and the photo fills in from its own outlines; the printer prints line by line
> and "Tear off" brings it back to Ready; a doubtful line glows (stronger with more doubt) with its number and reason; a dotted
> orb shows the lowest confidence. Samples pass behind bending glass. Type: Zalando Sans, Zalando Sans Expanded, Red Hat Mono.
> Colours and sizes live in `web/app/globals.css`. The rules on lines, reasons, honest words and reduced motion still hold.

**Confidence to light.** One rule for the five values, no hand-picked colours: a line at 1.0 is plain ink. Below it, the line
gets a bar at its left edge, its confidence as a number ("0.75"), a short reason, and a tint of
`color-mix(in srgb, var(--lit) (20% + 60% x (1 - confidence)), var(--paper))`: 35%, 50%, 65%, 80% for 0.75, 0.5, 0.25, 0.
Colour is never the only sign. The item list is **one** field today (split per item in #7), so its lines light as one block.

**Reasons in words.** Short, on the line; long, once per reason, under the outcome as "Why a person checks it":

| Reason | On the line | Below |
|---|---|---|
| disagreement, above 0 | readers differ | The two readers gave different answers. A third model voted, and two of the three agreed. |
| disagreement, at 0 | no two agree | The two readers and the vote gave three different answers. |
| failed sum | sum fails | These amounts do not add up. The check cannot tell where the difference comes from, so all of them are lit. |
| malformed | not a valid amount | An amount is missing or below zero, or an item has no price. No sample has this one. |

At 0 with malformed as well, use the first row's first sentence only: the vote may have settled it.

**Lines.** Every item; then subtotal, service charge, tax and discount when printed **or** doubtful (blank: "none read"); then
the total, larger. Lines per sample: 3 (dev-028) to 9 (dev-021). Money: `Rp 45,500`, from `Intl.NumberFormat`.

**Motion.** Ref 2: the paper starts as a slit and grows line by line, 140 ms each (9 lines: 1.3 s), each line fading in and,
if doubtful, lighting up. The shell counts "reading 5/9" from the real lines; the outcome appears after the last. "Read
again" replays it. One `printed` counter in state, CSS transitions, no library. **Reduced motion:** `printed` starts at the
last line, no transitions. All lines are in the page from the start (screen readers do not wait), the count is hidden from them and the outcome is a
`role="status"`. No scan beam over the photo: where a field is printed is unknown until #7.

**Honest words.** "A saved reading, played back. No model runs here." Outcome: "Auto-approved" or "Review queue", with "Lowest
confidence 0.25, threshold 1.00" from the answer. Last line of the paper, from `mismatched_fields`: "Against CORD's label: fully
correct" or "not fully correct: total". Without it dev-049 would show a known mistake as a success.

**Tokens** (contrast computed with the WCAG formula; text needs 4.5, bars 3):

| Token | Light | Dark | Lowest contrast (light / dark) |
|---|---|---|---|
| `--page`, `--shell`, `--paper` | #f4f4f6, #e9eaf0, #ffffff | #070b11, #0f141e, #171d2b | backgrounds |
| `--ink` | #12141c | #eef0fa | 15.3 / 14.8 plain; on the strongest tint 8.9 / 5.8 |
| `--ink-soft` | #565c70 | #a6aec6 | 5.5 / 7.6; **never on a lit line** (3.2 / 3.0 there), use `--ink` |
| `--accent` (links, focus ring, button) | #4150c4 | #9eacfe | 5.5 / 7.9; text on the button 6.6 / 9.2 |
| `--lit` (tint) | #9e97f7 | #5a5fd6 | see `--ink` |
| `--lit-edge` (bar) | #5a4fd6 | #bbb4fa | 6.0 / 8.8 against the paper |
| `--rule` (dashed lines) | #c6c9d6 | #39425a | decoration only |

Light mode is ref 2 (white paper on a grey shell), dark is ref 6 (near-black, the lit lines are the only glow). The theme follows
the system. **Fonts:** Schibsted Grotesk for the page, Spline Sans Mono for the paper, both through `next/font`, so no visitor
request goes to Google. Body 16 px, nothing under 13 px (ref 2's 11 px grey hints are too faint). Shell radius 28 px, zigzag paper edges by CSS mask.

**Layout.** Desktop (1280): photo left (sticky), paper right at 400 px, outcome under it. 360 px: one column, outcome chip, the photo
in a frame 38% of the screen high (tap opens it full size), then the paper at full width, so the printing is seen without
scrolling. The photo frame has a fixed size, so nothing jumps. List: cards with zigzag edges: the photo (the same file, so the receipt
opens at once), outcome, total, "5 fields in doubt". Footer: "Receipt photos: CORD v2, CC BY 4.0, converted to JPEG", with both links.

### Part B: deploy (blocked on his accounts)

**Only he can do** (goes into `SETUP.md` as step 5, after part A is on `main`):

1. https://neon.com : sign up with GitHub, create project `tally`, region **AWS Asia Pacific (Singapore)** (it cannot be changed later).
   Connect > "Connection pooling" on > copy the address (its host contains `-pooler`) into `.env` after `DATABASE_URL=`.
2. https://vercel.com : sign up with GitHub on Hobby, "Add New Project", give it access to the `tally` repo only, import it. Framework:
   **Services**. Add `DATABASE_URL` as a Secret, **Production only**, same address. Deploy. If either site asks for a card, stop.
3. Send Claude the site's address (not the database address).

**The builder, before his step 2,** adds `vercel.json` (in part A's merge) and seeds Neon:

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "regions": ["sin1"],
  "services": {
    "api": { "root": ".", "entrypoint": "src.tally.api:app" },
    "web": { "root": "web/" }
  },
  "rewrites": [
    { "source": "/api/(.*)", "destination": { "service": "api" } },
    { "source": "/(.*)", "destination": { "service": "web" } }
  ]
}
```

`uv run --env-file .env python -m tally.seed` prints "saved 8 samples". **After it, on the live address:** the list has 8 samples;
an unknown id gives 404; a second request says `x-vercel-cache: HIT`; one request after 6 idle minutes is timed (Neon asleep); the
page opens in a private window with no sign-in; screenshots at 1280 and 360 px, light and dark; the browser bundle holds no
`postgresql://`. The address goes into README. Then #5 closes.

## Choices

| Hosting | Good | Bad | Chosen? |
|---|---|---|---|
| One project, Services | One address, no CORS, deploys and rolls back together, ran locally | Beta | Yes |
| Two projects | Only finished features | Two setups for him, two versions can drift | Fallback: same code, the rewrite in `next.config.ts` points at the API's address |
| Next.js with `api/index.py` | One project | Docs keep it for existing projects only | |

| Storage | Good | Bad | Chosen? |
|---|---|---|---|
| SQLAlchemy Core | Same code on both, typed; dates and edits in #7 and #9 come free | A dependency (18 MB) | Yes |
| psycopg and sqlite3 by hand | One dependency less | Two placeholder styles, JSON and bytes types handled by us, grows with #7 and #9 | |

**Seams:** HTTP through `TestClient` for everything a visitor gets; `seed()` for what goes in. No mocks of our own code.

**Playbook rules:** 1 yes (above). 3 yes (four states). 4 yes (nothing kept in server memory, Neon pools). 6 partly: GitHub
secret scanning and push protection are already on, and the page has no secret; the rest waits for the ship gate. 8 partly: a clear
404, no stack trace; 400 and 429 come with #9.

**Room left for later:** #6 puts the headline above the list on `/`. #7 adds its own tables, keyed by
receipt id; the whole saved `Verdict`, readings included, is already there for it. #9 adds columns to `receipts`; tables here are only created, never changed, so #9 brings the first migration.

**Assumptions (K1):** 1. "Seeded from saved dev records" means 8 chosen receipts, not all 100. 2. `mismatched_fields` is not in the ticket; it is
one line on the page, and without his ok it goes, and dev-049 with it. 3. Previews of branches have no database and show the error state.

**Stays out:** headline, curve, baselines, method page (#6); boxes, editing, per-item doubt (#7); upload (#9); a theme switch, a nav menu.

**Risks:** Services is Beta and only its local server was tried, not a real deploy (nor `regions` next to `services`, which the published schema allows). A Postgres-only bug can pass the SQLite tests (known
`shortcut:` in the spec); the seed on a throwaway Postgres in Docker is one extra local check. A reseed can take a day to show (cache). `TestClient` prints
a deprecation notice about `httpx`. Found on the way: dev-027 and
dev-044 are the same photo (pixels differ by at most 2 of 255), both auto-approved, so the 63 hold 62 different receipts. For #6's
wording and #9's near-duplicates, not for this ticket.
