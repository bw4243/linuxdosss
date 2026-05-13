"""Structured trace logging for AI reply review/generation flows.

This module writes append-only JSONL traces to a dedicated directory so
operators can audit review outcomes, prompts, and generated drafts later.
Logging failures are intentionally swallowed by callers, so the trace path
must never block the main reply workflow.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Optional
from uuid import uuid4

from .config import cfg

log = logging.getLogger(__name__)

# Keys whose values contain sensitive content and should be redacted by default.
_SENSITIVE_KEYS = frozenset({
    "content",
    "prompt",
    "raw_reply",
    "cleaned_reply",
    "final_reply",
    "prompt_template",
    "replies",
    "requirements_text",
})

_ALLOWED_REPLY_META_KEYS = frozenset({
    "user_id",
    "created_at",
    "post_number",
    "reply_to_post_number",
})


def _redact_string(value: str) -> dict:
    """Produce a redacted summary for a sensitive string value."""
    preview = value[:80] + ("..." if len(value) > 80 else "")
    sha_prefix = hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()[:8]
    return {"_redacted": True, "length": len(value), "preview": preview, "sha256_prefix": sha_prefix}


def _redact_replies_list(replies: list) -> dict:
    """Summarize a replies list without raw content or raw usernames."""
    count = len(replies)
    items_meta = []
    for item in replies:
        if isinstance(item, Mapping):
            meta: dict = {}
            for k, v in item.items():
                if k in _SENSITIVE_KEYS:
                    continue
                if k == "username":
                    # Hash username for privacy
                    meta["username_hash"] = hashlib.sha256(
                        str(v).encode("utf-8", errors="replace")
                    ).hexdigest()[:8]
                elif k in _ALLOWED_REPLY_META_KEYS:
                    meta[k] = v
            items_meta.append(meta)
    return {"_redacted": True, "count": count, "items_meta": items_meta}


def _redact_value(key: str, value: Any) -> Any:
    """Redact a single sensitive value based on its type."""
    if isinstance(value, str):
        return _redact_string(value)
    if isinstance(value, list):
        if key == "replies":
            return _redact_replies_list(value)
        # For other list-typed sensitive keys, summarize
        return {"_redacted": True, "count": len(value)}
    if isinstance(value, Mapping):
        return {"_redacted": True, "keys": list(value.keys())[:10]}
    # Fallback: just mark as redacted
    return {"_redacted": True, "type": type(value).__name__}


def _apply_redaction(data: Any) -> Any:
    """Recursively redact sensitive keys in a nested structure."""
    if isinstance(data, Mapping):
        result = {}
        for k, v in data.items():
            if k in _SENSITIVE_KEYS and v:
                try:
                    result[k] = _redact_value(k, v)
                except Exception:
                    result[k] = {"_redacted": True}
            elif isinstance(v, (Mapping, list)):
                result[k] = _apply_redaction(v)
            else:
                result[k] = v
        return result
    if isinstance(data, list):
        return [_apply_redaction(item) for item in data]
    return data


class AIReplyTraceLogger:
    """Append structured AI review/generation traces to JSONL files."""

    def __init__(
        self,
        base_dir: Optional[str | Path] = None,
        *,
        session_id: Optional[str] = None,
        trace_full: Optional[bool] = None,
    ) -> None:
        self.base_dir = self._resolve_base_dir(base_dir)
        self.session_id = session_id or self._build_session_id()
        if trace_full is not None:
            self._trace_full = trace_full
        else:
            self._trace_full = os.getenv("AI_REPLY_TRACE_FULL", "").strip().lower() in {
                "1", "true", "yes", "on",
            }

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

            # Apply redaction unless full trace is explicitly enabled
            if not self._trace_full:
                try:
                    event = _apply_redaction(event)
                except Exception as redact_exc:
                    # Fail closed: write minimal event rather than full payload
                    log.debug("Trace redaction error, writing minimal event: %s", redact_exc)
                    event = {
                        "timestamp": now.isoformat(),
                        "session_id": self.session_id,
                        "_redaction_error": True,
                        "event": payload.get("event", "unknown"),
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
