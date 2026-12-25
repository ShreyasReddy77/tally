# Architecture

Planned shape (21 Dec 2026). Updated every slice.

Built in slices 02 (#3) and 03 (#4): the receipt check, saved runs, the report, the freeze, traces and the eval workflow.
Slice 04 (#5) adds the sample receipts: seeded by hand from a saved run, served by an API that never calls a model,
and shown by a Next.js site. Slice 05 (#6) adds the saved report: the command that prints it also puts it in the database.
Slice 06 (#7) adds the review: each visitor's own copy of the queue, its audit events, and the image boxes, found by hand once.
Slice 07 (#8) adds the audit log: one more route, which reads those events, and its page.
Slice 08 (#9) adds uploads: the one route that calls a model, two tables of its own, and a clean-up every night.
Slice 09 (#10) adds near-duplicates: an upload is compared with the visitor's earlier ones, and one command measures how well that works.
Slice 10 (#11) reads the test split once: the same eval workflow, started from `main` after `freeze.txt`, and the same command saves its report.

```mermaid
flowchart LR
    HF["CORD v2 dev and test parquet<br/>(pinned revision)"] --> L["cord.load_split"]
    L -->|image| C["check.check_receipt"]
    C --> R["reader.read_receipt<br/>Flash-Lite, Claude Haiku 5.5; Gemini 3.8 Flash votes on disagreement"]
    R --> G["llm.ask<br/>allowed list, cache, pacing, call log"]
    G -->|"after the answer is saved"| T["tracing.trace_call<br/>Langfuse, no image"]
    G -->|"cache miss"| P["aicredits.in<br/>OpenAI-compatible, prepaid"]
    C --> RU["rules.broken_rules"]
    C --> M["matching.mismatches"]
    F["freeze.setup_hash<br/>requests, rules, comparison"] -->|"on every record"| REC
    F -->|"test split sealed without freeze.txt"| L
    C --> REC["uv run --env-file .env python -m tally.run dev --limit 30<br/>runs/dev-30.jsonl<br/>full dev run, and the test run once: .github/workflows/eval.yml<br/>runs/dev-100.jsonl, runs/test-100.jsonl"]
    REC --> S["scoring.score_run, pick_threshold"]
    M --> S
    L -->|label| S
    S --> OUT["uv run python -m tally.score dev runs/dev-100.jsonl<br/>uv run python -m tally.score test runs/test-100.jsonl"]
    S -->|"--save: the counts, one row per split"| DB
    REC --> SEED["uv run python -m tally.seed<br/>8 sample receipts, on the laptop"]
    L -->|"photo as JPEG, label"| SEED
    SEED --> DB[("storage.py<br/>Neon, or a SQLite file")]
    DB --> API["api.py<br/>GET /api/samples, /{id}, /{id}/image<br/>GET /api/reports, test first<br/>GET /api/duplicates"]
    DB -->|"photo, verdict"| BOX["uv run --env-file .env python -m tally.boxes<br/>doubtful fields of the review queue"]
    BOX -->|"photo on a square canvas"| G
    BOX -->|"boxes, one row per receipt"| DB
    DB <-->|"reviews, audit_events"| REV["api.py, never cached<br/>GET /api/review, /{id}, /audit<br/>POST /check, /{id}/decision, /{id}/undo"]
    RU -->|"while editing"| REV
    REV <-->|"cookie tally_visitor"| DESK["web/ (Next.js)<br/>/review the visitor's queue,<br/>/review/{id} photo with boxes, their copy, approve or reject,<br/>/review/audit what they decided"]
    API -->|"photo"| DESK
    VISITOR["web/ (Next.js)<br/>/upload a visitor's photo and their uploads,<br/>/receipt/up-..., /review/up-..."] -->|"POST /api/uploads, never cached"| UP["upload.read_upload<br/>upright JPEG, claim one of today's 20"]
    UP -->|"uploads, upload_days"| DB
    UP -->|"llm.for_a_visitor:<br/>no cache file, no trace, 100 s"| C
    DB -->|"GET /api/uploads, /{id}, /{id}/image<br/>only their own"| VISITOR
    DB -->|"their uploads"| REV
    DUP["duplicates.py<br/>same total, same items, similar photo"] -->|"near-duplicate: to a person"| UP
    DB -->|"their earlier uploads"| DUP
    DUP --> MD["uv run --env-file .env python -m tally.measure_duplicates<br/>48 altered copies, 51 same-total pairs<br/>runs/duplicates-48.jsonl"]
    MD -->|"the copies"| C
    MD -->|"--save: the counts"| DB
    CRON["Vercel cron, every night<br/>GET /api/cleanup"] -->|"deletes what is older than 7 days"| DB
    API --> WEB["web/ (Next.js)<br/>/ the result and the samples, /method how it was measured,<br/>/receipt/{id} the saved reading, played back"]
```

Planned whole:

```mermaid
flowchart LR
    IMG["Receipt image<br/>(CORD sample or upload)"] --> R1["Reader 1<br/>Gemini 3.5 Flash-Lite"]
    IMG --> R2["Reader 2<br/>Claude Haiku 5.5"]
    R1 --> CONF["Confidence<br/>agreement + arithmetic checks"]
    R2 --> CONF
    CONF -->|"above threshold"| OK["Auto-approved"]
    CONF -->|"below"| Q["Review queue<br/>(fields lit up)"]
    R1 -.-> LLM["llm.py<br/>cache, pacing, prepaid credit"]
    R2 -.-> LLM
```
