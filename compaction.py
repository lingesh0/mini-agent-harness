"""Context compaction: when the conversation gets long, replace the middle with a summary."""
import os
from typing import Any, Callable

KEEP_LAST = 4  # most recent messages kept word for word
MIN_MIDDLE_TOKENS = 500  # below this a summary can be longer than what it replaces: skip
SUMMARY_PROMPT = ("Summarise what has been done so far, files changed, findings, and what "
                  "remains. Be concise and factual. Keep every fact, name and number needed to "
                  "finish the task, including those from any earlier summary in the transcript, "
                  "so nothing has to be read again.")


def compact_at() -> int:
    """Token threshold, configurable via COMPACT_AT in .env (default 20,000)."""
    return int(os.getenv("COMPACT_AT", "20000"))


def _field(message: Any, key: str) -> Any:
    """Messages are dicts (ours) or litellm Message objects (the model's)."""
    return message.get(key) if isinstance(message, dict) else getattr(message, key, None)


def render(message: Any) -> str:
    """One message as plain text, including any tool calls it made."""
    text = _field(message, "content") or ""
    for call in _field(message, "tool_calls") or []:
        fn = _field(call, "function")
        text += f"\n[tool call] {_field(fn, 'name')}({_field(fn, 'arguments')})"
    return f"{_field(message, 'role')}: {text}"


def estimate_tokens(messages: list, last_prompt_tokens: int, counted: int) -> int:
    """Real prompt tokens from the last response + ~4 chars/token for messages added since."""
    if not last_prompt_tokens:  # no usage yet (or just compacted): estimate everything
        return sum(len(render(m)) for m in messages) // 4
    return last_prompt_tokens + sum(len(render(m)) for m in messages[counted:]) // 4


def split_point(messages: list) -> int:
    """Index where the kept tail starts. Never start on a tool result (keep it with its call)."""
    cut = max(2, len(messages) - KEEP_LAST)
    while cut > 2 and _field(messages[cut], "role") == "tool":
        cut -= 1
    return cut


def compact(messages: list, tokens_before: int,
            summarise: Callable[[list], Any]) -> tuple[list, dict | None]:
    """Keep system prompt + task + last messages; summarise everything in between.

    `summarise` is a function that calls the model (injected so this module stays testable).
    Returns the new message list and stats for the trace, or (messages, None) if there was
    nothing to compact.
    """
    cut = split_point(messages)
    middle = messages[2:cut]
    transcript = "\n\n".join(render(m) for m in middle)
    if len(transcript) // 4 < MIN_MIDDLE_TOKENS:
        return messages, None
    task = _field(messages[1], "content")  # the summariser must know the goal to say what remains
    response = summarise([{"role": "system", "content": SUMMARY_PROMPT},
                          {"role": "user", "content": f"TASK:\n{task}\n\nTRANSCRIPT:\n{transcript}"}])
    summary = response.choices[0].message.content or "(no summary)"
    note = {"role": "user", "content": f"[Summary of earlier steps, compacted]\n{summary}"}
    new_messages = messages[:2] + [note] + messages[cut:]
    return new_messages, {
        "tokens_before": tokens_before,
        "tokens_after": tokens_before - len(transcript) // 4 + len(note["content"]) // 4,
        "messages_before": len(messages), "messages_after": len(new_messages),
        "input_tokens": response.usage.prompt_tokens,
        "output_tokens": response.usage.completion_tokens,
        "summary": summary,
    }
