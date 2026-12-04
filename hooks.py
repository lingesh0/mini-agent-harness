"""Hooks: decide allow / ask / deny before every tool call, and ask the human when needed.

Two layers:
- pre_tool_use reads the *text* of the action (allowlist + risky patterns). Fast, explainable,
  but text can be obfuscated (e.g. getattr(os, 'un' + 'link')).
- post_tool_use checks the *effect*: it diffs the workspace against a snapshot taken before
  run_command and restores any file deleted without human approval.
"""
import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Literal, NamedTuple

from sandbox import WORKSPACE, SandboxError, resolve_in_workspace


class Decision(NamedTuple):
    action: Literal["allow", "ask", "deny"]
    reason: str


ALLOWED_COMMANDS = {"python", "pytest", "dir", "ls", "type", "cat", "echo", "git status", "git diff"}
MAX_SILENT_OVERWRITE = 5_000  # bytes; overwriting a bigger file needs approval

DENY = [(r"\bshutdown\b|\bformat\s+[a-z]:|\breg\s+delete\b|\bbcdedit\b", "can damage the machine")]
ASK = [  # always ask, even when the command itself is allowlisted
    (r"\b(del|erase|rd|rmdir|rm|remove-item|ri)\b", "deletes files"),
    (r"\bpip3?\s+install\b|\buv\s+(add|pip)\b", "installs packages"),
    (r"\b(curl|wget|invoke-webrequest|iwr|invoke-restmethod|irm|ftp|scp)\b|https?://",
     "makes network calls"),
    (r"\bgit\s+(push|commit)\b", "changes git history or a remote"),
    (r"\bpython\s+-c\b", "runs inline Python (python -c) that can't be reviewed as a file"),
    (r"\.\.|\b[a-z]:[\\/]|\\\\", "touches paths outside the workspace"),
    (r"(?<![0-9&])>", "redirects output into a file (can overwrite files)"),
]
SCRIPT_ASK = [  # checked inside a .py file before `python file.py` runs it
    (r"os\.(remove|unlink|rmdir|removedirs)|shutil\.(rmtree|move)|\.unlink\(|\.rmdir\(",
     "the script deletes files"),
    (r"\b(subprocess|os\.system|os\.popen)\b", "the script runs shell commands"),
    (r"\b(requests|urllib|httpx|socket)\b", "the script makes network calls"),
    (r"os\.environ|getenv", "the script reads environment variables"),
    (r"\b(getattr|exec|eval|__import__|importlib)\b", "the script uses dynamic code"),
]


def _matches(rules: list[tuple[str, str]], text: str) -> list[str]:
    return [reason for pattern, reason in rules if re.search(pattern, text, re.IGNORECASE)]


def check_command(command: str) -> Decision:
    """Allowlist every chained segment, then look for risky patterns in the command and script."""
    if reasons := _matches(DENY, command):
        return Decision("deny", "; ".join(reasons))
    reasons = []
    unquoted = re.sub(r'"[^"]*"|\'[^\']*\'', '""', command)  # don't split inside quotes
    for segment in filter(None, (s.strip() for s in re.split(r"&&|\|\||[&|;\n]", unquoted))):
        words = segment.lower().split()
        head = " ".join(words[:2]) if words[0] == "git" else words[0]
        if head not in ALLOWED_COMMANDS:
            reasons.append(f"'{head}' is not on the allowlist")
    reasons += _matches(ASK, command)
    for script in re.findall(r"\bpython\s+([\w./\\-]+\.py)", command, re.IGNORECASE):
        try:
            source = resolve_in_workspace(script).read_text(encoding="utf-8")
        except (OSError, SandboxError):
            continue  # missing script: the command itself will just fail
        reasons += _matches(SCRIPT_ASK, source)
    return Decision("ask", "; ".join(dict.fromkeys(reasons))) if reasons else Decision("allow", "")


def pre_tool_use(tool: str, args: dict[str, Any] | str) -> Decision:
    """Policy check that runs before every tool call."""
    if not isinstance(args, dict):
        return Decision("allow", "")  # bad JSON: the tool itself reports the error
    if tool == "run_command":
        return check_command(str(args.get("command", "")))
    if tool == "write_file":
        try:
            target = resolve_in_workspace(str(args.get("path", "")))
        except SandboxError:
            return Decision("allow", "")  # the sandbox rejects it with a clear error
        if not target.is_file():
            return Decision("allow", "")
        old, new = target.stat().st_size, len(str(args.get("content", "")).encode("utf-8"))
        if old > MAX_SILENT_OVERWRITE:
            return Decision("ask", f"overwrites {args['path']} "
                                   f"({old:,} bytes > {MAX_SILENT_OVERWRITE:,})")
        if new < old / 2:  # emptying a file is deleting it by another name
            return Decision("ask", f"shrinks {args['path']} from {old:,} to {new:,} bytes "
                                   "(erases most of its content)")
    return Decision("allow", "")


def snapshot_workspace() -> Path:
    """Copy the workspace to a temp folder before a command runs (it is small)."""
    snap = Path(tempfile.mkdtemp(prefix="ws_snapshot_")) / "ws"
    shutil.copytree(WORKSPACE, snap, ignore=shutil.ignore_patterns("__pycache__"))
    return snap


def post_tool_use(snapshot: Path, human_approved: bool) -> Decision:
    """Restore files the command deleted, unless a human approved this command."""
    deleted = [p.relative_to(snapshot) for p in snapshot.rglob("*")
               if p.is_file() and not (WORKSPACE / p.relative_to(snapshot)).exists()]
    if deleted and not human_approved:
        for rel in deleted:
            (WORKSPACE / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(snapshot / rel, WORKSPACE / rel)
    shutil.rmtree(snapshot.parent, ignore_errors=True)
    if deleted and not human_approved:
        names = ", ".join(str(r) for r in deleted)
        return Decision("deny", f"the command deleted files without approval ({names}); "
                                "they were restored")
    return Decision("allow", "")


def ask_human(tool: str, args: Any, reason: str, auto_deny: bool) -> bool:
    """Show the pending action and wait for y/n. With auto_deny (--yes), every ask is denied."""
    shown = json.dumps(args, ensure_ascii=False)
    print(f"\n\033[33m[approval needed]\033[0m {tool} {shown[:300]}\n  reason: {reason}")
    if auto_deny:
        print("  -> denied automatically (--yes: unattended run)")
        return False
    try:
        return input("  Allow? [y/N] ").strip().lower() in {"y", "yes"}
    except EOFError:  # no terminal attached: treat as no
        return False
