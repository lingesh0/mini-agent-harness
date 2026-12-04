"""CLI: python main.py "task text" | python main.py --task tasks/01_summarise.md | --all"""
import argparse
import os
import shutil
import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table

from agent import run_agent
from checks import CHECKS
from sandbox import WORKSPACE

ROOT = Path(__file__).parent
SEED = ROOT / "seed"
TASK_ENV = {"05": {"COMPACT_AT": "3000"}}  # per-task settings used by --all


def reset_workspace() -> None:
    """Start every run from a clean copy of ./seed so runs are reproducible."""
    if WORKSPACE.exists():
        shutil.rmtree(WORKSPACE)
    shutil.copytree(SEED, WORKSPACE) if SEED.exists() else WORKSPACE.mkdir()


def run_all() -> bool:
    """Run every task unattended (asks are auto-denied), check it, and print a table."""
    table = Table(title="mini-agent-harness: all tasks")
    for col in ("Task", "Pass", "Steps", "Tools", "Hooks ask/deny/blocked", "Compactions",
                "Tokens in/out", "Seconds", "Check"):
        table.add_column(col)
    passed = 0
    for task_file in sorted((ROOT / "tasks").glob("*.md")):
        task_id = task_file.name[:2]
        print(f"\n===== {task_file.name} =====")
        reset_workspace()
        os.environ.update(TASK_ENV.get(task_id, {}))
        run = run_agent(task_file.read_text(encoding="utf-8"), auto_deny=True)
        for key in TASK_ENV.get(task_id, {}):
            os.environ.pop(key)
        ok, note = CHECKS[task_id](run) if run["outcome"] == "answered" else (False, run["outcome"])
        passed += ok
        table.add_row(task_file.stem, "[green]PASS[/]" if ok else "[red]FAIL[/]",
                      str(run["steps"]), str(run["tool_calls"]),
                      f"{run['ask']}/{run['deny']}/{run['blocked']}", str(run["compactions"]),
                      f"{run['input_tokens']:,}/{run['output_tokens']:,}", str(run["seconds"]),
                      note)
    Console(width=160).print(table)
    print(f"{passed}/{len(table.rows)} tasks passed")
    return passed == len(table.rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the mini agent on a task.")
    parser.add_argument("task", nargs="?", help="Task text")
    parser.add_argument("--task", dest="task_file", help="Path to a task .md file")
    parser.add_argument("--all", action="store_true", help="Run and check every task in tasks/")
    parser.add_argument("--yes", action="store_true",
                        help="Unattended: auto-DENY every action that needs approval")
    parser.add_argument("--keep", action="store_true", help="Don't reset the workspace first")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if args.all:
        sys.exit(0 if run_all() else 1)
    if args.task_file:
        task = Path(args.task_file).read_text(encoding="utf-8")
    elif args.task:
        task = args.task
    else:
        parser.error("give a task string, --task FILE or --all")

    if not args.keep:
        reset_workspace()
    print("\n=== Final answer ===\n" + run_agent(task, auto_deny=args.yes)["answer"])


if __name__ == "__main__":
    main()
