# Slice 05 - Home and method pages (#6)

**What:** the home page gets the result: the straight-through rate, the curve and both baselines. A new page, `/method`, says how
it was measured. Both read one saved report through the API. **Why:** this is the number the whole project exists for, and a
visitor must be able to judge it. Budget Rs 0: no model call, the test split is never read.

```mermaid
flowchart LR
    RUN["runs/dev-100.jsonl"] --> SCORE["python -m tally.score dev ... --save<br/>(laptop, by hand)"]
    CORD["CORD labels"] --> SCORE
    SCORE --> DB[("storage.py: new table reports,<br/>one row per split")]
    DB --> API["api.py: GET /api/reports<br/>test first, then dev"]
    API --> WEB["web/: / and /method"]
```

## For him to decide (one question, nothing waits for it)

**The three figures in the hero.** Today they count the samples: 8 picked by hand, 4 auto-approved, 4 sent to a person. Next to a
63% result, "4 of 8" reads like a second, worse rate. **Recommended:** same place, same style, but the result:
`63%` approved with no human, `98.4%` of those fully correct, `93.7%` by the strict rule, and under them "Dev split: receipts used for
tuning". **Until he answers:** the hero stays exactly as approved and the result is the section right below it.

## Checks first (K2)

| Acceptance criterion | Check | Expected |
|---|---|---|
| 1. Numbers come from the saved report | `test_saving_the_report_puts_its_numbers_in_the_database` (`score.main` with `--save`, then `storage.list_reports()`), `test_reports_give_the_numbers_of_the_saved_run` (`TestClient`) | Pass, SQLite in `tmp_path` |
| 1. None hard-coded | By eye: serve a made-up report (other counts, other target, 3 curve points) from a scratch SQLite file | Every number on `/` and `/method` changes, and none of today's is left |
| 2. Dev split named until the test run | `test_the_test_report_comes_first_once_it_is_saved`; by eye with a made-up `test` row in the scratch file | "dev split" before; after, "test split" leads and dev is the second column. No code change |
| 3. Scoring rules and weak spot | By eye against README "How a receipt is scored", rule by rule | All 7 bullets, the two late rules marked |
| 4. Browser (F5) | `/` and `/method`, 1280 and 360 px, light and dark, and with reduced motion | No sideways scroll, no label on another |

Edge cases:

| Case | Check |
|---|---|
| A run of part of a split must not become the headline | `test_a_run_of_part_of_the_split_is_not_saved`: exits, names both counts, table unchanged |
| Saving again | `test_saving_a_report_again_replaces_only_that_split` |
| Nothing saved yet | `test_no_saved_report_is_an_empty_list_that_is_not_cached` |
| The API must not load the gateway | `/api/reports` joins the lists in `test_good_answers_are_cached...` and `test_samples_are_served_with_no_model_call`; `test_api_starts_without_the_model_gateway_or_pyarrow` stays as it is |
| The same receipt twice | `test_approved_receipts_with_the_same_label_count_once_as_different` |
| 32 of 33 is 96.97%: prints as "97%" and still misses | `web/lib/report.test.ts`: the word "reached" or "missed" comes from the counts, never from the printed share |
| Nothing auto-approved | same file: no share, no dot, no division by zero |
| Axes for another run | same file: every dot of a made-up run lies inside the axes |
| Four states (F6), for the home result and the method numbers | By eye: loading, empty (unseeded file), error with a working "Try again" (API stopped), success. Samples and result fail separately |
| **The samples must not move** | "All samples" from a receipt opened directly, and Back from a receipt, with a slow and a fast `/api/reports`, 1280 and 360 px: the samples stand where they did before (0 to 1 px, `getBoundingClientRect`) |
| Header from `/method` | Receipt > Method > All samples: no wave, no flash of the old photo |
| Nothing else moved | `test_setup_is_still_the_frozen_one`, same hash; today's tests, only one import line edited |

