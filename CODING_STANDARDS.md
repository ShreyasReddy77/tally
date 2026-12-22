# Coding standards (Tally)

How code is written and **proven**. Code review checks diffs against this file; cite rules by ID
("breaks V3"). **Hard** rules are violations; *(judgement)* rules are argued, not enforced. The project's
`CLAUDE.md` wins on conflict. A project may add its own section below these (portfolio projects copy this
file into the repo as `CODING_STANDARDS.md` and add one). Sources: Matt Pocock (deep modules, seams, one
domain language), Lauren Tan (verification first, repeated corrections become checks), Karpathy (think
first, small diffs, read raw data, baselines).

## K. Before writing code (hard)

- **K1.** State assumptions. If a ticket reads two ways, name both and ask. If a simpler way exists, say so first.
- **K2.** Turn the ticket into checks first: test names or commands with expected output. "Make it work" is not a goal.
- **K3.** Surgical changes: touch only what the ticket needs. Remove orphans you created; point out other dead code, don't delete it.
- **K4.** Small diffs: one concern, reviewable in one sitting. If it grows, split the ticket.

## V. Done means proven (hard)

- **V1.** One test per acceptance criterion, named after the behaviour, so the test list reads like the ticket.
- **V2.** Test through the public seams, not the insides. Fake only the edge (model provider, clock, network, external services); never mock our own functions. Tests never touch the network or spend quota.
- **V3.** Every bug fix comes with a test that failed before the fix.
- **V4.** Before every commit, lint, format check, type check and tests all pass (for Python: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src tests`, `uv run pytest -q`).
- **V5.** Run every command you write down (README, SETUP, NOTES, docstrings, plans). A documented command that fails is a bug.
- **V6.** A change to a prompt, tool description or agent flow gets one small real run, and its output or trace is read before calling it done.
- **V7.** Every published number comes from a query or command written next to it, never from counting by eye.
- **V8.** Measured data is never destroyed by accident: code refuses to overwrite existing results; tests write to `tmp_path`; dropping data needs the user's approval.

## M. Measuring models (hard, when the project measures one)

- **M1.** The test set is sealed: building and tuning use practice data only. Code that picks data takes the split as a required argument.
- **M2.** Baselines first. Every setup in a comparison gets the same model, data and prompts; change one thing at a time.
- **M3.** Metrics come from saved records only, never from live state or scraped logs.
- **M4.** Look before you fix: read the raw failures, name each failure type with a count, then change something.

## D. Design

- **D1.** *(judgement)* Deep modules: a small interface with a lot behind it. New behaviour goes behind an existing way in, or a new module whose docstring says in one sentence what it hides.
- **D2.** One way in: every model call goes through one function in `llm.py`; nothing calls a provider SDK directly.
- **D3.** *(judgement)* Use frameworks, don't wrap them. Each plan says in one line what the framework hides.
- **D4.** *(judgement)* Make the wrong state impossible: data crossing a boundary is a pydantic model; a closed set is a `Literal` or enum, never a bare `str`.
- **D5.** Errors: code raises; catch only the exact errors you handle; never catch and carry on silently. Agent tools return errors as text to the model instead of raising.
- **D6.** No speculative code: no option, flag, parameter or abstraction without a spec story or a second real use.
- **D7.** Limits and magic numbers are named constants in the module that owns them.

## L. One domain language (hard)

- **L1.** Names in code, tests, UI and docs use the project glossary's terms exactly; no invented synonyms.
- **L2.** A new concept enters the glossary the same day it enters the code.

## R. Readable enough to explain in an interview

- **R1.** (hard) Every function has type hints; a docstring when the name doesn't say what and why.
- **R2.** (hard) Comments say *why*, never *what*. A known limit uses exactly `shortcut: <the limit>, <when to upgrade>`.
- **R3.** *(judgement)* Plain over clever: one obvious path top to bottom. Dense comprehensions, positional `row[7]` or metaprogramming need a reason.
- **R4.** *(judgement)* Names reveal the thing; no one-letter names outside a short loop.

## F. Front end (hard, when the project has a UI)

- **F1.** The design brief is the UI spec: colours only through its tokens, never raw hex in components.
- **F2.** Every number shown comes from data; no hard-coded or placeholder metrics.
- **F3.** TypeScript strict, no `any`; API responses typed at the edge.
- **F4.** Accessible: works by keyboard, respects `prefers-reduced-motion`, usable at 360 px.
- **F5.** A UI change is done only after it is seen working in a browser at desktop and 360 px, light and dark.
- **F6.** Every view that loads data has four states: loading, empty, error with a retry, success.

## S. Slop: rejected on sight (hard)

- Dead, commented-out or unused code, imports, parameters or files.
- `TODO` without a ticket number (`TODO(#7)`); debug `print`/`console.log` left in; unexplained reformatting.
- Defensive checks for impossible cases inside trusted code. Validate at boundaries only.
- A new dependency for what a few lines or the standard library already do.
- Tests that cannot fail, test a private helper's internals, or repeat another test.
- Prompt edits that pile on CAPITALS or "IMPORTANT" instead of fixing the cause.
- Docs that restate the code; invented numbers; "production-grade", "scalable", "robust", "seamless", "blazing", "enterprise".
- Copying a pattern that breaks a rule here because it already exists. Fix the original instead.

## W. Windows and files (hard)

- Every command works in Windows PowerShell (Python via `uv run ...`).
- Every text read/write names `encoding="utf-8"`; text files use LF (`.gitattributes`: `* text=auto eol=lf`).
- Paths are `pathlib.Path` anchored to the project folder, never the current directory.
- Every SQLite connection is closed (`with closing(...)`): Windows locks open files.
- Secrets live in `.env`, which is gitignored; `.env.example` lists the names.

## O. What a finished ticket hands back (hard)

1. **What changed:** one line per file.
2. **Proof:** the last lines of lint, type check and tests, plus each real-run or browser check.
3. **Numbers:** each new number with the query that produced it (V7).
4. **Shortcuts:** each new `shortcut:` comment.
5. **Not checked:** what was not verified, and any risk.

## C. Turn corrections into checks

Prose is the weakest layer. When the same review finding appears **twice**, make it a test, a type, a
lint rule or a design that makes the mistake impossible, and list it in the project's checks table.
Tools already enforce: ruff (unused/sorted imports, `print` = T20, blind `except` = BLE, format) for S
and D5; mypy strict for R1 and D4; pytest for V1-V3. Python defaults: ruff line-length 120,
`extend-select = ["I","B","UP","T20","BLE"]`, mypy `strict = true`, pytest `testpaths = ["tests"]`.

## T. Tally only (hard; from portfolio decisions D65-D67)

- **T1.** Splits: `dev` = CORD v2 validation (100), `test` = CORD v2 test (100). Tuning and the pilot use `dev`
  only; `test` is read once, after the freeze (M1).
- **T2.** Freeze: prompts and validation rules are frozen before the first full dev run. Each eval record stores
  the setup hash (`freeze.py`): the request bodies from `llm.py` for one small fixed image, `FIELD_NAMES`, and the
  source of `check.py`, `rules.py`, `matching.py`, `llm._as_jpeg` and the `Verdict` class, comments included.
  `test_setup_is_still_the_frozen_one` pins it; a change after the freeze needs his ok, since it costs a full re-run
  (prepaid credit, MODELS.md).
- **T3.** Money amounts are whole Rupiah (`int`), never `float`.
- **T4.** Prepaid credit only: `llm.py` refuses any model not on its allowed list; a model is added only after its price
  is checked and written in `MODELS.md`.
- **T5.** Laptop runs stop at about 10 minutes; anything longer runs in the GitHub Actions eval workflow, resuming
  from the cache.
- **T6.** Uploads are checked at the API edge (2 MB or less, images only), deduplicated by content hash, private
  to the visitor's sandbox, and deleted after 7 days.
