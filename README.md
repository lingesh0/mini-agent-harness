# mini-agent-harness

A from-scratch AI agent harness in ~340 lines of Python, with **no agent framework**
(no LangChain, CrewAI, smolagents or LlamaIndex). `litellm` is used only as a thin client so
the same loop runs on Gemini, Claude, GPT or a local Ollama model.

It does the four things every agent harness has to do:

| Piece | File | What it does |
|---|---|---|
| **Loop** | `agent.py` | reason → act (tool call) → observe, until a plain answer or 15 steps |
| **Tools** | `tools.py` | `read_file`, `write_file`, `list_files`, `run_command`, via native tool calling |
| **Safety** | `sandbox.py` | every path must resolve inside `./workspace`; destructive commands refused |
| **Context** | `context.py` + `AGENTS.md` | project rules loaded into the system prompt on every run |
| **Observability** | `tracer.py` + `view_trace.py` | every step logged to `traces/<run_id>.jsonl`, viewable as a table |

## How the loop works

```mermaid
flowchart TD
    T([Task]) --> SP[System prompt<br/>base rules + AGENTS.md]
    SP --> M{{Model}}
    M -->|tool call| SB{Sandbox check}
    SB -->|allowed| TL[Tool]
    SB -->|rejected| ER[Error text]
    TL --> R[Result back to model]
    ER --> R
    R -->|step < 15| M
    R -->|step = 15| SL([Stopped: step limit])
    M -->|no tool call| F([Final answer])
    TR[(Tracer: JSONL)]
    M -.-> TR
    TL -.-> TR
    F -.-> TR
```

The full diagram is in [docs/loop.md](docs/loop.md).

Design choices worth knowing:
- **Native tool calling only.** Tool calls come back as structured JSON from the provider;
  nothing is parsed out of free text.
- **Errors are observations.** A failing tool returns `ERROR: ...` text to the model instead
  of crashing the harness, so the agent can read it and recover.
- **Overload retries.** 429/503 responses are retried with exponential backoff (2–16 s).
- **Reproducible runs.** `main.py` copies `seed/` into a fresh `workspace/` before each run.

## Setup (Windows / PowerShell)

```powershell
git clone <your-repo-url>; cd mini-agent-harness
uv sync
copy .env.example .env    # then set MODEL and your API key in .env
uv run python tests/test_sandbox.py
uv run python main.py --task tasks/01_summarise.md
```

## Usage

```powershell
uv run python main.py "List the files in the workspace and describe each one"
uv run python main.py --task tasks/02_csv_stats.md
uv run python main.py --task tasks/03_fix_script.md
uv run python view_trace.py latest          # or a specific run id
```

## Results

Model: `gemini/gemini-3.5-flash-lite`. Every task passed on its first run. All numbers come
from the trace files.

| Task | Result | Steps | Tool calls | Tokens (in / out) | Time |
|---|---|---|---|---|---|
| 01 Summarise notes into 5 bullets | ✅ pass | 6 | 5 | 9,630 / 986 | 51.9 s |
| 02 CSV totals per region (writes + runs a script) | ✅ pass | 6 | 5 | 11,072 / 800 | 43.3 s |
| 03 Fix a script with 2 bugs | ✅ pass | 7 | 6 | 10,213 / 513 | 50.9 s |

Task 2's totals were checked against an independent calculation and match exactly. Task 3's
fixed script prints `ALL CHECKS PASSED`.

## Project layout

```
agent.py  tools.py  sandbox.py  context.py  tracer.py  view_trace.py  main.py
AGENTS.md            rules for the agent
tasks/               the 3 sample tasks
seed/                sample files copied into workspace/ before each run
tests/               sandbox tests
docs/loop.md         mermaid diagram of the loop
```

## Roadmap
- Day 6: move the command guard into proper pre/post tool hooks (`hooks.py`).