Commands: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src tests`, `uv run pytest -q`; in `web/`: `npx biome ci`,
`npm test`, `npm run build`. All pass. For each new test, break the line it guards once and see it fail. Browser: `agent-browser`.

## Trial results (23 Dec 2026, Rs 0, scratch scripts, nothing in the repo)

1. `uv run python -m tally.score dev runs/dev-100.jsonl` gives the known numbers: threshold 1.00, 63/100, 62/63 (98.4%), strict 59/63
   (93.7%), accept all 83/100, one reader 73/100.
2. **The curve has 5 points**, because confidence has five values:

   | Threshold | Auto-approved | Of those fully correct |
   |---|---|---|
   | 1.00 | 63 | 62 (98.4%) |
   | 0.75 | 83 | 77 (92.8%) |
   | 0.50 | 88 | 80 (90.9%) |
   | 0.25 | 94 | 83 (88.3%) |
   | 0.00 | 100 | 83 (83.0%) |

   The last one **is** the baseline "accept all": same receipts, same count. Only "one reader" is a separate point.
3. The whole `Report` as JSON is 5.4 KB, most of it `mismatches` with label text. What the pages need is about 600 bytes. It went into a
   new SQLite table and came back equal. `create_all` added that table to a database that already had the other two.
4. **`tally.scoring` loads `tally.llm`** (through `reader.py`). So `storage.py` and `api.py` must not import `Report` or `CurvePoint` from it.
   `Split` has the same problem: it sits in `cord.py`, next to pyarrow.
5. **New: two photos are in the dev split twice, not one.** dev-027 and dev-044 (known, both approved), and dev-016 and dev-038 (both in
   review, seen side by side). So 100 dev receipts are 98 different ones, and 63 approved are 62. The two pairs are also
   the only receipts with equal labels, so counting different labels finds them without opening a photo.
6. Live: `/api/samples` answers 200 with 8 samples from Vercel's cache; `/api/reports` does not exist yet; `/method` is a 404.
7. Vercel's cache key holds the deployment (https://vercel.com/docs/caching/cdn-cache/purge), so **a new deploy starts with an empty
   cache**. A report saved without a deploy can take a day to show.
8. Contrast on the page background: `--color-accent` 5.8 light, 9.2 dark; `--color-ink-soft` 6.2 and 8.7. (`--periwinkle` in light is under
   3: glow only, never the line.) dataviz's validator passes the light line and calls the dark one too light for a set of several
   series; here it is one series in the approved palette, so it stays.

## Approach, in build order

**1. Python**

- `receipt.py`: `Split` moves here from `cord.py`, and `CurvePoint` from `scoring.py`. New `RunCounts(BaseModel)`: `receipts`, `auto_approved`,
  `auto_approved_different`, `auto_approved_fully_correct`, `auto_approved_strictly_correct`, `accept_all`,
  `one_reader_no_checks`, `curve`. None of this is in the setup hash.
- `scoring.py`: `Report(RunCounts)` keeps its other three fields. New count: the different labels among the auto-approved. It carries
  `shortcut: two real receipts with equal items and amounts count as one, compare the photos when #9 brings its image hash`.
- `storage.py`: `SavedReport(RunCounts)` adds `split`, `command`, `target`, `threshold`. Table `reports`: `split` (key), `report` (JSON).
  `save_report(report)` replaces that split's row in one transaction. `list_reports()` gives test first, then dev.
- `score.py`: `--save`. It prints the report as today plus one new line, "  different receipts among them: 62", then saves. It exits before saving
  when the run does not hold every receipt of the split. So the command that prints a number is the one that publishes it.
- `api.py`: `GET /api/reports` returns `list[SavedReport]`, cached like the samples, an empty list not cached:

```json
[{"split": "dev", "command": "uv run python -m tally.score dev runs/dev-100.jsonl", "target": 0.97, "threshold": 1.0,
  "receipts": 100, "auto_approved": 63, "auto_approved_different": 62, "auto_approved_fully_correct": 62,
  "auto_approved_strictly_correct": 59, "accept_all": 83, "one_reader_no_checks": 73,
  "curve": [{"threshold": 1.0, "auto_approved": 63, "fully_correct": 62}]}]
```

