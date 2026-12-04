# Agent rules

These rules are loaded into the system prompt on every run.

## Workspace
- Work only inside the workspace. All paths are relative to it.
- If you don't know what files exist, call `list_files` first.
- Always read a file before you edit or overwrite it.

## How to work
- Prefer small, verifiable steps.
- After writing or changing code, run it with `run_command` to check it works.
- Commands run on Windows (cmd.exe): use `python`, not `python3`.

## When things go wrong
- If a tool returns an error, read it carefully and change your approach.
- Retry the same approach at most 2 times, then try something different.
- Never claim something works unless you ran it and saw it work.
- If an action is blocked, don't retry the same action; find a safer way or explain why it's needed.

## Final answer
- Keep it short: what you did, which files you created or changed,
  and what you verified (and how).
