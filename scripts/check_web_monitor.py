#!/usr/bin/env python3
"""Run focused regression tests for keyword and CDKey Web monitoring."""
from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class CommandSpec:
    args: list[str]
    cwd: str | None = None


def build_commands(python_executable: str) -> list[CommandSpec]:
    return [
        CommandSpec(
            [
                python_executable,
                "-m",
                "pytest",
                "tests/test_api_scraper_browser_fallback.py",
                "-q",
            ]
        ),
        CommandSpec([python_executable, "-m", "pytest", "tests/test_watch_monitor_status.py", "-q"]),
        CommandSpec([python_executable, "-m", "pytest", "tests/test_watchdog_web_admin.py", "-q"]),
        CommandSpec(
            [
                python_executable,
                "-m",
                "pytest",
                "watch_runtime/tests/test_cdkey_schedule.py",
                "-q",
            ]
        ),
        CommandSpec(
            [python_executable, "-m", "pytest", "tests/test_cdkey_auto_claim_gate.py", "-q"]
        ),
        CommandSpec(
            [
                python_executable,
                "-m",
                "pytest",
                "content_watch/tests/test_cdkey_live_har.py",
                "-q",
            ]
        ),
        CommandSpec(
            [
                python_executable,
                "-m",
                "pytest",
                "tests/test_cdkey_live_har_capture_cli.py",
                "-q",
            ]
        ),
        CommandSpec(
            [
                python_executable,
                "-m",
                "pytest",
                "content_watch/tests/test_cdkey_store.py",
                "-q",
            ]
        ),
        CommandSpec(
            [
                python_executable,
                "-m",
                "pytest",
                "watch_runtime/tests/test_cdkey_tick.py",
                "-q",
            ]
        ),
        CommandSpec([python_executable, "-m", "pytest", "watch_runtime/tests/test_ticks.py", "-q"]),
        CommandSpec([python_executable, "-m", "pytest", "content_watch/tests/test_store.py", "-q"]),
        CommandSpec([python_executable, "-m", "pytest", "content_watch/tests", "-q"]),
        CommandSpec([python_executable, "-m", "pytest", "watch_runtime/tests", "-q"]),
        CommandSpec(
            [
                python_executable,
                "-m",
                "pytest",
                "web_admin/tests/test_watch_api.py",
                "web_admin/tests/test_settings_api.py",
                "-q",
            ]
        ),
        CommandSpec(
            ["npm", "test", "--", "src/pages/__tests__/CDKeyPage.test.tsx"],
            cwd="web_admin/frontend",
        ),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args(argv)

    for command in build_commands(args.python):
        prefix = f"(cd {command.cwd}) " if command.cwd else ""
        print("$", prefix + " ".join(command.args), flush=True)
        result = subprocess.run(command.args, cwd=command.cwd, check=False)
        if result.returncode != 0:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
