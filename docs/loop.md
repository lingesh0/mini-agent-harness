# The agent loop

```mermaid
flowchart TD
    T([Task]) --> SP[System prompt<br/>base rules + AGENTS.md]
    SP --> C{Context over<br/>COMPACT_AT tokens?}
    C -->|yes| CP[Compaction<br/>summarise the middle,<br/>keep task + last 4 messages]
    CP --> M
    C -->|no| M{{Model<br/>litellm, native tool calling}}
    M -->|no tool call| F([Final answer])
    M -->|tool call| PRE{Pre-tool hook<br/>allowlist + risky patterns}
    PRE -->|allow| SB[Sandbox<br/>path inside ./workspace]
    PRE -->|ask| H{Human<br/>y / n}
    H -->|y| SB
    H -->|n / --yes| BL[Blocked by policy<br/>reason sent to model]
    PRE -->|deny| BL
    SB --> TL[Tool<br/>read · write · list · run]
    TL --> POST{Post-tool hook<br/>files deleted<br/>without approval?}
    POST -->|no| R[Result back to model]
    POST -->|yes: restore| BL
    BL --> R
    R -->|step < 15| C
    R -->|step = 15| SL([Stopped: step limit])

    TR[(Tracer<br/>traces/run_id.jsonl)]
    M -. model_call .-> TR
    PRE -. hook .-> TR
    POST -. hook .-> TR
    CP -. compaction .-> TR
    TL -. tool_call / tool_result .-> TR
    F -. final .-> TR

    classDef io fill:#1f2937,stroke:#60a5fa,color:#fff;
    classDef guard fill:#7c2d12,stroke:#fb923c,color:#fff;
    classDef ctx fill:#064e3b,stroke:#34d399,color:#fff;
    classDef log fill:#312e81,stroke:#a78bfa,color:#fff;
    class T,F,SL io;
    class PRE,POST,H,BL,SB guard;
    class C,CP ctx;
    class TR log;
```

**Reason → act → observe**, with two guard layers and a context budget:

1. **Compaction**: before each model call, if the conversation is over `COMPACT_AT` tokens,
   the middle turns are replaced by one summary. The task and the last 4 messages are kept,
   and a tool call is never separated from its result.
2. **Pre-tool hook**: checks the text of the action. `run_command` must start with an
   allowlisted program. Deletions, installs, network calls, `git push/commit`, `python -c`
   and scripts that delete files ask the human. Dangerous commands are denied.
3. **Post-tool hook**: checks the effect. The workspace is snapshotted before each
   `run_command`, and any file deleted without approval is restored, which catches tricks
   like `getattr(os, 'un' + 'link')`.
4. Blocked actions go back to the model as text so it can adapt, and every step, hook
   decision and compaction is written to the trace.
