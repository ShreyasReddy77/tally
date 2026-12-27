# Tally

The hero portfolio project: a fictional company's expense-claims desk (Jakarta office, Rupiah) reads employee
receipts from CORD v2 (real public data, CC BY 4.0) and measures the straight-through rate: the share it can
approve with no human at >= 97% fully correct. The rest go to a review screen with the doubtful fields lit up.

## Hard rules

1. Models run on prepaid aicredits.in credit only (T9): no card, no auto top-up. Everything else stays Rs 0. Ask before
   any new cost or top-up.
2. Real numbers only: every number comes from a saved run and the command that produced it.
3. The test split stays sealed until the freeze (CODING_STANDARDS T1-T2).
4. No feature outside `SPEC.md`. If the spec looks wrong, say so and wait.
5. No laptop run over ~10 minutes; long runs go to GitHub Actions (T5).
6. Update `PROGRESS.md` after every finished step, before replying.

## Map

| File | What's in it | Read when | Don't load unless |
|---|---|---|---|
| `PROGRESS.md` | Where the work is, open questions, next step (private, gitignored) | `resume`, every session start | - |
| `SPEC.md` | What to build (his `/to-spec`; GitHub issue #1 mirrors it) | Planning or building any ticket | - |
| `CODING_STANDARDS.md` | How code is written and proven; Tally rules in section T | Before writing or reviewing code | - |
| `MODELS.md` | Models, prices, limits, measured numbers | Touching `llm.py` or any model call | Not touching models |
| `web/` | The site (Next.js). Tokens: `app/globals.css`; what prints: `lib/reading.ts`. Checks: `npx biome ci`, `npm test`, `npm run build` | Any UI work | Not touching the UI |
| `SETUP.md` | Steps only he does: keys, accounts, repo | He is setting something up | Building code |
| `NOTES.md` | Running log: what was tried, what did not work | Writing up results, "what didn't work" | Routine coding |
| `learn/DECISIONS.md` | Tally decisions T1.. (short forms of portfolio D65-D67) | Making or explaining a choice | - |
| `learn/GLOSSARY.md` | Domain terms with receipt examples | Naming anything (L1) | - |
| `learn/ARCHITECTURE.md` | One Mermaid diagram of the system | Ticket plans, adding a part | Small fixes |
| `learn/plans/` | Saved slice plans | Writing the next plan | Otherwise |
| `learn/LEARNING.md` | His quiz answers and corrections | `drill` | Building |
| `INTERVIEW.md` | Likely interview questions (questions only) | Ship gate, `drill` | Building |
| `learn/STUDY-GUIDE.md` | One page to revise before interviews | `drill` | Building |
| `docs/METHOD.md` | Scoring rules, both full results, the near-duplicate check | Touching a number or a scoring rule | - |
| `docs/RUNNING.md` | What each page does, uploads and photo boxes on the laptop | Running Tally locally | - |
| `C:\My-Portfolio\CLAUDE.md` | Portfolio-wide rules: learning loop, ship gate, data ethics, schedule | Slice steps, ship gate | Routine coding |
| `C:\My-Portfolio\DECISIONS.md` D65-D67 | Full grill decisions for Tally | A short form in `learn/DECISIONS.md` is unclear | Otherwise |

## Agent skills

### Issue tracker

GitHub Issues on `ShreyasReddy77/tally`, via `gh`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context, living in `learn/GLOSSARY.md` and `learn/DECISIONS.md` (no root `GLOSSARY.md` or `docs/adr/`). See `docs/agents/domain.md`.
