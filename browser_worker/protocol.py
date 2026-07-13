"""JSON Lines framing for browser Worker RPC."""

from __future__ import annotations

import json
from typing import Any, Mapping


def encode_message(value: Mapping[str, Any]) -> bytes:
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def decode_message(raw: bytes) -> dict[str, Any]:
    if not raw.endswith(b"\n"):
        raise ValueError("worker protocol message must end with newline")
    value = json.loads(raw.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("worker protocol message must be an object")
    return value
