# Study guide: Tally

One page to revise before interviews. Numbers: `runs/test-100.jsonl` and `runs/dev-100.jsonl` (commands in the README), `NOTES.md`.

## 30-second pitch

"An expense desk checks every receipt by hand because it can't tell which ones are safe to skip. Tally reads each receipt with two AI models,
checks the sums, and approves only when everything agrees. On 100 real receipts it had never seen, it approved 70 with no human, and 87% of
those were fully correct. My target was 97%, so it missed, and I publish that. All nine mistakes were cases where both models agreed on the same
wrong answer."

## The problem

"95% accurate" does not say which receipts can be skipped. The desk needs a share it can approve, at a known error rate. The desk is fictional, the
receipts are real (CORD v2).

## Architecture

```mermaid
flowchart LR
    I["receipt photo"] --> R["2 readers<br/>Flash-Lite, Haiku 5.5"] --> C["compare fields,<br/>check the sums"]
    C -->|"they differ"| V["3.8 Flash votes"] --> D
    C --> D{"confidence<br/>1.00?"}
    D -->|yes| A["auto-approved"]
    D -->|no| Q["review queue"] --> L["audit log"]
```

Every model call goes through `llm.py`. FastAPI and Next.js on Vercel, Postgres on Neon.

## Five decisions

1. **Two model families (T2, T9):** no probabilities from the models, so agreement and sums stand in for them.
2. **Freeze, then one test run (T11, T18):** a hash of the prompt and rules; the test split stays shut without it.
3. **Strict number beside the result (T12):** two rules were loosened after dev, so both are shown.
4. **Samples are saved, uploads are private and capped (T13, T16):** the demo costs nothing, uploads at most 20 a day.
5. **Near-duplicates need three signs (T17):** same total, same items, similar photo; always sent to a person.

## The real numbers

| | Dev (tuning) | Test (read once) |
|---|---|---|
| Approved with no human | 63/100 | **70/100** |
| Of those fully correct | 62/63 (98.4%) | **61/70 (87.1%)**, target 97% missed |
| By the strict rule | 59/63 (93.7%) | 57/70 (81.4%) |
| Accept all | 83/100 | 76/100 |
| One reader, no checks | 73/100 | 66/100 |
| Second reader alone | 83/100 | 79/100 |

Wrong approvals on test: 9 with Tally, 24 if everything is approved. Test run: Rs 49.32, about 71% of it votes. Near-duplicates: 44 of 48
altered copies flagged, 0 of 51 same-total pairs (synthetic, easy pairs).
The total was right on 69 of the 70 approved, and the other label has no total: 8 of the 9 mistakes are in the items. Counted after
the test, so say it as an explanation, never as the result.

## Three things that did not work

1. Two readers that make the same mistake are not caught: all 9 wrong approvals had confidence 1.00.
2. Dev flattered the result: 98.4% there, 87.1% on test.
3. Free model tiers stalled the pilot at 15 of 30, so a prepaid credit replaced them.

## Ten questions most likely asked

1. What did you find, in one sentence?
2. Why did dev say 98.4% and test 87.1%?
3. Why does agreement between two models fail as confidence?
4. Why not fix the prompt and run the test again?
5. Isn't loosening the scoring rules cheating?
6. The second reader alone got 79 of 100. What does the rest of Tally add?
7. What exactly is frozen, and how is it enforced?
8. How do you stop double payment and double claims?
9. How is a visitor's receipt kept private?
10. What would you change before a real desk used it?
