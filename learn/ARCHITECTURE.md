# Architecture

Planned shape (21 Dec 2026). Updated every slice.

Built in slice 01 (#2): one reader scored on dev receipts.

```mermaid
flowchart LR
    HF["CORD v2 dev parquet<br/>(pinned revision)"] --> L["cord.load_split"]
    L -->|image| R["reader.read_receipt"]
    R --> G["llm.ask<br/>free list, cache, pacing, call log"]
    G -->|"cache miss"| P["Gemini, OpenAI-compatible endpoint"]
    L -->|label| S["scoring.mismatches"]
    R --> S
    S --> OUT["python -m tally.read"]
```

Planned whole:

```mermaid
flowchart LR
    IMG["Receipt image<br/>(CORD sample or upload)"] --> R1["Reader 1<br/>Gemini 3.8 Flash"]
    IMG --> R2["Reader 2<br/>Nemotron 3.5 Super VL"]
    R1 --> CONF["Confidence<br/>agreement + arithmetic checks"]
    R2 --> CONF
    CONF -->|"above threshold"| OK["Auto-approved"]
    CONF -->|"below"| Q["Review queue<br/>(fields lit up)"]
    R1 -.-> LLM["llm.py<br/>cache, pacing, $0 cap"]
    R2 -.-> LLM
```
