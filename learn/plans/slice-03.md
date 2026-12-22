# Slice 03 - Full dev run in GitHub Actions (#4)

**What:** the 0-or-blank rule, then the freeze (a **setup hash** on every record), a trace of each model call in
Langfuse, a manual workflow that runs the 100 dev receipts and saves its cache, and a report that picks the threshold.
**Why:** 30 receipts said "go". 100 receipts, with the setup fixed first, give the threshold the test run will use.

```mermaid
flowchart LR
    GO["Run workflow (by hand, main)"] --> C["cache: last run's answers<br/>+ the 70 pilot answers"]
    C --> R["tally.run dev --limit 100"]
    R -->|"not in the cache"| L["llm.py -> aicredits.in"]
    L -->|"answer saved first, then"| T["tracing.py -> Langfuse"]
    R --> A["artifact: runs/dev-100.jsonl + data/cache"]
    A -->|"committed through a branch"| S["tally.score dev runs/dev-100.jsonl"]
    S --> TH["threshold.py (one line, by hand)"]
```

## Checks first (K2)

| Acceptance criterion | Check | Expected |
|---|---|---|
| 0 and blank are the same | `test_printed_zero_matches_blank_on_tax_service_and_discount`, `test_zero_and_blank_are_no_disagreement_so_no_vote` | Match; 0 against 500 is still wrong; total 0 against blank is still wrong; no vote call |
| Records carry the setup hash | `test_run_saves_the_setup_hash_on_every_record`, `test_a_changed_prompt_changes_the_setup_hash`, `test_setup_is_still_the_frozen_one` (pinned hash, so CI proves Linux = Windows on each push) | Pass on both |
| Runner guards | `test_run_requires_a_split` (new), the two existing refusals, `test_test_split_opens_only_with_a_marker_for_this_setup` | No marker, or a marker for another setup: "sealed until the freeze" |
| Resume with no repeat calls | `test_run_stopped_by_no_credit_resumes_without_repeat_calls` (fake answers 402 part way) | First run raises and saves no run file; the second finishes; no answered request is sent twice |
| Workflow, full dev run | Branch proof (step 7), then `gh workflow run eval.yml --ref main -f limit=100` | Green; artifact `dev-100` has 100 records, all with the pinned hash |
| Calls traced | `test_each_model_call_is_traced_without_the_image`, `test_failed_trace_neither_stops_nor_repeats_the_call`, `test_no_langfuse_keys_means_no_trace` | After the run: Langfuse observations = lines in the runner's `calls.jsonl` |
| Report | `test_threshold_is_the_lowest_score_with_97_percent_fully_correct`, `test_no_threshold_when_no_score_reaches_97_percent`; `uv run python -m tally.score dev runs/dev-30.jsonl` | On the pilot: threshold 1.0, straight-through 17/30 (57%), 17/17 right (0.75 gives 21/23 = 91%) |

## Trial results (22 Dec 2026, Rs 0 spent)

1. **Request hashes are identical on Windows and ubuntu-latest.** Actions run 51039805997 hashed all 100 dev
   receipts for all 3 models. Both lists of 300 lines have sha256 `f588e119...59ad60` (`cmp`: identical). Pillow
   13.0.0 with libjpeg-turbo 3.2.0 on both, pinned by `uv.lock`. So the 70 pilot answers can be reused as they are.
2. **The setup hash is identical too:** a prototype gave `175b92c9...45b0db4a` on Windows (Python 3.12.10), on Windows
   with CRLF files, and on the runner (3.12.16).
3. **The cache survives a time limit.** In the same run a step hit `timeout-minutes: 1`; the `if: always()` cache save
   and artifact upload after it still ran, and a second job restored the cache by key prefix.
4. **Langfuse works with one httpx POST.** Three cached pilot answers (one per model) sent as OTLP JSON to
   `/api/public/otel/v1/traces`: 200 in about 0.8 s, read back from `/api/public/v2/observations` (the first after about 10 s) with
   model, tokens, latency, answer, no input. The old `/api/public/ingestion` closed on 16 Nov 2026.
   Langfuse's own USD cost is not usable: none for Haiku, and its Gemini 3.8 Flash price is not ours. So we send
   the real `cost_inr` as metadata, and count hidden thinking as output (total - prompt tokens).
5. **0-or-blank on the pilot, replayed from the cache:** no verdict, vote or curve point changes (still 10 votes, 17/17
   approved right, 23/30 accept all). One failure goes away ("discount wrong" 2 -> 1, dev-029). No new calls needed.
