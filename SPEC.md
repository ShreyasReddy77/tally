# Tally spec

Canonical copy of the spec (made with `/to-spec`, 21 Dec 2026, from decisions T1-T3 / D65-D67). Its GitHub issue
(#1) carries the same text; edit here first, then update the issue.

## Problem Statement

An expense-claims desk at a company's Jakarta office checks every employee receipt by hand: it reads the line
items, the tax and the total, checks the sums and approves the claim. Most receipts are routine, but the desk
cannot tell which ones are safe to skip, so a person checks all of them. Tools that "read receipts with AI" say
how accurate they are on average, which does not answer the desk's real question: **which receipts can we approve
with no human, and how sure are we that those are right?** Free models no longer give probabilities, so a reader
cannot simply report its own confidence.

## Solution

Tally reads each receipt image with two different **readers** (model families), compares their answers field by
field, checks the receipt's own arithmetic (items add up to the subtotal; subtotal, tax, service and discount add
up to the total), and turns that into a confidence for every **field**. A receipt whose fields are all confident
above a threshold is auto-approved; every other receipt goes to the **review queue**, where a reviewer sees the
image with the doubtful fields lit up, fixes them and approves. Each change is saved in an audit log.

The threshold is chosen on the **dev split** (100 CORD v2 validation receipts) so that the auto-approved receipts
are at least 97% **fully correct**. The headline is the **straight-through rate** on the sealed **test split**
(100 CORD v2 test receipts), read once after the freeze, shown with the curve (straight-through rate against
accuracy of the auto-approved set) and two baselines: "accept all" and "one reader, no checks".

A live demo lets a visitor open sample receipts (served instantly from saved results) or upload their own (read
by the real models, under a daily cap), and use the review screen. Models run on a small prepaid credit (T9);
everything else is on free tiers.

## User Stories

### Claims-desk manager (the person the headline is for)

1. As a claims-desk manager, I want one number for the share of receipts Tally approves with no human, so that I
   know how much checking work it removes.
2. As a claims-desk manager, I want that number stated at a fixed accuracy (>= 97% of auto-approved receipts
   fully correct), so that I know the cost of trusting it.
3. As a claims-desk manager, I want to see the curve of straight-through rate against accuracy, so that I can
   choose a stricter or looser threshold for my own risk.
4. As a claims-desk manager, I want the result compared with "accept all" and "one reader, no checks", so that I
   can see what the second reader and the checks add.
5. As a claims-desk manager, I want the headline measured on receipts that were never used for tuning, so that
   the number is not flattering itself.
6. As a claims-desk manager, I want "fully correct" defined field by field in plain words, so that I know exactly
   what a mistake means.
7. As a claims-desk manager, I want to see how many receipts land in the review queue, so that I can staff the
   desk.
8. As a claims-desk manager, I want the weak spots stated (the shop name and date are blurred in the data, so
   Tally does not read them), so that I am not surprised later.

### Reviewer (the clerk working the review queue)

9. As a reviewer, I want a list of receipts waiting for review, so that I know what to work on.
10. As a reviewer, I want each receipt shown as its image next to the fields read from it, so that I can check
    them side by side.
11. As a reviewer, I want the doubtful fields lit up, so that I check those first instead of re-reading
    everything.
12. As a reviewer, I want the doubtful region of the image highlighted where a box was found, so that I can
    find the printed value fast.
13. As a reviewer, I want to see why a field is doubtful (the readers disagree, or the sums do not add up), so
    that I know what to look for.
14. As a reviewer, I want to correct any field, including line items, so that the claim matches the receipt.
15. As a reviewer, I want to add or remove a line item, so that I can fix an item a reader missed or invented.
16. As a reviewer, I want the arithmetic checks to re-run as I edit, so that I can see when the receipt adds up.
17. As a reviewer, I want to approve or reject a receipt, so that it leaves the queue.
18. As a reviewer, I want amounts shown as whole Rupiah with thousands separators, so that I read them as printed.
19. As a reviewer, I want my edits saved as soon as I approve, so that I don't lose work.
20. As a reviewer, I want to work the screen by keyboard alone, so that I can go fast.
21. As a reviewer, I want the review screen to work on a phone-sized screen (360 px), so that I can review away
    from a desk.

### Employee or visitor submitting a receipt

