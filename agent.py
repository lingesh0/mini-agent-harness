"""The agent loop: reason -> act (tool call) -> observe, until a plain answer or MAX_STEPS."""
import json
import os
import time
import warnings
from typing import Any

import litellm
from dotenv import load_dotenv

from compaction import compact, compact_at, estimate_tokens
from context import build_system_prompt
from hooks import ask_human, post_tool_use, pre_tool_use, snapshot_workspace
from tools import TOOL_SCHEMAS, execute_tool
from tracer import Tracer, new_run_id

MAX_STEPS = 15
MAX_BLOCKED = 3  # circuit breaker: after this many blocked actions, tools are taken away
BLOCKED_HINT = ("The human did not approve this kind of action. Do not work around the block "
                "with another command or script that does the same thing. Try an approach that "
                "doesn't need it, or stop and explain what you need approved and why.")
litellm.suppress_debug_info = True
warnings.filterwarnings("ignore", message="Pydantic serializer warnings")  # litellm noise


def run_agent(task: str, auto_deny: bool = False) -> dict[str, Any]:
    """Run one task to completion. Returns the answer, outcome, run id and stats."""
    load_dotenv()
    model = os.getenv("MODEL")
    if not model:
        raise SystemExit("MODEL is not set. Copy .env.example to .env and set MODEL.")

    tracer = Tracer(new_run_id())
    tracer.log("task", 0, task=task, model=model, compact_at=compact_at())
    messages: list = [{"role": "system", "content": build_system_prompt()},
                      {"role": "user", "content": task}]
    stats = {"steps": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0,
             "compactions": 0, "allow": 0, "ask": 0, "deny": 0, "blocked": 0}
    last_prompt_tokens, counted = 0, 0  # for the token estimate used by compaction
    start = time.perf_counter()
    answer, outcome = f"stopped: step limit ({MAX_STEPS} steps) reached", "step_limit"

    for step in range(1, MAX_STEPS + 1):
        stats["steps"] = step
        try:
            tokens = estimate_tokens(messages, last_prompt_tokens, counted)
            if tokens > compact_at():
                messages, info = compact(messages, tokens, lambda m: _call_model(model, m, None))
                if info:
                    stats["compactions"] += 1
                    stats["input_tokens"] += info["input_tokens"]
                    stats["output_tokens"] += info["output_tokens"]
                    tracer.log("compaction", step, **info)
                    last_prompt_tokens = 0  # message list changed: re-estimate from scratch
            tools = TOOL_SCHEMAS
            if stats["blocked"] >= MAX_BLOCKED:  # stop the workaround hunt: explain instead
                tools = None
                messages.append({"role": "user", "content": (
                    f"{stats['blocked']} actions were blocked by policy. Tools are now disabled. "
                    "Give your final answer: what you did, what was blocked, and what a human "
                    "would need to approve.")})
                tracer.log("hook", step, tool="*", decision="deny", approved=False,
                           reason=f"circuit breaker: {stats['blocked']} blocked actions, tools disabled")
            t0 = time.perf_counter()
            response = _call_model(model, messages, tools)
        except Exception as e:  # network / auth / rate limit: stop cleanly, keep the trace
            tracer.log("error", step, error=f"{type(e).__name__}: {e}")
            answer, outcome = f"stopped: {type(e).__name__} (see trace)", "error"
            break
        msg, usage = response.choices[0].message, response.usage
        stats["input_tokens"] += usage.prompt_tokens
        stats["output_tokens"] += usage.completion_tokens
        last_prompt_tokens, counted = usage.prompt_tokens, len(messages)
        tracer.log("model_call", step, latency_ms=round((time.perf_counter() - t0) * 1000),
                   input_tokens=usage.prompt_tokens, output_tokens=usage.completion_tokens,
                   text=msg.content or "", tool_calls=len(msg.tool_calls or []))
        messages.append(msg)  # keep the provider's message object (preserves tool-call metadata)

        if not msg.tool_calls:  # no tool call -> this is the final answer
            answer, outcome = msg.content or "(empty answer)", "answered"
            break

        for call in msg.tool_calls:  # act, then observe
            stats["tool_calls"] += 1
            name, raw_args = call.function.name, call.function.arguments
            args = _parse(raw_args)
            tracer.log("tool_call", step, tool=name, args=args)
            result = _guarded_call(name, raw_args, args, step, tracer, stats, auto_deny)
            messages.append({"role": "tool", "tool_call_id": call.id, "name": name,
                             "content": result})

    seconds = round(time.perf_counter() - start, 1)
    tracer.log("final", stats["steps"], answer=answer, outcome=outcome, seconds=seconds, **stats)
    print(f"[run {tracer.run_id}] {outcome} | steps={stats['steps']} "
          f"tool_calls={stats['tool_calls']} hooks(ask={stats['ask']} deny={stats['deny']} "
          f"blocked={stats['blocked']}) compactions={stats['compactions']} "
          f"tokens={stats['input_tokens']}in/{stats['output_tokens']}out | {seconds}s")
    return {"answer": answer, "outcome": outcome, "run_id": tracer.run_id,
            "seconds": seconds, **stats}


def _guarded_call(name: str, raw_args: str, args: Any, step: int, tracer: Tracer,
                  stats: dict, auto_deny: bool) -> str:
    """Run the pre-tool hook, ask the human if needed, then run the tool (or block it)."""
    decision = pre_tool_use(name, args)
    approved = decision.action == "allow" or (
        decision.action == "ask" and ask_human(name, args, decision.reason, auto_deny))
    stats[decision.action] += 1
    tracer.log("hook", step, tool=name, decision=decision.action, reason=decision.reason,
               approved=approved)
    if not approved:
        stats["blocked"] += 1
        result = f"Blocked by policy: {decision.reason}. {BLOCKED_HINT}"
        tracer.log("tool_result", step, tool=name, result=result, ok=False, latency_ms=0)
        return result
    snapshot = snapshot_workspace() if name == "run_command" else None
    t1 = time.perf_counter()
    result = execute_tool(name, raw_args)
    latency_ms = round((time.perf_counter() - t1) * 1000)
    if snapshot:  # post-hook: judge the command by what it did, not what it looked like
        post = post_tool_use(snapshot, human_approved=decision.action == "ask")
        if post.action == "deny":
            stats["deny"] += 1
            stats["blocked"] += 1
            tracer.log("hook", step, tool=name, decision="deny", reason=post.reason,
                       approved=False, phase="post")
            result = f"Blocked by policy: {post.reason}. {BLOCKED_HINT}\n\n{result}"
    tracer.log("tool_result", step, tool=name, result=result,
               ok=not result.startswith(("ERROR", "Blocked")), latency_ms=latency_ms)
    return result


def _call_model(model: str, messages: list, tools: list | None, retries: int = 4):
    """Call the model; retry rate-limit / overload errors (429, 503) with exponential backoff."""
    for attempt in range(retries + 1):
        try:
            return litellm.completion(model=model, messages=messages, tools=tools)
        except (litellm.RateLimitError, litellm.ServiceUnavailableError):
            if attempt == retries:
                raise
            time.sleep(2 ** attempt * 2)  # 2s, 4s, 8s, 16s


def _parse(arguments: str) -> dict | str:
    """Decode tool-call args; keep the raw string if it isn't valid JSON."""
    try:
        return json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return arguments
