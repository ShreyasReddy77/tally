# Architecture

Planned shape (21 Dec 2026, nothing built yet). Updated every slice.

```mermaid
flowchart LR
    IMG["Receipt image<br/>(CORD sample or upload)"] --> R1["Reader 1<br/>Gemini 3.8 Flash"]
    IMG --> R2["Reader 2<br/>GLM-5.3-Flash"]
    R1 --> CONF["Confidence<br/>agreement + arithmetic checks"]
    R2 --> CONF
    CONF -->|"above threshold"| OK["Auto-approved"]
    CONF -->|"below"| Q["Review queue<br/>(fields lit up)"]
    R1 -.-> LLM["llm.py<br/>cache, pacing, $0 cap"]
    R2 -.-> LLM
```
