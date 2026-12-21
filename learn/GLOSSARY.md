# Glossary

Plain-English domain terms, each with a receipt example. Names and numbers in examples are made up to illustrate;
real numbers come only from runs.

| Term | Meaning | Receipt example |
|---|---|---|
| **Receipt** | One CORD v2 image of a shop receipt, with its labelled fields. | A cafe receipt: 2 items, tax, total Rp 54,000. |
| **Field** | One value read from a receipt. | The total, the tax, one line item's price. |
| **Reader** | A model that reads a receipt image and returns its fields. | Gemini 3.8 Flash reads the total as 54,000. |
| **Label** | CORD v2's own answer for a receipt's fields, which a reader is scored against. | The label says the total is 45,500. |
| **Line item** | One bought item on a receipt: its name, quantity and the price printed on its line. | EGG TART, 1, 13,000. |
| **Mismatch** | One scored field where the reader and the label differ. | total: read 45000, label 45500. |
| **Model gateway** | `llm.ask`, the one way in to every model: free list, cache, pacing, call log. | A re-run of the same receipt is answered from the cache. |
| **Free list** | The models the gateway will call; anything else is refused so nothing can charge money. | Gemini 3.1 Pro is refused. |
| **Fully correct** | Every scored field on a receipt matches the label. | One wrong item price makes the receipt not fully correct. |
| **Straight-through rate** | Share of receipts approved with no human, at the chosen threshold. | 60 of 100 test receipts auto-approved. |
| **Review queue** | Receipts not auto-approved, waiting for a person to check the lit-up fields. | The readers disagree on the tax, so it waits for a person. |
| **Freeze** | The point where prompts and validation rules are fixed; the test split stays sealed (never loaded) until then. | After the freeze, changing the reader prompt needs his ok and a full re-run. |
| **Dev split / test split** | Receipts for tuning (CORD validation) vs receipts read once for the headline (CORD test). | The threshold is picked on dev, then reported on test. |
