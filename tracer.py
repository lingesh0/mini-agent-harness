"""Tracer: appends one JSON object per event to traces/<run_id>.jsonl."""
import json
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TRACES_DIR = Path(__file__).parent / "traces"
MAX_FIELD_CHARS = 2_000


def new_run_id() -> str:
    """Timestamp + short random suffix, e.g. 20261203-221530-a1b2."""
    return datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)


def _shorten(value: Any) -> Any:
    """Truncate long strings so trace files stay readable."""
    if isinstance(value, str) and len(value) > MAX_FIELD_CHARS:
        return value[:MAX_FIELD_CHARS] + f"... [+{len(value) - MAX_FIELD_CHARS} chars]"
    if isinstance(value, dict):
        return {k: _shorten(v) for k, v in value.items()}
    return value


class Tracer:
    """Writes events for one run. A class here because it holds the run_id and file path."""

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        TRACES_DIR.mkdir(exist_ok=True)
        self.path = TRACES_DIR / f"{run_id}.jsonl"

    def log(self, event_type: str, step: int, **data: Any) -> None:
        """Append one event. Types: task, model_call, tool_call, tool_result, error, final."""
        event = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                 "run_id": self.run_id, "step": step, "type": event_type, **_shorten(data)}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
