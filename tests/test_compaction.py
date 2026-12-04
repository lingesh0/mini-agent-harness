"""Compaction tests (no model calls: the summariser is a fake). Run: uv run python -m pytest"""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent))
from compaction import compact, split_point  # noqa: E402


def call(i: int) -> dict:
    fn = {"name": "read_file", "arguments": f'{{"path": "f{i}.txt"}}'}
    return {"role": "assistant", "content": "", "tool_calls": [{"id": f"c{i}", "function": fn}]}


def result(i: int, size: int = 4000) -> dict:
    return {"role": "tool", "tool_call_id": f"c{i}", "content": "x" * size}


def fake_summarise(messages: list) -> SimpleNamespace:
    msg = SimpleNamespace(content="short summary")
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)],
                           usage=SimpleNamespace(prompt_tokens=100, completion_tokens=10))


BASE = [{"role": "system", "content": "sys"}, {"role": "user", "content": "task"}]


def test_never_splits_a_tool_call_from_its_results() -> None:
    # one assistant message with 3 parallel calls -> 3 tool results: the tail must start at the call
    parallel = {"role": "assistant", "content": "", "tool_calls": call(1)["tool_calls"] * 3}
    messages = BASE + [call(0), result(0), parallel, result(1), result(1), result(1)]
    cut = split_point(messages)
    assert messages[cut] is parallel


def test_compaction_keeps_task_and_tail_and_shrinks() -> None:
    messages = BASE + [m for i in range(4) for m in (call(i), result(i))]
    new, info = compact(messages, 5000, fake_summarise)
    assert new[:2] == BASE and new[-4:] == messages[-4:]
    assert "short summary" in new[2]["content"]
    assert info["tokens_after"] < info["tokens_before"]


def test_skips_when_middle_is_too_small() -> None:
    messages = BASE + [call(0), result(0, size=10)] + [m for i in (1, 2) for m in (call(i), result(i))]
    new, info = compact(messages, 5000, fake_summarise)
    assert info is None and new is messages
