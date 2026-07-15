"""Private, atomic persistence for the flat API cookie snapshot.

The Browser Worker and the recovery task can finish at nearly the same time.
Use a process-local lock plus same-directory atomic replacements so readers
never observe a truncated JSON file and newly created files are not
world-readable by the host's default umask.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from ai_comment_core.anti_cf_session import has_auth_cookies

_CF_COOKIE = "cf_clearance"
_COOKIE_WRITE_LOCK = threading.RLock()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_private_json(path: Path, payload: Mapping[str, Any]) -> None:
    """Atomically replace ``path`` with a mode-0600 JSON file."""

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o600)
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
        # Existing files can retain a permissive mode after replace on some
        # filesystems, so enforce the contract after the atomic rename too.
        os.chmod(path, 0o600)
    finally:
        temporary_path.unlink(missing_ok=True)


def atomic_write_cookies(path: Path, cookies: Mapping[str, Any]) -> list[str]:
    """Persist cookie values and value-free metadata with private permissions."""

    clean = {
        str(key): str(value)
        for key, value in cookies.items()
        if value is not None and str(value) != ""
    }
    cookie_path = Path(path)
    names = sorted(clean)
    meta = {
        "exported_at": _utc_now(),
        "cookie_names": names,
        "has_auth": has_auth_cookies(clean),
        "has_cf": bool(clean.get(_CF_COOKIE)),
    }
    with _COOKIE_WRITE_LOCK:
        _write_private_json(cookie_path, clean)
        _write_private_json(Path(str(cookie_path) + ".meta.json"), meta)
    return names
