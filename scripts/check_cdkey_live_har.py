#!/usr/bin/env python3
"""Validate sanitized CDKey live HAR evidence."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from content_watch.cdkey_live_har import load_har, validate_cdkey_live_har


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("har", type=Path)
    args = parser.parse_args(argv)

    try:
        result = validate_cdkey_live_har(load_har(args.har))
    except Exception as exc:  # noqa: BLE001 - CLI reports invalid evidence
        print(json.dumps({"valid": False, "errors": [str(exc)]}, ensure_ascii=False, indent=2))
        return 1

    print(json.dumps(asdict(result), ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