**2. Web** (no new dependency)

- `lib/api.ts`: types `CurvePoint`, `SavedReport`; `useReports()` on the existing `useAnswer`. The first report is the headline.
- `lib/report.ts` (new, pure, tested): `share(count, of)`, `reachesTarget(report)`, `chartOf(report)` (axes and dots in percent of the plot).
- `components/result.tsx` (new): the home section. `components/curve.tsx` (new): the chart. `app/page.tsx` asks once and hands the answer on.
- `app/method/page.tsx` (title) and `components/method-view.tsx` (new).
- `components/site-header.tsx`: a "Method" link in the empty right column, on every page.
- `components/stage.tsx`, `site-header.tsx`: the wave plays only between home and a receipt. Today it plays on every way back to `/`, and
  after Receipt > Method it would bring up the old photo. Going from a receipt to `/method` clears the canvas.
- `app/globals.css`: the glow of the line, from existing tokens. `app/layout.tsx`: the default title becomes "Tally".

**3. Docs:** README (what the site shows, `--save` in the run steps), NOTES (trial result 5), `GLOSSARY.md` ("Saved report"), `DECISIONS.md` T14
(report saved by the scoring command, chart form), `ARCHITECTURE.md`.

**4. He looks at the real screens** (desktop, 360 px, light, dark), then review, then live.

### The curve

One line, two shares: across, receipts approved with no human; up, how many of those are fully correct. Up and left is stricter.

- **5 dots and straight pieces between them.** No smoothing: nothing was measured between two dots. The caption says so.
- Line 2 px in `--color-accent` with ref 6's blue-lilac glow around it. No filled area: the axes do not start at 0. Axes start at the ten
  below the lowest dot (today 60% and 70%), with a printed tick at every ten.
- The chosen threshold is the largest dot, labelled above: "63% approved, 98.4% fully correct". The last dot is labelled "Accept all, 83%". "One
  reader, no checks, 73%" is a hollow dot off the line. Dashed line: "target 97%". Each curve dot carries its threshold in small type.
- **Form:** an SVG stretched to the box draws only lines (`vector-effect: non-scaling-stroke`). Dots and words are HTML placed in percent, so
  text stays 14 px at every width and no code measures the screen.
- Under it a `<details>` "The curve as a table" (the five rows above). Each dot has a native `title`. No animation.

### Home, the new section between hero and samples

Desktop: words left (5 of 12 columns), chart right (7), one screen high. 360 px: number, words, chart, comparison, in one column. The box
is **as high while loading, empty or failed as with data**, or the samples below it jump. It takes over the hero's fade; the samples keep the page colour.

> **Straight-through rate**
> **63%** / 63 of 100 receipts approved with no human. The other 37 go to a person.
> 62 of those 63 (98.4%) are fully correct. The target is at least 97%: reached.
> By the strict rule: 59 of 63 (93.7%). The scoring was loosened after the dev run, before any test receipt was read.
> *These numbers are from the dev split, the receipts used for tuning. The test split is still sealed.*
> How this was measured (link)

| | Approved with no human | Of those fully correct |
|---|---|---|
| Tally | 63 of 100 | 62 of 63 (98.4%) |
| Accept all | 100 of 100 | 83 of 100 (83%) |
| One reader, no checks | 100 of 100 | 73 of 100 (73%) |

Caption: "Each dot is one threshold. This run has only 5 confidence levels, so there are 5 dots; the line just joins them."
With a test report the note reads: "These numbers are from the test split, read once, after the freeze."
States: "Loading the result" / "No result yet" / "The result did not load" + "Try again", with the existing `NoticeCard`.

### `/method`

One column, 68 characters wide, left-aligned, no glow, no chart. **All measured numbers sit in the first block**, so only that block has the four
states, and the words below can always be read.

