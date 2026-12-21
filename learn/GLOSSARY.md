# Glossary

Plain-English domain terms, each with a receipt example. Names and numbers in examples are made up to illustrate;
real numbers come only from runs.

| Term | Meaning | Receipt example |
|---|---|---|
| **Receipt** | One CORD v2 image of a shop receipt, with its labelled fields. | A cafe receipt: 2 items, tax, total Rp 54,000. |
| **Field** | One value read from a receipt. | The total, the tax, one line item's price. |
| **Reader** | A model that reads a receipt image and returns its fields. | Gemini 3.8 Flash reads the total as 54,000. |
| **Fully correct** | Every scored field on a receipt matches the label. | One wrong item price makes the receipt not fully correct. |
| **Straight-through rate** | Share of receipts approved with no human, at the chosen threshold. | 60 of 100 test receipts auto-approved. |
| **Review queue** | Receipts not auto-approved, waiting for a person to check the lit-up fields. | The readers disagree on the tax, so it waits for a person. |
| **Dev split / test split** | Receipts for tuning (CORD validation) vs receipts read once for the headline (CORD test). | The threshold is picked on dev, then reported on test. |
