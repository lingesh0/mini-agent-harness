"""Builds the system prompt: short base instructions + the full text of AGENTS.md."""
from pathlib import Path

AGENTS_MD = Path(__file__).parent / "AGENTS.md"

BASE_PROMPT = """You are a careful coding agent working in a sandboxed workspace folder.
You act only through the provided tools: read_file, write_file, list_files, run_command.
Think about what you need, call one or more tools, look at the results, and repeat.
When the task is complete, reply with your final answer and no tool calls."""


def build_system_prompt() -> str:
    """Return the base prompt plus AGENTS.md, re-read from disk on every call."""
    rules = AGENTS_MD.read_text(encoding="utf-8") if AGENTS_MD.exists() else "(no AGENTS.md found)"
    return f"{BASE_PROMPT}\n\n# Project rules (from AGENTS.md)\n\n{rules}"
