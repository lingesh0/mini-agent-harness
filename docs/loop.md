# The agent loop

```mermaid
flowchart TD
    T([Task]) --> SP[System prompt<br/>base rules + AGENTS.md]
    SP --> M{{Model<br/>litellm, native tool calling}}
    M -->|tool call| SB{Sandbox check<br/>path inside ./workspace?<br/>command not blocked?}
    SB -->|allowed| TL[Tool<br/>read_file · write_file<br/>list_files · run_command]
    SB -->|rejected| ER[Error text]
    TL --> R[Result appended<br/>as tool message]
    ER --> R
    R -->|step < 15| M
    R -->|step = 15| SL([Stopped: step limit])
    M -->|no tool call| F([Final answer])

    TR[(Tracer<br/>traces/run_id.jsonl)]
    M -. model_call .-> TR
    TL -. tool_call / tool_result .-> TR
    ER -. error .-> TR
    F -. final .-> TR
    SL -. final .-> TR

    classDef io fill:#1f2937,stroke:#60a5fa,color:#fff;
    classDef guard fill:#7c2d12,stroke:#fb923c,color:#fff;
    classDef log fill:#312e81,stroke:#a78bfa,color:#fff;
    class T,F,SL io;
    class SB,ER guard;
    class TR log;
```

**Reason → act → observe.** The model sees the task and the tool schemas. If it returns
tool calls, the harness checks each one against the sandbox, runs it, and appends the result.
Errors become text the model can read and recover from. The loop ends when the model replies
without a tool call, or after 15 steps. Every model call, tool call, result and error is
appended to a JSONL trace.
