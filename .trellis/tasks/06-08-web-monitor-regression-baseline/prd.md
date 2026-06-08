# Web Monitor Regression Baseline PRD

## Goal

Provide one focused command that runs the Web monitoring regression suites for keyword watch, CDKey runtime, and compatible Watch API surfaces.

## Requirements

1. Add a script named `scripts/check_web_monitor.py`.
2. The script must run the focused pytest groups for `content_watch`, `watch_runtime`, and the relevant Web Admin Watch/settings APIs.
3. The script must expose `build_commands(python_executable: str) -> list[list[str]]` so the command list is unit-tested without running subprocesses.
4. README must document the command near the content monitoring section.

## Acceptance Criteria

1. `pytest tests/test_check_web_monitor.py -q` passes.
2. `python3 scripts/check_web_monitor.py` runs the focused Web monitoring suites.
3. README names the command for future operators.
