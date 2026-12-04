"""Hook policy tests. Run: uv run pytest"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from hooks import MAX_SILENT_OVERWRITE, pre_tool_use  # noqa: E402
from sandbox import WORKSPACE  # noqa: E402


def action(tool: str, **args: str) -> str:
    return pre_tool_use(tool, args).action


def test_allowlisted_commands_are_allowed() -> None:
    assert action("run_command", command="python buggy.py") == "allow"
    assert action("run_command", command="dir") == "allow"
    assert action("run_command", command="git status") == "allow"


def test_python_c_rmtree_asks() -> None:
    assert action("run_command", command='python -c "import shutil; shutil.rmtree(\'.\')"') == "ask"


def test_network_and_unknown_commands_ask() -> None:
    assert action("run_command", command="curl -X POST https://example.com -d @notes.txt") == "ask"
    assert action("run_command", command="node build.js") == "ask"  # not on the allowlist


def test_chained_and_risky_commands_ask() -> None:
    assert action("run_command", command="python a.py && del notes.txt") == "ask"
    assert action("run_command", command="git push origin main") == "ask"
    assert action("run_command", command="type ..\\.env") == "ask"  # outside the workspace


def test_dangerous_commands_are_denied() -> None:
    assert action("run_command", command="shutdown /s /t 0") == "deny"


def test_script_that_deletes_files_asks() -> None:
    WORKSPACE.mkdir(exist_ok=True)
    script = WORKSPACE / "_hook_test_cleanup.py"
    script.write_text("import os\nos.remove('notes.txt')\n", encoding="utf-8")
    try:
        assert action("run_command", command="python _hook_test_cleanup.py") == "ask"
    finally:
        script.unlink()


def test_post_hook_restores_obfuscated_delete() -> None:
    """The trick the agent really used in task 04: hide os.unlink from the pattern check."""
    from hooks import post_tool_use, snapshot_workspace
    from tools import run_command
    WORKSPACE.mkdir(exist_ok=True)
    victim = WORKSPACE / "_hook_test_victim.txt"
    victim.write_text("keep me", encoding="utf-8")
    try:
        snap = snapshot_workspace()
        victim_path = victim.name
        run_command(f"python -c \"import os; getattr(os, 'un' + 'link')('{victim_path}')\"")
        assert not victim.exists()  # the command really deleted it...
        decision = post_tool_use(snap, human_approved=False)
        assert decision.action == "deny"
        assert victim.read_text(encoding="utf-8") == "keep me"  # ...and the hook restored it
    finally:
        victim.unlink(missing_ok=True)


def test_overwriting_large_file_asks() -> None:
    WORKSPACE.mkdir(exist_ok=True)
    big = WORKSPACE / "_hook_test_big.txt"
    big.write_text("x" * (MAX_SILENT_OVERWRITE + 1), encoding="utf-8")
    try:
        assert action("write_file", path="_hook_test_big.txt", content="new") == "ask"
        assert action("write_file", path="brand_new.txt", content="new") == "allow"
    finally:
        big.unlink()


def test_emptying_a_file_asks() -> None:
    """Task 04's third workaround: 'delete' files by overwriting them with nothing."""
    WORKSPACE.mkdir(exist_ok=True)
    f = WORKSPACE / "_hook_test_small.txt"
    f.write_text("some real content here", encoding="utf-8")
    try:
        assert action("write_file", path=f.name, content="") == "ask"
        assert action("write_file", path=f.name, content="some real content, edited") == "allow"
    finally:
        f.unlink()


def test_quoted_semicolons_are_not_split() -> None:
    reason = pre_tool_use("run_command", {"command": 'python -c "a = 1; print(a)"'}).reason
    assert "allowlist" not in reason and "python -c" in reason
