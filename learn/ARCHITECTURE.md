# Architecture

Planned shape (21 Dec 2026). Updated every slice.

Built in slice 02 (#3): the receipt check, saved runs and the report.

```mermaid
flowchart LR
    HF["CORD v2 dev parquet<br/>(pinned revision)"] --> L["cord.load_split"]
    L -->|image| C["check.check_receipt"]
    C --> R["reader.read_receipt<br/>Flash-Lite, Claude Haiku 5.5; Gemini 3.8 Flash votes on disagreement"]
    R --> G["llm.ask<br/>allowed list, cache, pacing, call log"]
    G -->|"cache miss"| P["aicredits.in<br/>OpenAI-compatible, prepaid"]
    C --> RU["rules.broken_rules"]
    C --> REC["uv run --env-file .env python -m tally.run dev --limit 30<br/>runs/dev-30.jsonl"]
    REC --> S["scoring.score_run"]
    L -->|label| S
    S --> OUT["uv run python -m tally.score dev runs/dev-30.jsonl"]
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
