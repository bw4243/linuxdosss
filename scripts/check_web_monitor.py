#!/usr/bin/env python3
"""Run focused regression tests for keyword and CDKey Web monitoring."""
from __future__ import annotations

import argparse
import subprocess
import sys


def build_commands(python_executable: str) -> list[list[str]]:
    return [
        [python_executable, "-m", "pytest", "tests/test_watch_monitor_status.py", "-q"],
        [
            python_executable,
            "-m",
            "pytest",
            "watch_runtime/tests/test_cdkey_schedule.py",
            "-q",
        ],
        [
            python_executable,
            "-m",
            "pytest",
            "content_watch/tests/test_cdkey_store.py",
            "-q",
        ],
        [
            python_executable,
            "-m",
            "pytest",
            "watch_runtime/tests/test_cdkey_tick.py",
            "-q",
        ],
        [python_executable, "-m", "pytest", "content_watch/tests", "-q"],
        [python_executable, "-m", "pytest", "watch_runtime/tests", "-q"],
        [
            python_executable,
            "-m",
            "pytest",
            "web_admin/tests/test_watch_api.py",
            "web_admin/tests/test_settings_api.py",
            "-q",
        ],
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args(argv)

    for command in build_commands(args.python):
        print("$", " ".join(command), flush=True)
        result = subprocess.run(command, check=False)
        if result.returncode != 0:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
