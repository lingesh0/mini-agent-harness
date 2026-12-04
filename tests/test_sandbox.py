"""Sandbox tests. Run: python tests/test_sandbox.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from sandbox import WORKSPACE, SandboxError, resolve_in_workspace  # noqa: E402
from tools import execute_tool  # noqa: E402


def rejected(path: str) -> bool:
    try:
        resolve_in_workspace(path)
        return False
    except SandboxError:
        return True


def test_escapes_are_rejected() -> None:
    assert rejected("../secret.txt")
    assert rejected("sub/../../secret.txt")
    assert rejected("C:/Windows/System32/drivers/etc/hosts")
    assert rejected(str(WORKSPACE.parent / "agent.py"))


def test_inside_paths_are_allowed() -> None:
    assert resolve_in_workspace("notes.txt") == WORKSPACE / "notes.txt"
    assert resolve_in_workspace("a/b/../c.txt") == WORKSPACE / "a" / "c.txt"
    assert resolve_in_workspace(".") == WORKSPACE


def test_tools_return_errors_instead_of_raising() -> None:
    assert execute_tool("read_file", '{"path": "../secret.txt"}').startswith("ERROR: SandboxError")
    assert execute_tool("nope", "{}").startswith("ERROR: unknown tool")


def test_commands_cannot_see_api_keys() -> None:
    import os
    os.environ["DUMMY_API_KEY"] = "should-not-leak"
    out = execute_tool("run_command", '{"command": "echo %DUMMY_API_KEY%"}')
    assert "should-not-leak" not in out


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
