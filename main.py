"""CLI: python main.py "task text"  |  python main.py --task tasks/01_summarise.md"""
import argparse
import shutil
import sys
from pathlib import Path

from agent import run_agent
from sandbox import WORKSPACE

SEED = Path(__file__).parent / "seed"


def reset_workspace() -> None:
    """Start every run from a clean copy of ./seed so runs are reproducible."""
    if WORKSPACE.exists():
        shutil.rmtree(WORKSPACE)
    shutil.copytree(SEED, WORKSPACE) if SEED.exists() else WORKSPACE.mkdir()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the mini agent on a task.")
    parser.add_argument("task", nargs="?", help="Task text")
    parser.add_argument("--task", dest="task_file", help="Path to a task .md file")
    parser.add_argument("--keep", action="store_true", help="Don't reset the workspace first")
    args = parser.parse_args()

    if args.task_file:
        task = Path(args.task_file).read_text(encoding="utf-8")
    elif args.task:
        task = args.task
    else:
        parser.error("give a task string or --task FILE")

    if not args.keep:
        reset_workspace()
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n=== Final answer ===\n" + run_agent(task))


if __name__ == "__main__":
    main()
