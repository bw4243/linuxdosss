#!/usr/bin/env python3
"""Launch a browser-assisted CDKey HAR capture.

This helper records a HAR while the operator manually visits one receive URL.
It does not click, retry, batch, or claim automatically.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from content_watch.cdkey import normalize_cdkey_receive_url


@dataclass(frozen=True)
class CaptureCommand:
    args: list[str]
    cwd: Path


def default_raw_har_path(receive_url: str) -> Path:
    normalized = normalize_cdkey_receive_url(receive_url)
    if normalized is None:
        raise ValueError("invalid CDKey receive URL")
    receive_uuid, _canonical_url = normalized
    return REPO_ROOT / ".evidence" / "cdkey" / "raw" / f"cdkey-live-{receive_uuid}.har.json"


def build_capture_command(receive_url: str, output: Path) -> CaptureCommand:
    normalized = normalize_cdkey_receive_url(receive_url)
    if normalized is None:
        raise ValueError("invalid CDKey receive URL")
    _receive_uuid, canonical_url = normalized

    return CaptureCommand(
        args=[
            "node",
            "scripts/capture-cdkey-live-har.mjs",
            "--url",
            canonical_url,
            "--output",
            str(output),
        ],
        cwd=REPO_ROOT / "web_admin" / "frontend",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="canonical CDKey receive URL")
    parser.add_argument("--output", type=Path, help="raw HAR output path")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the browser command without launching Playwright",
    )
    args = parser.parse_args(argv)

    try:
        output = args.output or default_raw_har_path(args.url)
        output.parent.mkdir(parents=True, exist_ok=True)
        command = build_capture_command(args.url, output)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    printable = " ".join(command.args)
    if args.dry_run:
        print(f"(cd {command.cwd}) {printable}")
        return 0

    print("Starting browser HAR capture. Complete the visit manually, then return here.")
    print(f"Raw HAR output: {output}")
    return subprocess.run(command.args, cwd=command.cwd, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
