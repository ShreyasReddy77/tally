# Slice 10 - Test run and the headline (#11)

**What:** the 100 test receipts are read once, with the frozen setup and dev's threshold, and the result becomes the headline on the site and in the README. **Why:** dev was used for tuning,
so its 98.4% may flatter Tally. **The result is published whatever it is.** Budget: Rs 42 to 54 for the test run, at most Rs 4 for the proof before it.

```mermaid
flowchart LR
    A["Part 1 on main<br/>workflow, guards, words for both outcomes"] --> B["freeze.txt on main"]
    B --> C["eval.yml from main, split=test<br/>once, resumes from its own cache"]
    C --> D["runs/test-100.jsonl committed"]
    D --> E["tally.score test ... --save<br/>Neon, threshold from threshold.py"]
    E --> F["Part 2 on main: README, docs<br/>its deploy empties the edge cache"]
```

## Questions for him

1. **The small words on the first page** (below, "What the site shows"). The line under the three figures would say "Test split, read once. Target 97%: missed", or "reached".
   Recommended: yes. Without it a miss is only said further down. He sees it with made-up numbers for both outcomes before part 1 goes live.
2. **May the loader be tried on the labels of CORD's train split first?** No photo, no model, Rs 0; train is neither dev nor test. Recommended: yes (step 2). `cord.py` has only met dev's
   labels: an item without `nm`, or an amount written as a list, stops it with an error. T1 says tuning is on dev only; this tunes nothing, but it is a third split. If no: skip step 2, "When it goes wrong" covers it.

Settled, not asked again: the run starts without asking once the credit covers it (his answer 6 in `PROGRESS.md`). No redesign.

## Trial results (25 Dec 2026, dev and fake data only, Rs 0.13)

| Tried | Result |
|---|---|
| `setup_hash()` today against `runs/dev-100.jsonl` | Equal on all 100 records: `570a4017...5efb96c` |
| `uv run python -m tally.score dev runs/dev-100.jsonl` | threshold 1.00; 63/100 approved; **62/63 (98.4%)**; strict 59/63 (93.7%); accept all 83/100; one reader 73/100; 62 different |
| Credit, `GET /v1/credits` | **Rs 285.69 left** (`credits_inr`). Two dev calls of Rs 0.036 and 0.097 lowered it by 0.133, so this field is the money left; `total_usage` only counts up. A wrong key gets 401 |
| A test report beside dev's: SQLite in the scratch folder, a copy of dev named `test-...` | Refused without the marker. With it, saved. The API gives test first, the first page shows only test, `/method` shows test, then dev. No sideways scroll at 1280 and 360 |
| The same with 61 of 63 | "96.8% ... The target is at least 97%: **missed**", strict 56 of 63 beside it. The words hold |
| Baselines 2 points apart (accept all 78 and 60) | **"Accept all" and "One reader, no checks" are printed over each other**, at 1280 and 360. Dev is 10 points apart, so it never showed |
| `tally.score test ...` | **Does not say which threshold was used** |
| The live workflow run of 22 Dec | Its step took 4 min 5 s for 162 calls, so 100 receipts take about 6 minutes |
| Names and sizes on Hugging Face at the pinned revision (still the newest) | `data/test-00000-of-00001-9c204eb3f4e11791.parquet`, 234,202,795 bytes. Never fetched |
| Equal labels in dev | The two known repeats, photos 0 of 256 points apart |

Not tried: light mode, Neon, the workflow, the GitHub secret.

## Checks first (K2)

| Acceptance criterion | Check | Expected |
|---|---|---|
| 1. Marker | `test_the_freeze_marker_names_the_frozen_setup` (`test_freeze.py`, comes with `freeze.txt`) | `freeze.txt` holds `FROZEN_SETUP_HASH` |
| 1. Once | `test_the_test_split_is_read_whole_or_not_at_all` (`test_run.py`): `test --limit 1` and `--limit 4` with 3 receipts and a right marker | Refused, no provider call, no file. So `test-100.jsonl` is the only name a test run can have, and `test_run_refuses_to_overwrite_saved_records` guards it |
| 1. Resumes | `test_run_stopped_by_no_credit_resumes_without_repeat_calls`, now for `dev` and `test` | 6 calls in all, none twice |
| 1. Saved | The command in step 7 | 100 records, one setup hash, as many calls as different request hashes |
| 2. Threshold | `test_the_test_report_uses_the_dev_threshold_and_picks_none` (`test_scoring.py`, replaces `..._for_dev_only`): `[RIGHT, WRONG_TOTAL]`, both approved | dev prints `threshold: none (...)`; test prints `threshold: 1.00 (picked on dev, unchanged)` and `straight-through rate at it: 2/2 (100.0%)` |
| 2. Not changed later | `test_a_run_approved_at_another_threshold_is_not_saved` (is there) | Passes |
| 3. Site | `curl` of the live `/api/reports`, against the printed report | Test first, the same counts, its command |
| 3. README | Every number is a line in the output of the command above it | By eye, line by line |
| 4. Browser | `agent-browser`, 1280 and 360 px, light and dark, `/` and `/method`: fake reports before part 1, the live site after part 2 | No overlap, no sideways scroll, "missed" or "reached" as the counts say |

