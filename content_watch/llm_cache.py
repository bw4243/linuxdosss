"""SQLite-based LLM response cache for the semantic judge."""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional

logger = logging.getLogger(__name__)


class LLMCache:
    """Thin SQLite cache keyed by SHA256(model|system|user)."""

    def __init__(self, db_path: str, ttl_hours: float = 24.0) -> None:
        self._db_path = db_path
        self._ttl_hours = ttl_hours

    def get(self, model: str, system_prompt: str, user_prompt: str) -> Optional[dict]:
        key = self._key(model, system_prompt, user_prompt)
        now = datetime.now(tz=timezone.utc).isoformat()
        try:
            conn = sqlite3.connect(self._db_path)
            try:
                row = conn.execute(
                    "SELECT response_json, prompt_tokens, completion_tokens FROM web_admin_llm_cache WHERE key = ? AND expires_at > ?",
                    (key, now),
                ).fetchone()
            finally:
                conn.close()
        except Exception as exc:  # noqa: BLE001
            logger.warning("LLMCache.get failed: %s", exc)
            return None
        if row is None:
            return None
        try:
            return {
                "response": json.loads(row[0]),
                "prompt_tokens": row[1],
                "completion_tokens": row[2],
            }
        except (json.JSONDecodeError, TypeError) as exc:
            logger.warning("LLMCache.get: corrupt entry: %s", exc)
            return None

    def put(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        response: object,
        prompt_tokens: Optional[int],
        completion_tokens: Optional[int],
    ) -> None:
        key = self._key(model, system_prompt, user_prompt)
        now = datetime.now(tz=timezone.utc)
        expires = now + timedelta(hours=self._ttl_hours)
        try:
            conn = sqlite3.connect(self._db_path, isolation_level=None)
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO web_admin_llm_cache (key, response_json, prompt_tokens, completion_tokens, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (key, json.dumps(response, ensure_ascii=False), prompt_tokens, completion_tokens, now.isoformat(), expires.isoformat()),
                )
            finally:
                conn.close()
        except Exception as exc:  # noqa: BLE001
            logger.warning("LLMCache.put failed: %s", exc)

    def update_ttl(self, ttl_hours: float) -> None:
        self._ttl_hours = ttl_hours

    @staticmethod
    def _key(model: str, system: str, user: str) -> str:
        return hashlib.sha256(f"{model}|{system}|{user}".encode()).hexdigest()


__all__ = ["LLMCache"]
