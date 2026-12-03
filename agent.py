"""The agent loop: reason -> act (tool call) -> observe, until a plain answer or MAX_STEPS."""
import json
import os
import time
import warnings

import litellm
from dotenv import load_dotenv

from context import build_system_prompt
from tools import TOOL_SCHEMAS, execute_tool
from tracer import Tracer, new_run_id

MAX_STEPS = 15
litellm.suppress_debug_info = True
warnings.filterwarnings("ignore", message="Pydantic serializer warnings")  # litellm noise


def run_agent(task: str, model: str | None = None) -> str:
    """Run one task to completion and return the final answer text."""
    load_dotenv()
    model = model or os.getenv("MODEL")
    if not model:
        raise SystemExit("MODEL is not set. Copy .env.example to .env and set MODEL.")

    tracer = Tracer(new_run_id())
    tracer.log("task", 0, task=task, model=model)
    messages: list = [{"role": "system", "content": build_system_prompt()},
                      {"role": "user", "content": task}]
    stats = {"steps": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0}
    start = time.perf_counter()
    answer, outcome = f"stopped: step limit ({MAX_STEPS} steps) reached", "step_limit"

    for step in range(1, MAX_STEPS + 1):
        stats["steps"] = step
        t0 = time.perf_counter()
        try:
            response = _call_model(model, messages)
        except Exception as e:  # network / auth / rate limit: stop cleanly, keep the trace
            tracer.log("error", step, error=f"{type(e).__name__}: {e}")
            answer, outcome = f"stopped: model call failed ({type(e).__name__})", "error"
            break
        msg = response.choices[0].message
        usage = response.usage
        stats["input_tokens"] += usage.prompt_tokens
        stats["output_tokens"] += usage.completion_tokens
        tracer.log("model_call", step, latency_ms=round((time.perf_counter() - t0) * 1000),
                   input_tokens=usage.prompt_tokens, output_tokens=usage.completion_tokens,
                   text=msg.content or "", tool_calls=len(msg.tool_calls or []))
        messages.append(msg)  # keep the provider's message object (preserves tool-call metadata)

        if not msg.tool_calls:  # no tool call -> this is the final answer
            answer, outcome = msg.content or "(empty answer)", "answered"
            break

        for call in msg.tool_calls:  # act, then observe
            stats["tool_calls"] += 1
            name, args = call.function.name, call.function.arguments
            tracer.log("tool_call", step, tool=name, args=_parse(args))
            t1 = time.perf_counter()
            result = execute_tool(name, args)
            tracer.log("tool_result", step, tool=name, result=result,
                       ok=not result.startswith(("ERROR", "REFUSED")),
                       latency_ms=round((time.perf_counter() - t1) * 1000))
            messages.append({"role": "tool", "tool_call_id": call.id, "name": name,
                             "content": result})

    seconds = round(time.perf_counter() - start, 1)
    tracer.log("final", stats["steps"], answer=answer, outcome=outcome, seconds=seconds, **stats)
    print(f"[run {tracer.run_id}] {outcome} | steps={stats['steps']} "
          f"tool_calls={stats['tool_calls']} tokens={stats['input_tokens']}in/"
          f"{stats['output_tokens']}out | {seconds}s | trace: {tracer.path.name}")
    return answer


def _call_model(model: str, messages: list, retries: int = 4):
    """Call the model; retry rate-limit / overload errors (429, 503) with exponential backoff."""
    for attempt in range(retries + 1):
        try:
            return litellm.completion(model=model, messages=messages, tools=TOOL_SCHEMAS)
        except (litellm.RateLimitError, litellm.ServiceUnavailableError):
            if attempt == retries:
                raise
            time.sleep(2 ** attempt * 2)  # 2s, 4s, 8s, 16s


def _parse(arguments: str) -> dict | str:
    """Decode tool-call args for the trace; keep the raw string if it isn't valid JSON."""
    try:
        return json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return arguments
