# Status post notes: real numbers from the runs (2026-12-03)

Model: `gemini/gemini-3.5-flash-lite` via litellm. Harness: ~340 lines of Python, no agent
framework. Source: the trace files in `traces/` (run ids below).

## Results per task

| Task | Run id | Pass? | Steps | Tool calls | Tokens in / out (total) | Seconds |
|---|---|---|---|---|---|---|
| 01 summarise | 20261203-225814-5db6 | ✅ | 6 | 5 | 9,630 / 986 (10,616) | 51.9 |
| 02 csv stats | 20261203-225917-6139 | ✅ | 6 | 5 | 11,072 / 800 (11,872) | 43.3 |
| 03 fix script | 20261203-230015-507b | ✅ | 7 | 6 | 10,213 / 513 (10,726) | 50.9 |
| **Total** | | **3/3** | **19** | **16** | **30,915 / 2,299 (33,214)** | **146.1** |

## What the traces show

- **Time goes to the model, not the tools.** Model calls took about 1.5–12.7 s each; tool
  calls took 0–146 ms (the slowest was `python buggy.py` at 146 ms).
- **Input tokens grow every step**, because the whole conversation is resent each time.
  Task 1's input went from 807 tokens at step 1 to 2,344 at step 6.
- **It verifies its own work without being told how.** In task 1 it wrote a one-line
  Python script to count the bullets in `summary.md` (`Bullets: 5`). In task 2 it ran its
  script and read `report.md` back. The totals match an independent calculation exactly.
- **Task 3 fixed a bug it never saw fail.** The first run only showed
  `NameError: name 'score' is not defined`. The agent re-read the file and also fixed
  `avg > 70` → `avg >= 70` by reading the assert message, then confirmed both fixes with a
  single run (`ALL CHECKS PASSED`, exit code 0).
- **Wasted steps:** every run opened with `list_files()` even though the task named the
  file, and task 3 read `buggy.py` twice (steps 2 and 4). That's a cheap AGENTS.md tweak to try.

## The most interesting things that went wrong

1. **The first model I picked was retired.** `gemini/gemini-2.5-flash` returned
   `404: no longer available to new users`. The harness logged it as an `error` event and
   stopped cleanly instead of crashing, so the trace showed exactly why.
2. **The next model was overloaded.** `gemini/gemini-3.5-flash` returned
   `503: high demand`. Fix: a 10-line retry with exponential backoff (2/4/8/16 s) for
   429/503. That run still failed after 40.9 s of retries, so I probed the available models
   and switched to `gemini-3.5-flash-lite`, which passed all 3 tasks.
   (litellm's built-in `num_retries` needed an extra dependency, so I wrote the loop myself.)
3. **Windows Smart App Control blocked new native code.** It blocked uv's downloaded
   Python, litellm's new Rust extension and a `regex` wheel released the day before.
   Fix: use the installed Python, pin `litellm` 1.80.x and cap `regex` with a uv constraint.

(Items 1–2 come from the console and error events of setup runs; those early trace files
were cleared before the final runs. The table above comes only from the three kept traces.)

## Possible post angle
"I built an AI agent harness from scratch in ~340 lines: loop, tools, sandbox, rules file,
tracing. 3/3 tasks passed with an average of 6.3 steps and ~11k tokens. The model call is
the slow part: tools run in milliseconds, the model takes seconds."
