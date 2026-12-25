# Tally
Reads expense receipts for a fictional company's claims desk and measures how many it can approve with no human. Work in progress.

Live: https://tally-eight-flame.vercel.app (8 sample receipts, no sign-in)

## How a receipt is scored

A receipt is **fully correct** when every field matches CORD v2's label. Two of these rules, marked *, were added
**after** the full dev run and before the test run:

- **Amounts** (subtotal, tax, service charge, discount, total) match by value, in whole Rupiah. Cents in a label round to
  the nearest Rupiah, and a discount counts as positive however it is printed.
- **A field with more than one number in its label** takes the first subtotal, and for every other field the last number
  that is not 0. A rate before the amount ("10% 4,818") is left out. An item without a name in its label has an empty name.
- **A printed 0 and a blank are the same** on tax, service charge and discount. On subtotal and total they are not.
- **Line items** match on name, quantity and price together. Their order does not matter, how often each appears does.
- **Names** match on letters and digits only: "S-Ovaltine 50%" and "s ovaltine 50" are the same.
- **\* A name one letter off** the label (one added, dropped or changed, never a digit) is the same item if the price
  and the quantity match. Some labels copy a damaged print: "BRE/D" where the readers say "BREAD".
- **\* A blank quantity** counts as 1.
- Merchant and date are not read: CORD v2 blurs them.

The **threshold** is the lowest receipt score at which at least 97% of the auto-approved dev receipts are fully correct.
The model requests, the validation rules and the strict comparison between the two readers were frozen before the full
dev run: every saved record carries their hash, and the test split opens only for the same hash. The two * rules touch
only the comparison with the label, so they change no reading and no approval.

## Dev result (100 receipts, used for tuning)

`uv run python -m tally.score dev runs/dev-100.jsonl`

| | Fully correct |
|---|---|
| Auto-approved at threshold 1.00: 63 of 100 receipts | **62/63 (98.4%)** |
| The same 63 by the strict rule, without the two * rules | 59/63 (93.7%), under the 97% target |
| Baseline: accept all | 83/100 |
| Baseline: one reader, no checks | 73/100 |
| The second reader alone, no checks | 83/100, level with accept all |

The two * rules were chosen after seeing these receipts, and without them no threshold reaches 97%. The margin is thin
too: one more wrong receipt among the 63 (61/63, 96.8%) would miss the target. The sealed test split is the real check,
and it will be reported by both rules.

## Run the sample receipts

8 dev receipts with their saved verdicts, and the dev result above, served from a database. No model is called and no key
is needed. The seed downloads CORD v2's dev file the first time; `--save` puts the report it prints in the
database. In PowerShell, from the project folder:

```powershell
$env:DATABASE_URL = "sqlite:///data/tally.db"
uv run python -m tally.seed
uv run python -m tally.score dev runs/dev-100.jsonl --save
uv run uvicorn tally.api:app --port 8000
```

Optional, and the one step that calls a model: find where the doubtful fields are printed on the photos of the 4 receipts in the
review queue. It needs `AICREDITS_API_KEY` in `.env` and costs about Rs 0.4 the first time; a second run is answered from the
cache. Without it everything works, with no boxes on the photos. Run it in the same window, before the last command:

```powershell
uv run --env-file .env python -m tally.boxes
```

Leave that window open: it is the API. The site needs Node 24. In a second window, from the project folder:

```powershell
npm --prefix web ci
npm --prefix web run dev
```

Then open http://localhost:3000. The first page shows the saved report: the straight-through rate, the curve and both
baselines. `/method` says how they were measured. Pick a receipt, and its saved reading prints line by line beside the
photo, and the fields Tally doubts are lit.

`/review` is the review queue: the 4 sample receipts Tally did not approve. Open one, and the photo zooms to the field you go to, if it
has a box. Correct fields, add or remove items, and the validation rules run again on every change. Then approve it, or hold
"Hold to reject" down; both can be undone. It all works by keyboard: Enter goes to the next lit field. Your copy is yours alone, kept by
a cookie for 7 days after your last save.

`/review/audit` is your audit log: everything you approved, rejected or undid, newest first, with the old and new value of each field you
changed. The old value is always what Tally read.

`/upload` takes a receipt photo of your own: a JPEG, PNG or WebP, at most 20 a day for the whole site. The browser makes a photo over 2 MB smaller before it is sent. Drop it or choose it, press "Read it", and the
receipt opens on the same page the samples have. Your uploads stand under the box for 7 days, in your browser only. This calls the real models and
costs money (on average Rs 0.42 a receipt over the 100 dev receipts, pilot included, `MODELS.md`), so the API then needs `AICREDITS_API_KEY`. In the same window, instead of the last command above:
`uv run --env-file .env uvicorn tally.api:app --port 8000`.

An upload with the same total, the same items and a very similar photo as one you sent before is a **near-duplicate**: it names the earlier one and goes
to the review queue, however sure Tally is of it. `uv run python -m tally.measure_duplicates` counts how well that works from the saved run, with no
model call: 44 of 48 altered copies flagged (recall 91.7%), and none of 51 pairs of different receipts with the same total (44 of 44 flags right).
The test is synthetic: Tally made the copies itself, and the pairs are easy. A second photo taken anew of the same paper is not measured.
With `--save` the counts go into the database, and `/method` shows them.

The API's own answers are at http://127.0.0.1:8000/api/samples,
`/api/samples/dev-021`, `/api/reports` and `/api/duplicates`.
Receipt photos: [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), converted to JPEG.