22. As an employee, I want to upload a photo of a receipt, so that I can make a claim.
23. As an employee, I want to see the fields Tally read and whether it was auto-approved or sent to review, so
    that I know what happens next.
24. As an employee, I want uploading the same image twice to give me the same result, not a second claim, so that
    a double tap does nothing harmful.
25. As an employee, I want a near-duplicate receipt (same total, same items, a very similar image) flagged, so
    that the same receipt is not claimed twice. A flagged receipt is never auto-approved: it goes to the review queue.
26. As an employee, I want a photo over 2 MB made smaller by my browser before it is sent, and a clear message when it is
    still over 2 MB or not an image, so that a phone photo just works and I know how to fix the rest.
27. As an employee, I want to be told before uploading that the image is sent to outside AI providers
    (an AI gateway, which passes it to Google and Anthropic; the page does not name the gateway), so that I don't upload anything private.
28. As an employee, I want my uploads visible only in my own browser's sandbox and deleted after 7 days, so that
    strangers never see them.
29. As an employee, I want a clear message when the day's upload cap is used up, so that I know to try sample
    receipts or come back tomorrow.

### Portfolio visitor (recruiter or engineer trying the demo)

30. As a portfolio visitor, I want to open sample receipts instantly, so that the demo works without waiting on a
    model.
31. As a portfolio visitor, I want to watch a receipt being "read", fields lighting up by confidence, so that I
    understand what Tally does in seconds.
32. As a portfolio visitor, I want the headline number, the curve and the baselines on the first page, so that I
    see the result without digging.
33. As a portfolio visitor, I want every number on the page to come from a saved run, so that I can trust it.
34. As a portfolio visitor, I want to try the review screen on a sample receipt, so that I see the human half of
    the system.
35. As a portfolio visitor, I want to see the audit log of edits and approvals, so that I see the system keeps a
    record.
36. As a portfolio visitor, I want a page that says how the number was measured (splits, scoring rules, the
    freeze, the baselines), so that I can judge the method.
37. As a portfolio visitor, I want the page to work in light and dark mode and with reduced motion, so that it is
    comfortable to use.
38. As a portfolio visitor, I want the data source and licence stated (CORD v2, CC BY 4.0), so that I know the
    receipts are real and used properly.

### Developer running the eval (him)

39. As the developer, I want a pilot on 30 dev receipts first, so that I find out in a day whether the idea works
    before building the rest.
40. As the developer, I want the pilot to say go or stop by a written rule (best reader >= 70% fully correct, and
    the auto-approved set clearly cleaner than "accept all"), so that I don't argue with myself.
41. As the developer, I want the pilot to read each model's real price and limits, so that MODELS.md has measured
    numbers, not guesses.
42. As the developer, I want every model call to go through one function that caches by request, paces calls and
    logs tokens and latency, so that re-runs cost nothing.
43. As the developer, I want that function to refuse any model not on the allowed list, so that a
    mistake can't pick an expensive one.
44. As the developer, I want to choose the split by a required argument, with the test split refused until the
    freeze, so that I can't leak it by accident.
45. As the developer, I want the prompts and validation rules frozen before the first full dev run, with their
    hash stored on every eval record, so that results are tied to one exact setup.
46. As the developer, I want a full run to resume from the cache after a stop, so that it just
    picks up where it left off.
47. As the developer, I want full runs to run in a GitHub Actions workflow (manual start),
    with the cache saved back, so that my laptop never runs more than about 10 minutes.
48. As the developer, I want eval records saved per receipt (what each reader read, the checks, the confidences,
    the verdict), so that every metric is computed from saved records.
49. As the developer, I want a scoring command that turns saved records into the report (fully correct, the
    straight-through rate, the curve and both baselines), so that every published number has a command next to it.
50. As the developer, I want the threshold picked on dev by a written rule, so that the test run only reports.
51. As the developer, I want existing results never overwritten, so that a measured run can't be lost.
52. As the developer, I want the raw failures listed by type with counts, so that I look before I fix.
53. As the developer, I want a third model (Gemini 3.8 Flash) to vote only on fields where the two readers
    disagree, so that ties are broken without doubling the calls.
54. As the developer, I want all models paid from one prepaid credit with no card behind it, so that the eval can't be
    blocked by free-tier limits and can't spend more than was put in (T9).
55. As the developer, I want each model call traced in Langfuse, so that I can read what a reader did on a bad
    receipt.
