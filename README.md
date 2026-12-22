# Tally
Reads expense receipts for a fictional company's claims desk and measures how many it can approve with no human. Work in progress.

## How a receipt is scored

Fixed before the first full dev run. A receipt is **fully correct** when every field matches CORD v2's label:

- **Amounts** (subtotal, tax, service charge, discount, total) match by value, in whole Rupiah. Cents in a label round to
  the nearest Rupiah, and a discount counts as positive however it is printed.
- **A printed 0 and a blank are the same** on tax, service charge and discount. On subtotal and total they are not.
- **Line items** match on name, quantity and price together. Their order does not matter, how often each appears does.
- **Names** match on letters and digits only: "S-Ovaltine 50%" and "s ovaltine 50" are the same.
- Merchant and date are not read: CORD v2 blurs them.

The **threshold** is the lowest receipt score at which at least 97% of the auto-approved dev receipts are fully correct.
The model requests, the validation rules and this comparison are frozen before that run: every saved record carries
their hash, and the test split opens only for the same hash.
