"""Tools the agent can call, plus the JSON schemas the model sees."""
import json
import os
import re
import subprocess
from typing import Any, Callable

from sandbox import WORKSPACE, resolve_in_workspace

MAX_READ_CHARS = 20_000
MAX_OUTPUT_CHARS = 5_000
SECRET_ENV = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL", re.IGNORECASE)


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated: {len(text) - limit} more chars]"


def read_file(path: str) -> str:
    """Return the text of a workspace file (truncated to 20k chars)."""
    return _truncate(resolve_in_workspace(path).read_text(encoding="utf-8"), MAX_READ_CHARS)


def write_file(path: str, content: str) -> str:
    """Write (overwrite) a workspace file, creating parent folders."""
    target = resolve_in_workspace(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} chars to {path}"


def list_files(path: str = ".") -> str:
    """Return an indented tree of files under a workspace folder."""
    root = resolve_in_workspace(path)
    if not root.is_dir():
        raise NotADirectoryError(f"'{path}' is not a folder")
    lines = []
    for p in sorted(root.rglob("*")):
        if "__pycache__" in p.parts:
            continue
        depth = len(p.relative_to(root).parts) - 1
        size = "" if p.is_dir() else f"  ({p.stat().st_size} bytes)"
        lines.append("  " * depth + p.name + ("/" if p.is_dir() else "") + size)
    return "\n".join(lines) or "(empty)"


def run_command(command: str) -> str:
    """Run a shell command in the workspace and return exit code, stdout and stderr.

    Policy (what may run) lives in hooks.py. Here we only strip secrets from the environment
    so a command can't print the API keys that load_dotenv put into os.environ.
    """
    env = {k: v for k, v in os.environ.items() if not SECRET_ENV.search(k)}
    proc = subprocess.run(command, shell=True, cwd=WORKSPACE, timeout=20,
                          capture_output=True, text=True, env=env)
    return (f"exit_code: {proc.returncode}\n"
            f"stdout:\n{_truncate(proc.stdout, MAX_OUTPUT_CHARS)}\n"
            f"stderr:\n{_truncate(proc.stderr, MAX_OUTPUT_CHARS)}")


TOOLS: dict[str, Callable[..., str]] = {
    "read_file": read_file,
    "write_file": write_file,
    "list_files": list_files,
    "run_command": run_command,
}


def _schema(name: str, description: str, params: dict[str, str], required: list[str]) -> dict:
    return {"type": "function", "function": {
        "name": name,
        "description": description,
        "parameters": {
            "type": "object",
            "properties": {k: {"type": "string", "description": v} for k, v in params.items()},
            "required": required,
        },
    }}


TOOL_SCHEMAS = [
    _schema("read_file",
            "Read a UTF-8 text file from the workspace and return its contents. Output is cut "
            "at 20,000 characters with a note. Use this before editing a file or to inspect "
            "data. Paths are relative to the workspace; paths outside it are rejected.",
            {"path": "File path relative to the workspace, e.g. 'notes.txt' or 'src/app.py'."},
            ["path"]),
    _schema("write_file",
            "Create or fully overwrite a text file in the workspace with the given content. "
            "Parent folders are created automatically. There is no append or partial edit: "
            "to change a file, read it, then write the complete new version.",
            {"path": "File path relative to the workspace.",
             "content": "The complete file content to write."},
            ["path", "content"]),
    _schema("list_files",
            "List all files and folders under a workspace folder as an indented tree with "
            "file sizes. Use this first when you do not know which files exist.",
            {"path": "Folder relative to the workspace. Defaults to '.' (the workspace root)."},
            []),
    _schema("run_command",
            "Run one shell command (Windows cmd.exe) with the workspace as the working "
            "directory, e.g. 'python script.py'. Returns exit code, stdout and stderr, each cut "
            "at 5,000 characters. Times out after 20 seconds. Only allowlisted programs run "
            "freely (python, pytest, dir, type, echo, git status/diff); anything else, and "
            "any deletion, install, network call or `python -c`, needs human approval and "
            "may be blocked. Use it to run and verify code you wrote.",
            {"command": "The command line to run."},
            ["command"]),
]


def execute_tool(name: str, arguments: str) -> str:
    """Run a tool by name with JSON-encoded args. Errors are returned as text, never raised."""
    try:
        if name not in TOOLS:
            return f"ERROR: unknown tool '{name}'. Available: {', '.join(TOOLS)}"
        args: dict[str, Any] = json.loads(arguments or "{}")
        return TOOLS[name](**args)
    except Exception as e:  # the model sees the error and can recover
        return f"ERROR: {type(e).__name__}: {e}"
