# Slice 01 - One reader reads dev receipts and gets scored (#2)

**What:** the thinnest path through the eval. One command reads a few dev receipts with Gemini 3.8 Flash and
prints how many it read fully correct, with each receipt's field mismatches.
**Why:** every later ticket (pilot, full run, the site) stands on these four parts: the loader, the model gateway,
the reader prompt and the scoring. Building them thin first shows where real receipts break them before more is
built on top.

```mermaid
flowchart LR
    HF["CORD v2 validation parquet<br/>(pinned revision, data/cord/)"] --> L["cord.load_split('dev')<br/>image + label as Receipt"]
    L --> R["reader.read_receipt(model, image)"]
    R --> G["llm.ask(...)<br/>free list, cache, pacing, log"]
    G -->|"cache miss"| P["Gemini (OpenAI-compatible endpoint)"]
    G -->|"cache hit"| C["data/cache/&lt;hash&gt;.json"]
    R --> S["scoring.mismatches(read, label)"]
    L --> S
    S --> OUT["uv run python -m tally.read dev --limit 5<br/>3/5 fully correct + mismatches"]
```

| Part | Option | Good | Bad | Chosen? |
|---|---|---|---|---|
| Load CORD | `datasets` library | One line | Pulls pandas, fsspec, many deps | |
| | Download one pinned parquet (httpx) + read with `pyarrow` | Two deps, exact file and revision pinned, test split never downloaded | ~10 lines of download code | Yes |
| Call models | Each provider's own SDK (`google-genai`, `openai`) | Native features | Two SDKs, two code paths | |
| | `httpx` to the OpenAI-compatible chat endpoint (Gemini and OpenRouter both have one) | One code path; GLM in #3 adds a URL, not code | Lose Gemini-only extras (fine until boxes in #7) | Yes |
| Answer shape | Ask for JSON in the prompt, parse | Works everywhere | Malformed JSON | |
| | Pass the pydantic `Receipt` schema as `response_format` | Model is held to the shape; pydantic validates | Some free models ignore it (check in #3) | Yes |
| Cache | SQLite table | One file | Binary file in Actions cache, hard to read | |
| | One JSON file per request hash in `data/cache/` | Readable, diffable, easy to save back in Actions | Many small files | Yes |

**Checks first (K2), one test per acceptance line:**
- `test_rerun_makes_no_provider_call` (provider faked: 2nd run, 0 calls)
- `test_model_off_free_list_is_refused`
- `test_loader_requires_split_and_gives_int_rupiah` (tiny hand-made parquet in `tmp_path`)
- `test_numbers_match_by_value`, `test_text_matches_after_normalising`, `test_line_items_match_as_multiset`
- Real run (V6): `uv run python -m tally.read dev --limit 5`, output read and noted in NOTES.md.

**Assumptions (K1), say if any is wrong:**
1. CORD's `menu.price` is the line's printed price (usually quantity x unit price); we score it as printed.
2. Sub-items (`menu.sub`, e.g. "extra cheese") are not scored in this slice; the pilot's failures decide.
3. A field missing from the label is `None`; the reader must also say `None` to match.
4. The exact Gemini 3.8 Flash model id is read from the models list with his key during the build.
5. This slice prints only; saved eval records arrive with the runner in #4. Langfuse also waits for #4.

**What the frameworks hide:** `pyarrow` hides the parquet file format; `pydantic` hides type checking of the
model's JSON; `httpx` hides HTTP. Cache, pacing, retry and the free list are our own code in `llm.py`.