56. As the developer, I want the near-duplicate check measured on about 50 altered CORD pairs and 50 same-total
    non-duplicates, said plainly to be synthetic, so that the duplicate claim has a number behind it.

## Implementation Decisions

**Modules (deep, each with a small interface):**

- **Model gateway (the llm module).** One function takes a model name, a prompt and an image, and returns the
  model's structured answer. Behind it: a cache keyed by a hash of the request, pacing to the provider's
  limit, a log of tokens, cost and latency, Langfuse tracing, and an allowed list (the call is refused for any model not
  on it). Provider: aicredits.in, for Gemini 3.5 Flash-Lite (reader 1), Claude Haiku 5.5
  (reader 2) and Gemini 3.8 Flash (vote), T9. Nothing else calls a provider SDK. This is the only edge tests fake.
- **Receipt check.** `check_receipt(image) -> verdict` is the main way in, shared by the eval and the API. It asks
  both readers, normalises their answers, compares them field by field, asks Gemini 3.8 Flash on disagreeing fields,
  runs the validation rules, and returns the verdict: the fields read, a confidence per field, the doubtful
  fields with their reason (disagreement, failed sum, malformed), and auto-approve or review queue at the current
  threshold.
- **Image boxes.** A separate small call after the verdict finds where the doubtful fields are printed. It never
  changes the verdict, so it is outside the freeze. For the sample receipts only: an upload gets no boxes. Gemini 3.5 Flash-Lite is tried first.