6. **Time and cost**, from the pilot's 70 logged calls (Rs 16.17, 360 s end to end): the other 70 receipts take about
   4 minutes at 4 at once and **about Rs 38** (Rs 85 if each vote cost the pilot's highest, Rs 3.22). Credit now:
   Rs 122.57 (`/v1/credits`). Largest dev image as sent: 1.5 MiB, under the 5 MiB limit.

## Approach, in build order

1. `src/tally/matching.py` (new): `Mismatch`, `mismatches` and helpers move here from `scoring.py`, plus the 0-or-blank
   rule. `scoring.py`, `check.py` and tests import from it. The frozen comparison is now apart from the report.
2. `src/tally/threshold.py` (new): `THRESHOLD = 1.0`, moved out of `check.py`, which imports it. After the dev run this
   one line changes by hand, with the report command next to it.
3. `src/tally/freeze.py` (new): `setup_hash()` and `refuse_unless_frozen()` (below). `llm.py`: the request body becomes
   its own function, so the hash uses the real one. `cord.py`: `load_split("test")` calls `refuse_unless_frozen()`.
4. `src/tally/receipt.py`: `EvalRecord.setup_hash: str | None = None` (None only in the pilot's saved run, which must
   still score). `run.py` fills it in; `score.py` prints it.
5. `src/tally/tracing.py` (new, about 30 lines): `trace_call(...)`, called by `llm.py` **after** the answer is in the
   cache. No keys: returns at once. `httpx.HTTPError`: one line on stderr, the run goes on; that trace is lost, the
   call log still has its tokens. The trace id is the start of the image's sha256, so a receipt's calls sit together,
   and `score.py` prints it next to each wrong receipt (story 55). `conftest.py` clears the Langfuse keys and fakes it.
6. `src/tally/scoring.py`: `pick_threshold(curve)`; `score.py` prints threshold and straight-through rate for `dev`
   only. The line counted from the run's own verdicts stays: it is the one #11 reports on test.
7. `runs/dev-30-answers/` (70 files, 50 KB): the pilot's raw answers, copied into `data/cache/` by the workflow. Their
   content is already public in `runs/dev-30.jsonl`; with them anyone can replay the pilot without a key.
   `.github/workflows/eval.yml`: `workflow_dispatch` with `limit` (default 100); `concurrency` so two runs never pay
   twice; restore cache, copy pilot answers, run (30-minute step limit), then `if: always()` save the cache under a
   key with the run id, and upload the artifact. Keys only in the run step's `env`.
   **Branch proof:** a temporary `push` trigger with limit 31 (30 from the cache, dev-030 for real, about Rs 0.15 to
   3.50) proves secrets, cache and one trace. Then the trigger is removed.
8. `README.md`: the scoring rules, before the run. Docs: `DECISIONS.md` T11, `GLOSSARY.md` (setup hash, freeze marker,
   trace), `ARCHITECTURE.md`, `CODING_STANDARDS.md` T2 (what is hashed), `.env.example` comment.
9. Pin the setup hash in the test, merge to `main`, start the run from `main`. Download to a temp folder (not over the
   local `calls.jsonl`), commit `runs/dev-100.jsonl` on a branch, read every failure (M4), set `threshold.py`, write
   NOTES and README numbers.

**What is hashed:** (a) the three request bodies, built by `llm.py`, for one fixed 8x8 image: this covers model ids and
order, prompt, response schema, `max_tokens` and JPEG quality, and anything added to a request later; (b) `FIELD_NAMES`;
(c) the source text of `check.py` (vote, confidence table), `rules.py` and `matching.py`, read with `inspect.getsource`,
which turns CRLF into LF. Everything that can change an answer or a verdict is in; the threshold, the report, pacing,
retries and tracing are out. Cost: editing a comment in those three files changes the hash too.

**Freeze marker:** `freeze.txt` at the project root, holding the setup hash. The test split opens only if it equals
today's `setup_hash()`. #11 writes it, after the threshold is committed; #4 only builds and tests the check.

| Tracing | Good | Bad | Chosen? |
|---|---|---|---|
| Langfuse SDK | Recommended by its docs; batches | New dependency plus OpenTelemetry, background thread to flush | |
| One OTLP POST with httpx | No dependency, faked like the models | We own the field names; 0.8 s per call | Yes |

**Assumptions (K1):** 1. "Each model call" means a real call: answers from the cache are not traced, so the 30 pilot
receipts have no trace. 2. The threshold rule is applied as written, even if a higher score happens to be under 97%.
3. A full dev run is `--limit 100`; the run command does not change.

**Stays out:** the test file's name in `cord.py`, `freeze.txt` and the test run (#11); traces of visitor uploads (#9);
sending a lost trace again; a workflow input for the split.

**Risks:** a dev re-run (about Rs 54) and the test run (about Rs 54) do not both fit in the Rs 85 left after this run.
Splitting line items for the review screen (the `shortcut:` in `receipt.py`, #7) must happen outside `check.py` and
`FIELD_NAMES`, or the frozen hash changes. 402 "no credit" stops the run; start the same workflow again to resume.