| Edge case | Check |
|---|---|
| Two real receipts with equal labels | `test_receipts_with_the_same_label_and_other_photos_are_different`; `test_approved_receipts_with_the_same_label_and_photo_count_once_as_different` gets similar photos |
| Baselines close together | `report.test.ts`: "two baselines close together leave room for both names under the dots" |
| Nothing frozen moved | `test_setup_is_still_the_frozen_one`, untouched |

Commands: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src tests`, `uv run pytest -q`; in `web/`: `npx biome ci`, `npm test`, `npm run build`. Before this ticket: 256 passed, 4 skipped; web 68.
Break the guarded line once for each new test. `test_test_split_opens_only_with_a_marker_for_this_setup` needs `--limit 3`, since the behaviour changes.

## Approach: Python and the workflow (part 1)

- **`cord.py`:** the test file's name in `SPLIT_FILES`, typed `dict[Split, str]`; drop the "#11 adds its name" comment. `refuse_unless_frozen` still runs before the download.
- **`run.py`:** after `load_split`, before any call: for `test`, stop unless `--limit` is the number of receipts in the split.
- **`score.py`:** for `test`, print the threshold line of the check above, from `THRESHOLD`, and the rate at it. `pick_threshold` stays behind `args.split == "dev"`. There is no option for a threshold, and `--save` refuses records
  approved at another one. That is the whole lock.
- **Repeats:** today two approved receipts with equal labels count as one, and `/method` then says "Some receipts are in the test split more than once". For two real receipts that is untrue. So `scoring.py` gets `repeats(receipts) -> dict[str, str]`
  (a later id to the first one with an equal label **and** `similar_photos(points_apart(...))`), and `score_run` takes it as its third argument. `score.py` prints each pair. Remove the `shortcut:` there. Dev must stay at 62.
  `printed_report` in `test_scoring.py` writes fake image bytes: give it `png(...)`. Fixed before the run, so that nobody has to choose after seeing the numbers.
- **`freeze.txt`:** one line, the hash. Alone in its commit (step 5).

**`eval.yml`:**

| Now | Then |
|---|---|
| Input `limit` only, job `dev`, `tally.run dev` | Input `split` (choice dev or test, required, no default), job `check`, `tally.run "$SPLIT" --limit "$LIMIT"`, both through `env` |
| Cache `eval-cache-<run>-<attempt>`, restored by `eval-cache-` | `eval-cache-<split>-<run>-<attempt>`, restored by `eval-cache-<split>-` |
| Step "Add the pilot's answers" | Removed. The files stay in `runs/dev-30-answers/` |
| Artifact `dev-<limit>` | `<split>-<limit>-<attempt>`, with `runs/<split>-<limit>.jsonl` and `data/cache` |

The last two cache changes make a dev run start with no answers. That is what proves the secret: with today's cache all of dev is answered for free, also with a dead key.

**Branch or `main`:** `eval.yml` is on `main` already, so `gh workflow run eval.yml --ref <branch>` runs the branch's version. A branch reads `main`'s caches, `main` never reads a branch's.
So: **the proof from the branch, the test run from `main`.** Then the marker, the guards and the words for a miss are public before the first test receipt is read, and a resume finds its answers whatever happens to the branch.

**What "once" means:** each answer is asked once, and there is one file of records. A run that dies saves its answers (`if: always()`), and the next start pays only for the rest: the same run going on.
Pressing the button again before the records are committed gives the same records for Rs 0; after that it is refused.

## What the site shows (part 1, live before the run)

The report decides everything, as built in #6 (T14). The home page shows only the first report, so test. **Dev stays on `/method`, under test, and in the README.**

| Where | Today | Then |
|---|---|---|
| `hero.tsx`, line under the figures | "Dev split: receipts used for tuning", nothing for test | Test: "Test split, read once. Target {97%}: {reached or missed}", by `targetWord`. The first screen is at least 640 px high, so the line keeps clear of the horizon in a short window. One line of 268 px at 360, in the place that is kept for it |
| `result.tsx`, under the figures | Dev: "...No test result is published yet." Test: "...read once, after the freeze." | Unchanged, both right |
| `result.tsx`, strict row | "loosened after the dev run, before any test receipt was read" | Unchanged |
| `result.tsx`, under the two shares | Nothing | "Wrong approvals: {n} with Tally, {m} if everything is approved." His wish, 25 Dec, after the result |
| `result.tsx`, "The curve as a table" | The table | Under it "The command that gives these numbers" and `report.command`. Headline and baselines have theirs on `/method`, the curve is only here |
| `curve.tsx`, "One reader, no checks" | Beside its dot | If its dot is level with or under accept all's: `top: max(its dot, accept all's dot + 36px)`. Tried in the browser: 3 px clear at both widths. Dev looks the same. In `chartOf`, less than 10 points apart (15 would change dev's chart), the axis starts at least 10 points under the lower one, so the name does not reach the ticks, and each name shows its own dot |
| `numbers.tsx`, "The threshold is 1.00." | The same for both | Test: "The threshold is 1.00, picked on the dev split." |
| `/method`, Two splits | "No test result is published yet, so every number here is from the dev split and may flatter Tally." | Goes by itself when test is there |
| `/method`, The threshold | "The lowest score at which the approved dev receipts reach the target." | And: "It is not picked again on the test split." |
| `/method`, The freeze | "Every record of this run carries their setup hash" | "Every record carries their setup hash" |
| `/method`, Two baselines | "Where it is level with accept all, ..." | "Where it is level with accept all or above it, ..." |
| `/method`, the rules and near-duplicates | "from the dev run", "dev receipts" | Unchanged, still true |

