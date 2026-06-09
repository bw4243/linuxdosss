#!/usr/bin/env python3
"""Sanitize raw CDKey live HAR evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from content_watch.cdkey_live_har import load_har, sanitize_cdkey_live_har, write_har


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--url", required=True)
    args = parser.parse_args(argv)

    try:
        sanitized = sanitize_cdkey_live_har(load_har(args.input), args.url)
        write_har(args.output, sanitized)
    except Exception as exc:  # noqa: BLE001 - CLI reports validation failures
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1

    print(
        json.dumps(
            {
                "ok": True,
                "output": str(args.output),
                "receive_url": sanitized["linuxdosss_target_receive_url"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
