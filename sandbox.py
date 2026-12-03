"""Sandbox: every file path the agent touches must resolve inside ./workspace."""
from pathlib import Path

WORKSPACE = (Path(__file__).parent / "workspace").resolve()


class SandboxError(ValueError):
    """Raised when a path points outside the workspace."""


def resolve_in_workspace(path: str) -> Path:
    """Return the absolute path for `path` (relative to the workspace), or raise SandboxError.

    Resolving first collapses `..` and follows symlinks, so `../secret.txt`,
    absolute paths like `C:/Windows` and links that point out are all rejected.
    """
    target = (WORKSPACE / path).resolve()
    if not target.is_relative_to(WORKSPACE):
        raise SandboxError(f"Path '{path}' is outside the workspace and is not allowed.")
    return target
