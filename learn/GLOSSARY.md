# Glossary

Plain-English domain terms, each with a receipt example. Names and numbers in examples are made up to illustrate,
unless the example names a split or a receipt id (dev-021): those are from saved runs.

| Term | Meaning | Receipt example |
|---|---|---|
| **Receipt** | One CORD v2 image of a shop receipt, with its labelled fields. | A cafe receipt: 2 items, tax, total Rp 54,000. |
| **Field** | One value read from a receipt. | The total, the tax, one line item's price. |
| **Reader** | A model that reads a receipt image and returns its fields. | Flash-Lite reads the total as 54,000. |
| **Label** | CORD v2's own answer for a receipt's fields, which a reader is scored against. | The label says the total is 45,500. |
| **Line item** | One bought item on a receipt: its name, quantity and the price printed on its line. | EGG TART, 1, 13,000. |
| **Mismatch** | One scored field where the reader and the label differ. On tax, service charge and discount, 0 and blank do not differ. | total: read 45000, label 45500. |
| **Model gateway** | `llm.ask`, the one way in to every model: allowed list, cache, pacing, call log, traces. For an upload: no cache, no trace, 100 seconds in all. | A re-run of the same receipt is answered from the cache. |
| **Allowed list** | The models the gateway will call, each with its price checked; anything else is refused so a mistake can't pick an expensive one. | Gemini 3.1 Pro is refused. |
| **Fully correct** | Every scored field on a receipt matches the label. An item name one letter off (at the same price and quantity) and a blank quantity read as 1 still match (T12). | One wrong item price makes the receipt not fully correct. |
| **Wrong approval** | A receipt approved with no human that is not fully correct. | Test: 9 with Tally (70 approved, 61 fully correct), 24 if everything is approved. |
| **Strict rule** | The frozen comparison: names equal after normalising, quantities equal. Readers are compared by it, and the report prints the auto-approved count by it beside the result. | "BREAD" against the label "BRE/D": wrong by the strict rule, right by the scoring rules. |
| **Straight-through rate** | Share of receipts approved with no human, at the chosen threshold. | Test: 70 of 100 receipts auto-approved. |
| **Review queue** | Receipts not auto-approved, waiting for a person: to check the lit-up fields, or to compare a near-duplicate with the earlier receipt. | The readers disagree on the tax, so it waits for a person. |
| **Review** | One visitor's own copy of a receipt in the review queue: the fields as they last saved them, and their decision (approve, reject, or none after an undo). Made on the first save. | dev-021 with the discount cleared, approved. |
| **Sandbox** | Everything one visitor saved, named by a random value in the cookie `tally_visitor`. Nobody else sees it. | Two visitors open dev-021; one rejects it, for the other it still waits. |
| **Audit event** | One line of the audit log: the receipt, what the reviewer did (approve, reject, undo), every value they changed against what Tally read, and when. Only ever added. | approve dev-021: discount 34,363 to blank. |
| **Audit log** | One visitor's audit events, newest first, on `/review/audit`. | dev-021 undone, above dev-021 approved with the discount changed from 34,363 to blank. |
| **Image box** | Where a doubtful field is printed on the photo, as shares of its width and height. Found by a separate small model call; a hint for the reviewer that never changes a field or the outcome. | The line "TAX Rp20,446" on dev-021. |
| **Freeze** | The point where prompts and validation rules are fixed; the test split stays sealed (never loaded) until then. | After the freeze, changing the reader prompt needs his ok and a full re-run. |
| **Dev split / test split** | Receipts for tuning (CORD validation) vs receipts read once for the headline (CORD test, read on 25 Dec 2026). | The threshold 1.00 was picked on dev, then reported on test: 61 of 70 fully correct. |
| **Receipt check** | `check_receipt`, the one way in for the eval and the API: image in, verdict out. | Both readers read the tart at 13,000, the sums add up: auto-approve. |
| **Vote** | Gemini 3.8 Flash reads the receipt once when the readers disagree; on each disagreeing field the value two of three share wins. | Readers say total 31,900 and 31,000; Gemini 3.8 Flash says 31,900, so 31,900. |
| **Validation rules** | Label-free checks: item prices sum to the subtotal; subtotal + tax + service - discount = total; amounts not negative; a total is printed; every item has a price. | Items sum to 28,000 but the subtotal says 29,000: a failed sum. |
| **Confidence** | Per field, from a table: agree + sums pass 1.0; vote + sums pass 0.75; agree + a sum fails 0.5; vote + a sum fails 0.25; no majority or malformed 0. | The total was settled by the vote: 0.75. |
| **Doubtful field** | A field below full confidence, with its reasons: disagreement, failed sum, malformed. | tax: malformed (read as -2,900). |
| **Verdict** | What the receipt check returns: what each model read, the fields, confidence per field, doubtful fields, the outcome. | Outcome: review queue, because the total is doubtful. |
| **Receipt score** | A receipt's least confident field. | Five fields at 1.0 and the total at 0.75: score 0.75. |
| **Threshold** | The lowest receipt score that is auto-approved (1.0, picked on the full dev run). | A 0.75 receipt goes to the review queue. |
| **Curve** | Per threshold, how many receipts are auto-approved and how many of those are fully correct. | At 1.0: 8 approved, 8 fully correct; at 0.75: 15 approved, 14 fully correct. |
| **Baseline** | A setup the result is compared with: "accept all" (Tally's fields, all approved) and "one reader, no checks" (reader 1's fields, Flash-Lite, all approved). The second reader alone is counted beside them. | Accept all: 22 of 30 fully correct. |
| **Eval record** | One receipt's saved line in a run (`runs/*.jsonl`): its id and verdict. Every metric is computed from these. | `runs/dev-30.jsonl` holds 30 eval records. |
| **Sample receipt** | One of 8 dev receipts picked by eye that a visitor can open: its photo, its saved verdict, and the fields that verdict got wrong against the label. Seeded from a saved run, so showing it calls no model. | dev-021: a review-queue receipt with 5 doubtful fields. |
| **Upload** | A visitor's own receipt photo, read by the real readers. Only they see it, and it is deleted after 7 days. The same file sent again by the same visitor from the same browser is the same upload. | A photo of a cafe bill, opened as `up-3f9c1a7be204`, waiting in the review queue of the visitor who sent it. |
| **Near-duplicate** | An upload with the same total, the same items and a very similar photo as one the same visitor sent in the last 7 days. It names the earlier one and always goes to the review queue. The very same file is no near-duplicate: it is the same upload. | The cafe bill sent again, cropped and saved smaller: "same total, same items and a very similar photo as the one you sent before", beside the earlier photo. |
| **Altered copy** | A dev receipt's photo that `tally.measure_duplicates` turned, cropped, relit, shrank and saved again, to measure the near-duplicate check. Synthetic. | dev-022 turned a little, cropped and saved smaller. |
| **Daily cap** | At most 20 uploads a day for the whole site, by UTC date. Every reading that starts counts, also a failed one, unless surely nothing was paid. Sending the same file again does not. | The 21st photo of the day is refused; the samples stay open. |
| **Clean-up** | The nightly deletion of what is older than 7 days: uploads, audit events, and reviews with no audit event left. Readings that died half way go too. | An upload of 1 January is gone after the night of 8 January. |
| **Saved report** | One split's counts, target, threshold and command, put in the database by `tally.score --save` and served by the API. One per split, whole splits run with today's setup and threshold only. | dev: 100 receipts, 63 auto-approved, 62 of those fully correct. |
| **Different receipts** | The auto-approved receipts with the repeated ones counted once. Two with equal labels and similar photos count as the same receipt. | dev-027 and dev-044 are the same photo, so 63 auto-approved are 62 different ones. |
| **Failure type** | A mismatch counted by field and kind: "total wrong", "line_items missed", "line_items extra". | line_items missed: 4. |
| **Setup hash** | One hash over the three model requests (for one small fixed image), the field names, and the source of the receipt check, the validation rules, the comparison, the JPEG step and the verdict with its score. Every eval record carries it. | One word added to the reader prompt gives a different setup hash. |
| **Freeze marker** | `freeze.txt`, holding the setup hash the test split may be read with. No marker, or one for another setup: the split stays sealed. | The prompt changed after the freeze, so `test` is refused. |
| **Trace** | What Langfuse shows for one receipt: each model call's model, answer, tokens, latency and cost in Rupees, never the image. An answer from the cache is not traced, and an upload never is. | The readers disagreed, so the trace holds three calls. |