- **Validation rules.** Line items (each line's printed price) sum to the subtotal; subtotal + tax + service - discount
  = total; amounts are whole positive Rupiah. Part of the frozen setup.
- **Eval runner.** Takes a split (required), runs `check_receipt` over its receipts, saves one record per receipt
  and resumes from the cache. Refuses the test split until a freeze marker exists, and refuses to overwrite a
  saved run.
- **Scoring.** `score_run(records, labels, repeated) -> report`: fully correct per receipt, the straight-through rate at the
  threshold, the curve, both baselines, and failures counted by type. `repeated` names the receipts that are in the split
  more than once. Pure: saved records in, report out.
- **Dataset loader.** Loads CORD v2 dev and test with their labels into Tally's receipt shape. Downloaded data is
  kept out of git.
- **API (FastAPI, a Python function on Vercel).** Endpoints for sample receipts (from saved results), upload,
  receipt detail, review queue, review edit, approve/reject and undo, the audit log and the report. Uploads are checked
  at the edge (<= 2 MB, images only; the page makes a larger photo smaller first), deduplicated by content hash (idempotent), checked for near-duplicates
  (same total + same items + a close image hash, against the visitor's own uploads of the last 7 days; same items means the same prices, and names at least 60% alike;
  one that is flagged goes to the review queue), kept in a per-visitor cookie sandbox, deleted after 7 days, and
  limited by a daily upload cap. The sandbox also holds the visitor's own copy of the sample review queue and the
  audit log, so one visitor's edits never show for another.
- **Storage.** Neon Postgres in production, through one storage module; tests use SQLite in a temp folder
  (`shortcut:` a Postgres-only bug can slip past tests, except the races that `tests/test_postgres.py` runs on a real
  Postgres in CI; add the next one there if it appears). Tables: receipts,
  verdicts, reports (one per split, what `/api/reports` serves), boxes (where a doubtful field is printed), review edits, audit events,
  uploads (a visitor's own photo and verdict, apart from the public samples), upload days (how many of the day's cap are used), near-duplicates (an upload and the earlier one it
  repeats), duplicate reports (the measured near-duplicate check, what `/api/duplicates` serves).
- **Clean-up.** Once a night Vercel's cron job calls `/api/cleanup`: uploads older than 7 days go with their audit events and reviews, and so do
  audit events older than 7 days and reviews with none left. It never touches samples, their boxes or reports. An upload past its
  7 days is not shown, also before the clean-up has run. A reading that died half way goes the same night.
- **Front end (Next.js on Vercel).** Pages: home (headline, curve, baselines, samples), receipt (the image being
  "read", fields lit by confidence), review queue and review screen, audit log, upload, method page. A sample receipt's page
  also shows how the reading compares with CORD's label (decided 22 Dec 2026). Design references are chosen in the
  design ticket.

**Data shapes and rules:**

- Every shape that crosses a boundary (model answer, verdict, eval record, API body) is a pydantic model; closed
  sets (verdict outcome, doubt reason, split) are `Literal`s or enums.
- Money is whole Rupiah as `int`, never `float`.
- Scored fields: each line item (name, quantity, price), subtotal, tax, service charge, discount and total.
  Numbers match by value; on tax, service charge and discount a printed 0 and a blank are the same. Text matches
  after normalising (case, spaces, punctuation); line items match as a multiset. Against the label only, an item name
  one letter off (added, dropped or changed, never a digit) counts as the same when the price and the quantity
  match, and a blank quantity counts as 1; two readers are still compared strictly. This was changed after the full
  dev run and before the test run (T12), so the strict count is always reported beside the result. How a label with
  several numbers in one field is read was settled in the same window and changes no dev count. A receipt is fully
  correct when every scored field matches. Merchant and date are not read: CORD blurs them. The exact rules go in the
  README.
- Field confidence comes from reader agreement, the validation rules and well-formedness. The receipt's score is
  its least confident field. The threshold is the lowest score at which the auto-approved dev receipts are
  >= 97% fully correct. The exact way they combine is settled from the pilot's failures and then frozen.
- Each eval record stores the hash of the prompts and validation rules it ran with.

**Runs and cost (T3, T9):**

- Pilot: 30 dev receipts, run on the laptop or in Actions. It decides go or stop and records the real prices
  and limits in MODELS.md.
- Then one full dev run (calibrate the threshold), at most one dev re-run, and one test run after the freeze, all
  in a GitHub Actions eval workflow (manual trigger, keys from repo secrets, cache saved back).
  The prepaid credit is the hard stop; MODELS.md has the measured cost per receipt.
- Live uploads spend the same credit, under the daily cap.

## Testing Decisions

- **A good test** checks behaviour you can see from outside a seam, is named after that behaviour (one per
  acceptance criterion), never touches the network or spends quota, and writes only to a temp folder. Our own
  functions are never mocked; only the model provider is faked.
- **Seam 1: `check_receipt`.** The provider is faked just under the gateway, with canned reader answers. Cases:
  the readers agree and the sums add up (auto-approve); they disagree on a field (doubtful, with that reason; a
  Gemini 3.8 Flash vote); a sum fails (doubtful); malformed amounts. The gateway's own behaviour
  (cache hit means no provider call, a model off the allowed list is refused, pacing) is tested at the same seam.
- **Seam 2: `score_run`.** Hand-made records and labels: the fully-correct rules (numeric match, normalised text,
  line-item multiset), the straight-through rate at a threshold, the curve's points, both baselines, failure
  counts.
- **Seam 3: HTTP API** through FastAPI's test client, with SQLite in a temp folder and the provider faked: upload
  limits (size, type), idempotent re-upload, near-duplicate flag, sandbox isolation between two visitors,
  7-day expiry (clock faked), daily cap, review edit + approve writes the audit log.
- **Eval runner** guards (split required, test refused before the freeze, no overwrite, resume from cache) are
  tested through the runner's entry point with the provider faked.
- **UI** has no component tests; each UI change is checked by eye in a browser at desktop and 360 px, light and
  dark (F5).
- **Real runs** (V6): every prompt change gets one small real run whose output is read before it is called done.

## Out of Scope

- Email intake, message queues or dead-letter queues, multi-tenant accounts, login.
- Learning from reviewer corrections (corrections are saved and audited, never fed back).
- Invoices and claim forms.
- Reading or scoring merchant and date (CORD blurs them).
- OCR models, local models, PyTorch, Docker hosting.
- A Gemini Pro tie-breaker, card-billed or auto-renewing model plans, extra accounts to multiply free quotas.
- An unlimited live demo; a custom domain.
- Currencies other than Rupiah.

## Further Notes

- Ship target ~2 Jan 2027. If late, cut upload-your-own first, then the audit page. Never cut the eval, the
  review screen or the learning steps.
- The pilot is the first ticket and a real gate: if it says stop, this spec is revisited before more is built.
- Terms to add to `learn/GLOSSARY.md` when they enter the code (L2): verdict, doubtful field, threshold, curve,
  baseline, freeze, audit log, sandbox, near-duplicate.
- aicredits.in keeps request content for 7 days and passes it to the model's provider; the upload page says so without naming it.
- Every number on the site and in the README comes from a saved run plus the command that produced it.