**The look he approved does not change:** no new part, colour or motion. New to the eye: the line under the figures, and the command inside a panel that is closed at first.
On a phone the names 0.75 and 0.50 can touch when their dots are close; the table has the numbers. Left as it is.

## README (part 2)

`## Test result (100 receipts, read once after the freeze)` goes above the dev section. The form is fixed now; only braces are filled, from the command's output:

> `uv run python -m tally.score test runs/test-100.jsonl`
>
> Tally approved **{a} of 100** receipts with no human, at threshold 1.00, picked on dev and not changed. **{c} of those {a} ({x}%)** are fully correct: the 97% target is **{reached or missed}**. By the strict rule: {s} of {a} ({y}%).

Then dev's table with test's counts, and the curve as a table (threshold, approved, of those fully correct). "Reached" goes by the counts: 32/33 prints as 97.0% and misses. If missed, one more sentence: "On dev it was 62/63 (98.4%), so dev flattered it." No excuse beside it.
The failure types go in NOTES.

Also: the first lines get the headline; "The sealed test split is the real check, and it will be reported by both rules" becomes "The test split is the real check: above"; "used for tuning" stays; "and the dev result above" becomes "both results above", with
the test command and `--save` in the block, and that it downloads CORD's test file too (234 MB).

**Docs:** `DECISIONS.md` T18 (run from `main`, a cache per split, whole or not at all, repeats by photo, publish whatever comes), `ARCHITECTURE.md` (both files, the test run), `MODELS.md` (test cost), `GLOSSARY.md` (test split: read on {date}), NOTES (output, every failure by type, repeats),
docstrings of `run.py`, `score.py`, `freeze.py`, `INTERVIEW.md`.

## Order

**Part 1, on the branch**
1. Python and workflow with tests, then web. A commit after each green step.
2. If question 2 is yes: a scratch script reads only the `ground_truth` column of the four train files at the pinned revision and runs `cord._label` on each. Fix each shape that stops it, with a test. Dev's 100 labels must come out the same as before.
3. **Prove the secret.** Push the branch, then `gh workflow run eval.yml --ref ticket-11-test-run-headline -f split=dev -f limit=4`. dev-000 to 002 need two readers, dev-003 also the vote: all three models, about Rs 1, at most 4.
   Expected: green, 4 records, 9 calls in the artifact's `calls.jsonl` (the vote can differ, so 8 to 12) and **not 0**. A 401 or 402 is the secret: he sets it again. "Can't reach aicredits.in": `gh run rerun <id>`.
