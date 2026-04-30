"""Structured trace logging for AI reply review/generation flows.

This module writes append-only JSONL traces to a dedicated directory so
operators can audit review outcomes, prompts, and generated drafts later.
Logging failures are intentionally swallowed by callers, so the trace path
must never block the main reply workflow.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Optional
from uuid import uuid4

from .config import cfg

log = logging.getLogger(__name__)


class AIReplyTraceLogger:
    """Append structured AI review/generation traces to JSONL files."""

    def __init__(
        self,
        base_dir: Optional[str | Path] = None,
        *,
        session_id: Optional[str] = None,
    ) -> None:
        self.base_dir = self._resolve_base_dir(base_dir)
        self.session_id = session_id or self._build_session_id()

    def _build_session_id(self) -> str:
        now = datetime.now().strftime("%Y%m%d-%H%M%S")
        return f"{now}-{uuid4().hex[:8]}"

    def _resolve_base_dir(self, base_dir: Optional[str | Path]) -> Path:
        if base_dir:
            resolved = Path(base_dir)
        else:
            env_dir = (os.getenv("AI_REPLY_TRACE_DIR") or "").strip()
            if env_dir:
                resolved = Path(env_dir)
            else:
                user_data_dir = str(getattr(cfg, "user_data_dir", "") or "").strip()
                if user_data_dir:
                    user_data_path = Path(user_data_dir)
                    parent = user_data_path.parent if user_data_path.name else user_data_path
                    resolved = parent / "ai_reply_logs"
                else:
                    resolved = Path("dev_data") / "ai_reply_logs"

        if not resolved.is_absolute():
            resolved = Path.cwd() / resolved
        return resolved

    def log_review(self, payload: Mapping[str, Any]) -> Optional[Path]:
        return self._append_event("review", payload)

    def log_generation(self, payload: Mapping[str, Any]) -> Optional[Path]:
        return self._append_event("generation", payload)

    def _append_event(self, category: str, payload: Mapping[str, Any]) -> Optional[Path]:
        try:
            now = datetime.now(timezone.utc)
            day = now.strftime("%Y-%m-%d")
            target = self.base_dir / category / f"{day}.jsonl"
            target.parent.mkdir(parents=True, exist_ok=True)

            event = {
                "timestamp": now.isoformat(),
                "session_id": self.session_id,
                **{str(key): self._make_json_safe(value) for key, value in payload.items()},
            }

            with target.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(event, ensure_ascii=False))
                fh.write("\n")
            return target
        except Exception as exc:
            log.warning("Failed to write AI reply trace log: %s", exc)
            return None

    def _make_json_safe(self, value: Any) -> Any:
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=timezone.utc).isoformat()
            return value.isoformat()
        if isinstance(value, Mapping):
            return {
                str(key): self._make_json_safe(item)
                for key, item in value.items()
            }
        if isinstance(value, (list, tuple, set)):
            return [self._make_json_safe(item) for item in value]

        try:
            json.dumps(value, ensure_ascii=False)
            return value
        except TypeError:
            return str(value)
