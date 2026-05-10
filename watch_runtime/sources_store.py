"""Persistence for the Web Admin watch source expression.

The Web Admin process needs the ``WEB_ADMIN_WATCH_SOURCES`` value to
survive process restarts. Persisting as a separate JSON file (rather
than extending ``watch_profile.json``) keeps the schema independent
from scheduling state and lets the GUI process keep its own profile
shape unchanged.

Schema (intentionally minimal — YAGNI on multi-source object CRUD)::

    {"raw": "<source-expression>"}

On read errors (missing file, invalid JSON, missing key) the helpers
return ``None`` and emit a ``logger.warning``. The caller is expected
to fall back to the env-derived default; this matches how
``content_watch.watch_profile.load_watch_profile`` degrades to
``DEFAULT_PROFILE``.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def load_sources_config(path: Optional[Path]) -> Optional[str]:
    """Return the persisted ``raw`` source expression, or ``None`` if unavailable."""
    if path is None:
        return None
    p = Path(path)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        raw = data["raw"]
    except (json.JSONDecodeError, KeyError, OSError, TypeError) as exc:
        logger.warning("watch sources config invalid at %s: %s", p, exc)
        return None
    if not isinstance(raw, str):
        logger.warning("watch sources config 'raw' is not a string at %s", p)
        return None
    return raw


def save_sources_config(path: Path, raw: str) -> None:
    """Atomically persist ``raw`` to ``path`` under ``{"raw": raw}``."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"raw": raw}, ensure_ascii=False, indent=2)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(payload, encoding="utf-8")
    tmp.replace(p)


__all__ = ["load_sources_config", "save_sources_config"]
