"""Pretty-print a run: python view_trace.py [run_id|latest]"""
import json
import sys

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from tracer import TRACES_DIR

COLORS = {"task": "bold white", "model_call": "cyan", "tool_call": "yellow",
          "tool_result": "green", "error": "bold red", "final": "bold magenta",
          "compaction": "bold blue"}
HOOK_COLORS = {"allow": "dim", "ask": "yellow", "deny": "bold red"}


def load(run_id: str) -> list[dict]:
    """Load events for a run id, or the newest run for 'latest'."""
    if run_id == "latest":
        files = sorted(TRACES_DIR.glob("*.jsonl"))
        if not files:
            sys.exit("No traces yet. Run: python main.py --task tasks/01_summarise.md")
        path = files[-1]
    else:
        path = TRACES_DIR / f"{run_id}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def one_line(text: str, width: int = 300) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[: width - 1] + "…"


def detail(e: dict) -> str:
    t = e["type"]
    if t == "task":
        return f"[{e['model']}] {e['task']}"
    if t == "model_call":
        calls = e.get("tool_calls", 0)
        return f"→ {calls} tool call(s)" + (f"  {e['text']}" if e.get("text") else "") \
            if calls else f"answer: {e.get('text', '')}"
    if t == "tool_call":
        args = e["args"] if isinstance(e["args"], dict) else {"raw": e["args"]}
        shown = ", ".join(f"{k}={v!r}" for k, v in args.items())
        return f"{e['tool']}({shown})"
    if t == "tool_result":
        return ("✓ " if e.get("ok") else "✗ ") + e["result"]
    if t == "hook":
        if e["decision"] == "allow":
            return f"allow {e['tool']}"
        verdict = "approved" if e["approved"] else "BLOCKED"
        phase = "post-check " if e.get("phase") == "post" else ""
        return f"{phase}{e['decision']} → {verdict}: {e['tool']} ({e['reason']})"
    if t == "compaction":
        return (f"~{e['tokens_before']:,} → ~{e['tokens_after']:,} tokens, "
                f"{e['messages_before']} → {e['messages_after']} messages summarised")
    if t == "error":
        return e["error"]
    return f"{e['outcome']}: {e['answer']}"


def main() -> None:
    events = load(sys.argv[1] if len(sys.argv) > 1 else "latest")
    console = Console(width=110)
    table = Table(box=box.SIMPLE_HEAVY, header_style="bold", expand=True)
    table.add_column("Step", justify="right", width=4)
    table.add_column("Type", width=11)
    table.add_column("Detail", ratio=1, no_wrap=True, overflow="ellipsis")
    table.add_column("Tokens", justify="right", width=11)
    table.add_column("ms", justify="right", width=6)

    for e in events:
        style = HOOK_COLORS[e["decision"]] if e["type"] == "hook" else COLORS.get(e["type"], "")
        has_tokens = e["type"] in ("model_call", "compaction")
        tokens = f"{e['input_tokens']}/{e['output_tokens']}" if has_tokens else ""
        table.add_row(str(e["step"]), f"[{style}]{e['type']}[/]",
                      one_line(detail(e)), tokens, str(e.get("latency_ms", "")), style=None)

    task = next((e for e in events if e["type"] == "task"), {})
    final = next((e for e in events if e["type"] == "final"), None)
    if final:
        ok = final["outcome"] == "answered"
        summary = (
            f"[bold]Task[/]       {one_line(task.get('task', ''), 85)}\n"
            f"[bold]Model[/]      {task.get('model', '?')}\n"
            f"[bold]Steps[/]      {final['steps']}    [bold]Tool calls[/] {final['tool_calls']}    "
            f"[bold]Tokens[/] {final['input_tokens'] + final['output_tokens']:,} "
            f"({final['input_tokens']:,} in / {final['output_tokens']:,} out)    "
            f"[bold]Time[/] {final['seconds']}s\n"
            f"[bold]Hooks[/]      allow {final.get('allow', 0)} · ask {final.get('ask', 0)} · "
            f"deny {final.get('deny', 0)} · blocked {final.get('blocked', 0)}    "
            f"[bold]Compactions[/] {final.get('compactions', 0)}\n"
            f"[bold]Outcome[/]    [{'green' if ok else 'red'}]{final['outcome']}[/]")
    else:
        summary = "[yellow]Run did not finish (no final event).[/]"

    console.print(Panel(table, title=f"[bold]mini-agent-harness[/]  run {events[0]['run_id']}",
                        border_style="blue"))
    console.print(Panel(summary, title="Summary", border_style="magenta"))


if __name__ == "__main__":
    main()