4. Code review, fixes. He sees the pages with fake reports, both outcomes. Merge to `main`: the live site still shows dev, and says so.
5. **Freeze.** Credit at least Rs 60 (Rs 285.69 on 25 Dec). CI green on `main`. Then write, commit alone with its test, push to `main`:
   `uv run python -c "from tally.freeze import FREEZE_MARKER, setup_hash; FREEZE_MARKER.write_text(setup_hash() + '\n', encoding='utf-8', newline='\n')"`

**The run**

6. `gh workflow run eval.yml --ref main -f split=test -f limit=100`. About 6 minutes. If it stops: the same command again. No change to code, prompt or scoring between two starts.
7. At once, before looking at any score: `gh run download <id> --name test-100-1 --dir $env:TEMP/test-run`. Copy `runs/test-100.jsonl` into `runs/`, `data/cache/calls.jsonl` to `runs/test-100-calls.jsonl` (artifacts go after 90 days, and the cost needs its source), and the answers (`<hash>.json` only, never `calls.jsonl`: the laptop has its own) into `data/cache/`. Check:
   `uv run python -c "import json; calls = [json.loads(line) for line in open('runs/test-100-calls.jsonl', encoding='utf-8')]; print(len(calls), len({c['request_hash'] for c in calls}), {c['finish_reason'] for c in calls}, 'Rs', round(sum(c['cost'] for c in calls), 2))"`
   The first two numbers must be equal. Commit and push both files to the branch, brought up to `main` first.

**Part 2, on the branch**

8. `uv run python -m tally.score test runs/test-100.jsonl`. Save the output in NOTES, read every failure against its photo (M4), **change nothing**.
9. Repeats inside test are in the output. Shared with dev, only to report:
   `uv run python -c "from tally.cord import load_split; from tally.duplicates import points_apart, same_items, same_total; dev, test = load_split('dev'), load_split('test'); [print(a.id, b.id, points_apart(a.image, b.image), 'of 256 points apart') for a in dev for b in test if same_total(a.label, b.label) and same_items(a.label, b.label)]"`
   76 or fewer means the same paper. All receipts stay in the count, the split is CORD's. If there are any, README and "Two splits" on `/method` say it in one sentence.
10. README and docs. Then the same score command with `--save` on Neon (the way is in `PROGRESS.md`). The live page may show dev from Vercel's cache for a moment longer: also true.
11. Merge at once. The deploy empties the cache. Check the live `/api/reports`, `/` and `/method`, close #11.

**Right at every moment:** until 10 the site says "dev, no test result yet", and that is so. The new words are live before the new row. Between 10 and 11 the site and the README can differ for some minutes, neither is wrong.

## When it goes wrong

| What | Do |
|---|---|
| A label the loader can't read | It stops before the first call, Rs 0. Fix `cord.py` with a test for that shape, say so in NOTES, start again. `cord.py` is outside the setup hash |
| The credit ends, or the provider is down | Answers are saved. Top up is his; then the same command |
| The runner itself is lost | That start's answers are gone, up to Rs 54, and the next start asks again. Say so in NOTES. Accepted: rare |
| An off-shape answer | Kept and sent to a person, as on dev. Never asked again |
| A bug in the scoring is found after the run | Stop and tell him. A fix is published together with the number before it |
| A wrong row in Neon | `--save` again replaces test's row only. Taking it away is a deletion: his ok |

## Choices

| Question | Chosen | Instead of, because |
|---|---|---|
| Two merges | Part 1, run, part 2 | One merge at the end: the marker and the words for a miss would be public only after the result |
| Prove the secret | 4 dev receipts with an empty cache | `/v1/credits` in the workflow: proves the key, not the three models, and the repo's logs are public |
| Guard for "once" | Whole split only, one file name | A lock file or a counter: the file of records is one already |
| Raw test answers | Artifact and laptop; records and call log in git | 200 more files in the repo: the records hold every reading |

**Stays out:** a dev and test comparison chart, error bars, a second test run, any change after the result.

**Risks:** 1. Small numbers: at 63 approved, two wrong ones miss the target (61/63 is 96.8%). A miss is likely enough to plan for, so the words are ready. 2. Dev's rules were loosened on dev (T12), so the strict count matters: it always stands beside. 3. Votes vary in price, Rs 0.21 to 3.23 each.
