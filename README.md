# Tally

[![ci](https://github.com/ShreyasReddy77/tally/actions/workflows/ci.yml/badge.svg)](https://github.com/ShreyasReddy77/tally/actions/workflows/ci.yml)

**Tally reads expense receipts and approves one with no human only when it is sure. On 100 test receipts, read once, it
approved 70, and 61 of those (87.1%) were fully correct. The target was 97%, so it missed, and the site says so.**

**Try it:** https://tally-eight-flame.vercel.app (8 sample receipts, a review queue, and your own photo if you like; no sign-in)

**43-second launch video** (with voiceover, turn the sound on):

https://github.com/user-attachments/assets/8dd49dd8-c8a3-4770-aeb1-6d979cf1b11f

An expense desk checks every receipt by hand because it cannot tell which ones are safe to skip. An average accuracy does not
answer that. Tally measures the **straight-through rate** instead: the share it can approve alone, and how many of those are
right. The desk is **fictional**, the receipts are real and public ([CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2)).

## The result

| 100 test receipts, read once | Approved with no human | Of those fully correct | Wrong approvals |
|---|---|---|---|
| **Tally** | **70** | **61 (87.1%)** | **9** |
| Accept all: the same readings, no receipt sent to a person | 100 | 76 (76.0%) | 24 |

- **Dev looked better than the test.** On the 100 dev receipts, the ones used for tuning, it was 62 of 63 (98.4%).
- **The totals were right.** On 69 of the 70 approved receipts the total equals the label. The other label has no total, and the
  reading matches the photo. 8 of the 9 mistakes are in the items. Counted after the test, so it explains the 87.1% and does not
  replace it ([command and all 9 cases](NOTES.md), 25 Dec).
- **Two scoring rules were loosened** after the full dev run and before the test run. Without them the result is 57 of 70 (81.4%).
- Numbers: `uv run python -m tally.score test runs/test-100.jsonl`, from the saved run, with no model call.

The scoring rules, the curve and every baseline: [docs/METHOD.md](docs/METHOD.md).

## How it works

```mermaid
flowchart TD
    I["Receipt photo"] --> R["Two readers<br/>Gemini 3.5 Flash-Lite, Claude Haiku 5.5"]
    R --> C["Compare every field"]
    C -->|"they differ"| V["Gemini 3.8 Flash votes"] --> S["Check that the sums add up"]
    C -->|"they agree"| S
    S --> D{"Every field<br/>confident?"}
    D -->|yes| A["Approved"]
    D -->|no| Q["A person reviews it,<br/>doubtful fields lit up"] --> L["Audit log"]
```

A receipt goes to a person when the readers disagree, when a sum fails, or when it looks like one the visitor sent before.
The full diagram: [learn/ARCHITECTURE.md](learn/ARCHITECTURE.md).

![The review screen: the receipt photo with boxes on the doubtful lines, beside the fields to correct](docs/review.png)

**Built with** Python 3.12, FastAPI, SQLAlchemy and Postgres (Neon); Next.js and TypeScript; Vercel, GitHub Actions and Langfuse.

## Design decisions

The five that shape Tally. All of them, with what was given up: [learn/DECISIONS.md](learn/DECISIONS.md).

- **Two readers from different model families.** Their agreement and the receipt's own sums make the confidence, because the
  models give no probabilities. A third model votes only where they differ. (T2, T7, T9)
- **A freeze before the test.** A hash covers the model requests, the rules and the comparison. Any change to them fails a test
  and keeps the test split shut. The threshold came from dev by a written rule. (T11, T18)
- **The strict number stands beside the result.** Two scoring rules were loosened, so both counts are always printed. (T12)
- **Samples are saved results.** Opening one never calls a model, so the demo works when a provider is down and costs nothing. (T13)
- **The database settles uploads.** One transaction saves the photo and takes one of the day's 20 places, so two quick taps don't
  pay twice. A near-duplicate always goes to a person. (T16, T17)

## What didn't work

The full log: [NOTES.md](NOTES.md).

- **Agreement as confidence has a blind spot.** In all 9 wrong approvals both readers gave the same answer and the sums passed.
  In 4 Tally broke its own rule, in 2 it took the item code into the name, and in 3 the label differs from the print.
- **Dev was too kind.** 62 of 63 there, 61 of 70 on the test. The pilot before it was kinder still: 17 of 17.
- **The first dev run reached no threshold.** 59 of 63 (93.7%) by the strict rule. Loosening two rules fixed dev, not the test.
- **Why it stops at a miss.** Fixing it and scoring the same 100 receipts again would prove nothing: they are no longer unseen.
  A fair second try needs a new set of unseen receipts, which was outside this project's budget and time.
- **Free model tiers.** Outages and a limit of 20 requests a day stopped the pilot at 15 of 30 receipts. A small prepaid credit replaced them.
- **Finding a field on a tall photo.** Some boxes sat a line off. Putting the photo on a square canvas first helped.
- **Near-duplicates.** 4 of 48 altered copies were missed, 2 of them because one reading had extra items at Rp 0. The rule was not
  changed afterwards.

## Run it

The 8 samples and both results, from a local database. No model is called and no key is needed. You need
[uv](https://docs.astral.sh/uv/) and Node 24. The first time, 234 MB of CORD v2 is downloaded. In PowerShell, from the project folder:

```powershell
$env:DATABASE_URL = "sqlite:///data/tally.db"
uv run python -m tally.seed
uv run python -m tally.score dev runs/dev-100.jsonl --save
uv run python -m tally.score test runs/test-100.jsonl --save
uv run uvicorn tally.api:app --port 8000
```

Leave that window open: it is the API. In a second window, from the project folder:

```powershell
npm --prefix web ci
npm --prefix web run dev
```

Then open http://localhost:3000. What each page does, uploads and photo boxes (both call paid models): [docs/RUNNING.md](docs/RUNNING.md).

The checks CI runs on every push:

```powershell
uv run ruff check
uv run ruff format --check
uv run mypy src tests
uv run pytest -q
npm --prefix web test
npm --prefix web run build
```

## Where things are

| Folder or file | What is in it |
|---|---|
| `src/tally/` | The readers, the rules, the scoring and the API |
| `web/` | The site |
| `tests/` | Python tests; they never call a model |
| `runs/` | The saved runs behind every number here |
| `docs/` | [How it is measured](docs/METHOD.md), [running it in detail](docs/RUNNING.md) |
| `learn/` | [Decisions](learn/DECISIONS.md), [architecture](learn/ARCHITECTURE.md), [glossary](learn/GLOSSARY.md) and the plan of each step |
| [`SPEC.md`](SPEC.md) | What was to be built |
| [`MODELS.md`](MODELS.md) | Models, prices and measured cost: Rs 49.32 for the 100 test receipts |

## Data

Receipt photos: [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), converted to JPEG.

## Licence

The code is [MIT](LICENSE). The receipt photos are not mine: they keep the CC BY 4.0 licence above.
