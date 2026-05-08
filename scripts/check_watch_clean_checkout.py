"""Run watch-related tests in a clean git worktree.

Usage:
    python scripts/check_watch_clean_checkout.py
    python scripts/check_watch_clean_checkout.py --ref HEAD~1 --keep
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Iterable, Sequence

DEFAULT_PYTEST_TARGETS: tuple[tuple[str, ...], ...] = (
    ("content_watch/tests",),
    ("ai_comment_core/tests/test_watch_settings.py",),
    (
        "LinuxDo/tests/test_watch_gui_runtime_imports.py",
        "LinuxDo/tests/test_watch_gui_source_defaults.py",
        "LinuxDo/tests/test_watch_gui_log_bridge.py",
    ),
)


def build_pytest_commands(
    python_executable: str,
    *,
    targets: Iterable[Sequence[str]] = DEFAULT_PYTEST_TARGETS,
) -> tuple[list[str], ...]:
    commands: list[list[str]] = []
    for group in targets:
        commands.append([python_executable, "-m", "pytest", *group, "-q"])
    return tuple(commands)


def _run(command: Sequence[str], *, cwd: Path) -> None:
    print(f"[watch-clean] run: {' '.join(command)}")
    subprocess.run(command, cwd=str(cwd), check=True)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="HEAD", help="git ref to validate")
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="Python executable used inside the clean worktree",
    )
    parser.add_argument(
        "--keep",
        action="store_true",
        help="keep the temporary worktree on disk for debugging",
    )
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    temp_root = Path(tempfile.mkdtemp(prefix="watch-clean-checkout-"))
    worktree = temp_root / "repo"
    exit_code = 0

    try:
        _run(
            ["git", "worktree", "add", "--detach", str(worktree), args.ref],
            cwd=repo_root,
        )
        for command in build_pytest_commands(args.python):
            _run(command, cwd=worktree)
        print(f"[watch-clean] success: {args.ref}")
        exit_code = 0
    finally:
        if args.keep:
            print(f"[watch-clean] kept worktree: {worktree}")
        else:
            try:
                if worktree.exists():
                    _run(
                        ["git", "worktree", "remove", "--force", str(worktree)],
                        cwd=repo_root,
                    )
            finally:
                shutil.rmtree(temp_root, ignore_errors=True)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
