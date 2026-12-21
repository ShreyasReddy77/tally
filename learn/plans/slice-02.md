# Slice 02 - Pilot gate on 30 dev receipts (#3)

**What:** `check_receipt(image) -> Verdict`: two readers, a third model's vote where they disagree, the validation
rules, a confidence per field, and auto-approve or review queue. A run command saves one record per receipt; a
score command turns the saved records into the pilot report. Then a written go or stop.
**Why:** this is the bet of the whole project. If two readers plus arithmetic can't pick out a cleaner set than
"accept all", the spec is revisited before anything else is built.

```mermaid
flowchart LR
    IMG["receipt image"] --> A["reader 1: gemini-3.8-flash"]
    IMG --> B["reader 2: nemotron-3.5-super-vl:free<br/>(was GLM, see Q1)"]
    A --> CMP{"agree?<br/>mismatches(a, b)"}
    B --> CMP
    CMP -->|"no"| V["vote: gemini-3.5-flash-lite<br/>reads once, breaks ties"]
    CMP --> RU["rules.py: sums, malformed"]
    V --> RU
    RU --> VD["Verdict: fields, confidence per field,<br/>doubtful fields + reason, outcome"]
    VD --> REC["runs/dev-30.jsonl<br/>python -m tally.run dev --limit 30"]
    REC --> SC["score_run(records, labels)<br/>python -m tally.score dev runs/dev-30.jsonl"]
```

| Part | Option | Good | Bad | Chosen? |
|---|---|---|---|---|
| Vote | Ask Flash-Lite per disagreeing field | Smallest answer | New prompt per field, more calls | |
| | Flash-Lite reads the whole receipt once (same prompt), used only on disagreeing fields | One call, one prompt, cached like the readers | Reads fields it isn't asked about | Yes |
| Line items | Each item its own field | Per-item highlights | Item matching across 3 readers | |
| | The item list is one field, compared as a multiset | Reuses `mismatches`; same receipt score | Review screen (#7) splits it per item | Yes (`shortcut:`) |
| Confidence | A formula (weights) | Smooth curve | Numbers with no meaning yet | |
| | A table of 5 levels (below) | Each level explainable | Curve has <= 5 points | Yes, until the pilot's failures |
| Pilot >10 min | Pull the Actions workflow forward from #4 | Follows T5 to the letter | Grows this slice | |
| | Same command re-run in <= 10 min chunks; the cache resumes it | No new code | Stop it by hand (Ctrl+C) | Yes |

Confidence per field: agree + sums pass **1.0**; 2-of-3 vote + sums pass **0.75**; agree + a sum fails **0.5**;
2-of-3 + a sum fails **0.25**; no majority or malformed **0**. Receipt score = its lowest field. Threshold 1.0 for now.
Rules: item prices sum to the subtotal (when printed); subtotal (or the items' sum) + tax + service - discount =
total; summary amounts not negative; a total is printed; every item has a price.

**Checks first (K2):** `test_agreeing_readers_with_sums_that_add_up_are_auto_approved` (and no vote call),
`test_disagreement_is_doubtful_and_the_vote_breaks_it`, `test_failed_sum_makes_its_fields_doubtful`,
`test_malformed_amount_is_doubtful`, `test_reader_answer_off_shape_sends_receipt_to_review`,
`test_score_run_gives_rate_curve_and_baselines`, `test_failures_counted_by_type`,
`test_run_refuses_to_overwrite_saved_records`. Real run: `tally.run dev --limit 30`, then `tally.score`, read
every failure (M4), go/stop in NOTES.md. `read.py` is deleted (the report covers it).

**Assumptions (K1):** 1. Boxes (#7), the prompt hash on records (#4, at the freeze) and retry on 503 (#4) wait.
2. Date is not read yet, so the date rule waits for #10. 3. "Accept all" = Tally's fields, all approved; "one
reader, no checks" = Gemini's fields, all approved. 4. Flash-Lite id `gemini-3.5-flash-lite` (models list, 21 Dec).

**Open questions (say if you disagree):**
- **Q1 (spec is wrong):** `z-ai/glm-5.3-flash:free` is not on OpenRouter today; GLM's only free model
  (`z-ai/glm-5.3:free`) is text-only. Free image models there: `nvidia/nemotron-3.5-super-vl:free` (structured
  output supported), Gemma 4 (Google, so it shares Gemini's blind spots). **Recommend Nemotron.**
- **Q2 (spec contradicts itself):** OpenRouter free = 50 req/day, but story 54 swaps any reader under 100/day for
  Flash-Lite (same family as Gemini). **Recommend keeping reader 2 at 50/day** (30 pilot calls fit one day, 100
  dev calls two) and rewording 54 to "if the eval can't finish within 3 days".
- **Q3:** "clearly cleaner" = at threshold 1.0, at least 5 receipts auto-approved and their fully-correct share is
  >= 10 points above "accept all". **Recommend this.**

**What the frameworks hide:** nothing new; `httpx.MockTransport` fakes all three models by the `model` in the body.
