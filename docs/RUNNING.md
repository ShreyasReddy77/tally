# Running Tally: the details

The quick start is in the [README](../README.md). It calls no model and needs no key. This page has the rest.

## What each page does

The first page, http://localhost:3000, shows the test result: the straight-through rate, the curve and both
baselines. `/method` shows both results and says how they were measured. Pick a receipt, and its saved reading prints line by line beside the
photo, and the fields Tally doubts are lit.

`/review` is the review queue: the 4 sample receipts Tally did not approve, and your own uploads that need a person. Open one, and the photo zooms to the field you go to, if it
has a box. Correct fields, add or remove items, and the validation rules run again on every change. Then approve it, or hold
"Hold to reject" down; both can be undone. It all works by keyboard: Enter goes to the next lit field. Your copy is yours alone, kept by
a cookie for 7 days after your last save.

`/review/audit` is your audit log: everything you approved, rejected or undid, newest first, with the old and new value of each field you
changed. The old value is always what Tally read.

`/upload` takes a receipt photo of your own: a JPEG, PNG or WebP, at most 20 a day for the whole site. The browser makes a photo over 2 MB smaller before it is sent. Drop it or choose it, press "Read it", and the
receipt opens on the same page the samples have. Your uploads stand under the box for 7 days, in your browser only. This calls the real models and
costs money (on average Rs 0.42 a receipt over the 100 dev receipts, pilot included, [`MODELS.md`](../MODELS.md)), so the API then needs `AICREDITS_API_KEY`. In the API's window, instead of the quick start's last command:
`uv run --env-file .env uvicorn tally.api:app --port 8000`.

## Boxes on the photos (optional)

This calls a model. It finds where the doubtful fields are printed on the photos of the 4 receipts in the
review queue. It needs `AICREDITS_API_KEY` in `.env` and costs about Rs 0.4 the first time; a second run is answered from the
cache. Without it everything works, with no boxes on the photos. Run it in the API's window, before the quick start's last command:

```powershell
uv run --env-file .env python -m tally.boxes
```

## The API

The API's own answers are at http://127.0.0.1:8000/api/samples,
`/api/samples/dev-021`, `/api/reports` and `/api/duplicates`. The last one is empty (404) until
`uv run python -m tally.measure_duplicates --save` has put its counts in the database; it calls no model.