1. **The numbers.** One column per saved report (test first): receipts, target, threshold, auto-approved, different receipts among them,
   fully correct, by the strict rule, accept all, one reader, sent to a person, and the command that gives them. When the different count is
   lower: "Some receipts are in the split more than once, so these 63 are 62 different ones."
2. **Two splits.** "The dev split is for tuning. The threshold was picked on it. The test split is for the final number: it is read once, after the
   freeze." While there is no test report: "That has not happened yet, so every number here is from the dev split and may flatter Tally."
3. **How a receipt is read.** "Two readers, models from different companies, read every receipt. Where they disagree, a third model votes. Then the
   receipt's own sums are checked. That gives each field a confidence. A receipt is approved only if its least sure field reaches the threshold."
4. **What fully correct means.** The README's rules in its order. Then: "The last two rules were added after the dev run and before any test receipt
   was read. Some labels copy a damaged print: BRE/D where the readers say BREAD. The strict rule is the scoring without them, and its count is
   always shown beside the result."
5. **The threshold.** "The lowest score at which the approved dev receipts reach the target."
6. **The freeze.** "The prompt, the models and the checks were fixed before the full dev run. Every saved reading carries their setup hash, a kind of
   fingerprint, and the test split opens only for that same hash."
7. **Two baselines.** "Accept all: approve every receipt with the fields Tally read. One reader, no checks: approve every receipt with the first reader's
   fields. From one reader to accept all is what the second reader and the vote add. From accept all to Tally is what sending doubtful receipts to a
   person adds."
8. **The weak spot.** "The shop name and the date are blurred in CORD v2, so Tally does not read them. It cannot say how well it would."
9. **The receipts.** "CORD v2 by NAVER Clova: real Indonesian receipts, CC BY 4.0. Photos are converted to JPEG." With both links.

## Going live, never broken

Old code ignores the new table and new code treats a missing row as "No result yet", so this order leaves no gap:

1. Review done, tests green, his ok on the screens. From that same commit, on the laptop:
   `uv run --env-file .env python -m tally.score dev runs/dev-100.jsonl --save` (his router blocks the Neon name: set `PGHOSTADDR` for this one
   command, PROGRESS.md "Next step" 4). It creates `reports` and its dev row. The 8 samples are **not** reseeded. The live site does not change.
2. Merge to `main`. Vercel swaps API and pages in one deploy, with an empty cache.
3. Check: `/api/reports` gives the row above; `/`, `/method` and one receipt at 1280 and 360 px, light and dark; the second request is a cache HIT.
4. If it is wrong: Vercel's instant rollback. The extra table harms nothing.

**#11 later:** the same command with `test runs/test-100.jsonl --save`, then its README commit deploys and empties the cache.

## Choices

| Report to API | Good | Bad | Chosen? |
|---|---|---|---|
| `tally.score --save` | Printing and publishing are one command; works for test as it is | One more step than the seed | Yes |
| `tally.seed` writes it too | One command | Rewrites the samples each time, and needs a split option for #11 | |
| JSON file in the repo | No table | The number comes from a second copy of the result, and #11 needs a build | |

Also decided: `/api/reports` is a list, so the switch to test is an order in one query, tested in Python. Failures by type stay in the
command's output, nobody asked for them on a page. The two repeated photos are said in words, not removed: the split is CORD's.

**Assumptions (K1):** 1. "First page" means `/`, not only the first screen. 2. Words like "one letter off" or "a blank quantity counts as 1" are rules, not
measured numbers, so they are written in the page.

**Stays out:** choosing a threshold on the page, tooltips beyond the native one, failures by type, the review queue (#7), the test run (#11), any
change to scoring or to the hero beyond his answer above.

**Risks:** the box above the samples is the likeliest thing to break #5's "Back stays where you were", so it has its own check. Equal labels could be two real
receipts in the test split: #11 looks at each pair before publishing. If a field is added to `SavedReport` later, save every report again before that deploy,
or `/api/reports` fails on the old row. Vercel previews have no database and show the error state, as today.
