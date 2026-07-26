"""Hot-updatable settings service.

The Web Admin process exposes a small set of tuning parameters that
users want to adjust at runtime without editing env files or restarting.
This module owns the persistence + cache + subscriber notification
layer; routers read/write through :class:`SettingsService` and runtime
components (Notifier, WatchService, ContentSemanticJudge, Deduplicator)
register listeners to rebuild themselves when a relevant key changes.

Resolution order for ``get(key)``: ``DB row > env var > hardcoded default``.

Type coercion:
* ``int`` / ``float`` — ``int(value)`` / ``float(value)``
* ``bool`` — case-insensitive ``"1"`` / ``"true"`` / ``"yes"`` / ``"y"``
* ``str`` — passthrough
* ``json`` — ``json.loads`` (for lists / dicts)

Writes are atomic (single UPSERT inside ``BEGIN IMMEDIATE``) and clear
the in-memory cache + invoke subscribers under a single lock release so
listeners always see the post-write state.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

# Supported value types — kept narrow on purpose. ``json`` covers
# tuple-like keyword lists / nested dicts so callers do not invent
# their own encoding.
ValueType = str  # "int" | "float" | "str" | "bool" | "json"

_VALID_TYPES = frozenset({"int", "float", "str", "bool", "json"})

# Sentinel returned by ``get`` when the caller passes ``raise_missing=False``
# and the key is absent from DB + env + defaults. ``None`` is reserved for
# explicit nullable defaults.
_MISSING = object()


@dataclass(frozen=True)
class SettingDescriptor:
    """One row of the settings registry.

    The registry pins which keys exist, their type, env binding, and
    hardcoded default. Anything not in the registry is rejected by the
    write API to prevent typos / drift.
    """

    key: str
    value_type: ValueType
    env_key: Optional[str] = None
    default: Any = None
    description: str = ""
    sensitive: bool = False
    """If True, GET responses mask the value (e.g. ``****<last4>``)."""


@dataclass(frozen=True)
class SettingValue:
    """Resolved value returned by ``get_resolved`` / ``list_resolved``."""

    key: str
    value: Any
    value_type: ValueType
    source: str  # "db" | "env" | "default"
    sensitive: bool


SubscriberCallback = Callable[[str, Any], None]
"""Signature: ``(key, new_value) -> None``. Invoked after a successful set."""


# ---------------------------------------------------------------------------
# Registry — the catalogue of hot-updatable keys.
# ---------------------------------------------------------------------------


def _build_registry() -> Dict[str, SettingDescriptor]:
    """Return the full settings catalogue.

    Subtask #1 (this task) exposes WatchSettings + AiReply judge knobs +
    PublisherSettings. Defaults match ``ai_comment_core/config.py``.
    """
    items: List[SettingDescriptor] = [
        # --- Watch scheduling -------------------------------------------------
        SettingDescriptor("WATCH_SCAN_INTERVAL_MINUTES", "int",
                          "WATCH_SCAN_INTERVAL_MINUTES", 5,
                          "Source scan interval (minutes)."),
        SettingDescriptor("WATCH_BATCH_PUSH_INTERVAL_MINUTES", "int",
                          "WATCH_BATCH_PUSH_INTERVAL_MINUTES", 30,
                          "Batch push cadence (minutes)."),
        SettingDescriptor("WATCH_STALL_ALERT_MINUTES", "int",
                          "WATCH_STALL_ALERT_MINUTES", 60,
                          "Alert when the newest successful watch scan is older "
                          "than this many minutes (0 = disable stall alerting). "
                          "Hot-reloaded on every check round."),
        SettingDescriptor("WATCH_AUTOSTART", "bool",
                          "WATCH_AUTOSTART", True,
                          "Start the watch scan service automatically when "
                          "web_admin boots. Changes apply on the next startup "
                          "only (no runtime start/stop coupling)."),
        # --- Fetch ceilings ---------------------------------------------------
        SettingDescriptor("WATCH_MAX_REPLIES_PER_TOPIC", "int",
                          "WATCH_MAX_REPLIES_PER_TOPIC", 50,
                          "Max replies per topic during enrichment."),
        # --- Deduplication ----------------------------------------------------
        SettingDescriptor("WATCH_DEDUP_COOLDOWN_HOURS", "float",
                          "WATCH_DEDUP_COOLDOWN_HOURS", 24.0,
                          "Hours within which a duplicate hit is suppressed."),
        # --- Score weights ----------------------------------------------------
        SettingDescriptor("WATCH_SCORE_TITLE_WEIGHT", "float",
                          "WATCH_SCORE_TITLE_WEIGHT", 3.0),
        SettingDescriptor("WATCH_SCORE_BODY_WEIGHT", "float",
                          "WATCH_SCORE_BODY_WEIGHT", 1.5),
        SettingDescriptor("WATCH_SCORE_REPLY_WEIGHT", "float",
                          "WATCH_SCORE_REPLY_WEIGHT", 1.0),
        SettingDescriptor("WATCH_SCORE_AUTHOR_WEIGHT", "float",
                          "WATCH_SCORE_AUTHOR_WEIGHT", 0.5),
        # --- Collector downgrade gate ----------------------------------------
        SettingDescriptor("WATCH_DOWNGRADE_FAILURE_THRESHOLD", "int",
                          "WATCH_DOWNGRADE_FAILURE_THRESHOLD", 3),
        SettingDescriptor("WATCH_DOWNGRADE_RETRY_MINUTES", "int",
                          "WATCH_DOWNGRADE_RETRY_MINUTES", 30),
        # --- Instant push gate ------------------------------------------------
        SettingDescriptor("WATCH_INSTANT_PUSH_SCORE_THRESHOLD", "float",
                          "WATCH_INSTANT_PUSH_SCORE_THRESHOLD", 5.0,
                          "Score at/above which hits push immediately."),
        # --- Generic keyword tuning ------------------------------------------
        SettingDescriptor("WATCH_GENERIC_KEYWORDS", "str",
                          "WATCH_GENERIC_KEYWORDS",
                          "gpt,ai,llm,model,agent,chatgpt,claude,deepseek,gemini,prompt,token,api",
                          "Comma-separated keywords treated as noisy/generic."),
        SettingDescriptor("WATCH_GENERIC_KEYWORD_FLOOR", "float",
                          "WATCH_GENERIC_KEYWORD_FLOOR", 4.0),
        # --- LLM judge --------------------------------------------------------
        SettingDescriptor("WATCH_LLM_BATCH_SIZE", "int",
                          "WATCH_LLM_BATCH_SIZE", 5,
                          "Items per LLM batch judge call."),
        SettingDescriptor("WATCH_LLM_CACHE_TTL_HOURS", "float",
                          "WATCH_LLM_CACHE_TTL_HOURS", 24.0,
                          "LLM response cache TTL in hours."),
        SettingDescriptor("WATCH_LLM_DAILY_TOKEN_BUDGET", "int",
                          "WATCH_LLM_DAILY_TOKEN_BUDGET", 0,
                          "Daily token budget (0 = unlimited)."),
        SettingDescriptor("WATCH_LLM_MARGINAL_ONLY", "bool",
                          "WATCH_LLM_MARGINAL_ONLY", False,
                          "Only send marginal-score items to LLM."),
        SettingDescriptor("WATCH_LLM_MARGINAL_BAND", "float",
                          "WATCH_LLM_MARGINAL_BAND", 2.0,
                          "Score band around threshold for marginal mode."),
        SettingDescriptor("WATCH_JUDGE_SYSTEM_PROMPT", "str",
                          "WATCH_JUDGE_SYSTEM_PROMPT",
                          "你是论坛帖子相关性审查器，只返回 JSON 数组。",
                          "LLM judge system prompt."),
        SettingDescriptor("WATCH_JUDGE_USER_PROMPT_TEMPLATE", "str",
                          "WATCH_JUDGE_USER_PROMPT_TEMPLATE",
                          "",
                          "LLM judge user prompt template (str.format with {count}, {items_text})."),
        SettingDescriptor("WATCH_EVAL_SAMPLE_LIMIT", "int",
                          "WATCH_EVAL_SAMPLE_LIMIT", 20,
                          "Max unmatched fetched items sampled per source scan for evaluation."),
        SettingDescriptor("AI_BACKEND", "str",
                          "AI_BACKEND", "gemini_native",
                          "LLM backend: gemini_native, openai_compatible, or anthropic_compatible."),
        SettingDescriptor("AI_MODEL_NAME", "str",
                          "AI_MODEL_NAME", "gemini-1.5-flash",
                          "LLM model name."),
        SettingDescriptor("AI_TEMPERATURE", "float",
                          "AI_TEMPERATURE", 0.1,
                          "LLM temperature."),
        SettingDescriptor("AI_TIMEOUT_SECONDS", "float",
                          "AI_TIMEOUT_SECONDS", 30.0,
                          "LLM request timeout in seconds."),
        SettingDescriptor("AI_API_KEY", "str",
                          "AI_API_KEY", "",
                          "LLM API key.", sensitive=True),
        SettingDescriptor("AI_BASE_URL", "str",
                          "AI_BASE_URL", "",
                          "OpenAI/Anthropic-compatible base URL."),
        SettingDescriptor("GOOGLE_API_KEY", "str",
                          "GOOGLE_API_KEY", "",
                          "Gemini API key fallback.", sensitive=True),
        SettingDescriptor("GOOGLE_AI_ENDPOINT", "str",
                          "GOOGLE_AI_ENDPOINT", "",
                          "Gemini API endpoint override."),
        SettingDescriptor("RELEVANCE_THRESHOLD", "float",
                          "RELEVANCE_THRESHOLD", 0.7,
                          "Confidence threshold for LLM judge approval."),
        SettingDescriptor("INTEREST_PROMPT", "str",
                          "INTEREST_PROMPT", "",
                          "Optional steering prompt for LLM judge."),
        # --- Publisher --------------------------------------------------------
        SettingDescriptor("WECHAT_WEBHOOK", "str",
                          "WECHAT_WEBHOOK", "",
                          "Generic webhook URL.", sensitive=True),
        SettingDescriptor("NOTIFY_CHANNEL", "str",
                          "NOTIFY_CHANNEL", "webhook"),
        SettingDescriptor("WECOM_CORP_ID", "str",
                          "WECOM_CORP_ID", "", sensitive=True),
        SettingDescriptor("WECOM_CORP_SECRET", "str",
                          "WECOM_CORP_SECRET", "", sensitive=True),
        SettingDescriptor("WECOM_AGENT_ID", "int",
                          "WECOM_AGENT_ID", 0),
        SettingDescriptor("WECOM_TO_USER", "str",
                          "WECOM_TO_USER", ""),
        SettingDescriptor("WECOM_TO_PARTY", "str",
                          "WECOM_TO_PARTY", ""),
        SettingDescriptor("WECOM_TO_TAG", "str",
                          "WECOM_TO_TAG", ""),
        SettingDescriptor("WECOM_MESSAGE_TYPE", "str",
                          "WECOM_MESSAGE_TYPE", "markdown"),
        SettingDescriptor("EMAIL_ENABLED", "bool",
                          "EMAIL_ENABLED", False),
        SettingDescriptor("SMTP_HOST", "str",
                          "SMTP_HOST", ""),
        SettingDescriptor("SMTP_PORT", "int",
                          "SMTP_PORT", 587),
        SettingDescriptor("SMTP_USERNAME", "str",
                          "SMTP_USERNAME", ""),
        SettingDescriptor("SMTP_PASSWORD", "str",
                          "SMTP_PASSWORD", "", sensitive=True),
        SettingDescriptor("SMTP_USE_TLS", "bool",
                          "SMTP_USE_TLS", True),
        SettingDescriptor("SMTP_USE_SSL", "bool",
                          "SMTP_USE_SSL", False),
        SettingDescriptor("EMAIL_FROM_ADDRESS", "str",
                          "EMAIL_FROM_ADDRESS", ""),
        SettingDescriptor("EMAIL_FROM_NAME", "str",
                          "EMAIL_FROM_NAME", "LinuxDo Monitor"),
        SettingDescriptor("ENABLE_SUMMARY_NOTIFICATION", "bool",
                          "ENABLE_SUMMARY_NOTIFICATION", True),
        SettingDescriptor("NOTIFICATION_THUMBNAIL_URL", "str",
                          "NOTIFICATION_THUMBNAIL_URL", ""),
        SettingDescriptor("WEB_UI_DOMAIN", "str",
                          "WEB_UI_DOMAIN", "http://localhost:8080"),
        SettingDescriptor("WEB_UI_PORT", "int",
                          "WEB_UI_PORT", 8080),
        # --- Web Admin auth (JWT refresh) ------------------------------------
        SettingDescriptor("WEB_ADMIN_REFRESH_ENABLED", "bool",
                          "WEB_ADMIN_REFRESH_ENABLED", False,
                          "Enable JWT refresh token flow."),
        SettingDescriptor("WEB_ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES", "int",
                          "WEB_ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES", 15,
                          "Access token lifetime in minutes."),
        SettingDescriptor("WEB_ADMIN_REFRESH_TOKEN_EXPIRE_DAYS", "int",
                          "WEB_ADMIN_REFRESH_TOKEN_EXPIRE_DAYS", 14,
                          "Refresh token lifetime in days."),
        SettingDescriptor("WEB_ADMIN_REFRESH_ROTATE", "bool",
                          "WEB_ADMIN_REFRESH_ROTATE", True,
                          "Rotate refresh token on each use."),
        SettingDescriptor("WEB_ADMIN_TOKEN_REVOCATION_EPOCH", "int",
                          "WEB_ADMIN_TOKEN_REVOCATION_EPOCH", 0,
                          "Server-wide token revocation counter; tokens with iat < epoch are rejected."),
        # --- Extra notify channels -------------------------------------------
        SettingDescriptor("TELEGRAM_BOT_TOKEN", "str",
                          "TELEGRAM_BOT_TOKEN", "", sensitive=True),
        SettingDescriptor("TELEGRAM_CHAT_ID", "str",
                          "TELEGRAM_CHAT_ID", ""),
        SettingDescriptor("DISCORD_WEBHOOK_URL", "str",
                          "DISCORD_WEBHOOK_URL", "", sensitive=True),
        SettingDescriptor("BARK_SERVER_URL", "str",
                          "BARK_SERVER_URL", ""),
        SettingDescriptor("BARK_DEVICE_KEY", "str",
                          "BARK_DEVICE_KEY", "", sensitive=True),
        # --- Retention & backup -----------------------------------------------
        SettingDescriptor("WATCH_RETENTION_DAYS_RUNS", "int",
                          "WATCH_RETENTION_DAYS_RUNS", 90,
                          "Days to keep watch_runs rows."),
        SettingDescriptor("WATCH_RETENTION_DAYS_HITS", "int",
                          "WATCH_RETENTION_DAYS_HITS", 180,
                          "Days to keep watch_hits rows."),
        SettingDescriptor("WATCH_RETENTION_DAYS_AUDIT", "int",
                          "WATCH_RETENTION_DAYS_AUDIT", 365,
                          "Days to keep audit log rows."),
        SettingDescriptor("WATCH_RETENTION_DAYS_LLM_CACHE", "int",
                          "WATCH_RETENTION_DAYS_LLM_CACHE", 7,
                          "Days for LLM cache expiry cleanup."),
        SettingDescriptor("WEB_ADMIN_BACKUP_DIR", "str",
                          "WEB_ADMIN_BACKUP_DIR", "user_data/backups",
                          "Directory for database backups."),
        # --- Autotune (feedback-driven rule suggestions) ----------------------
        SettingDescriptor("WATCH_AUTOTUNE_ENABLED", "bool",
                          "WATCH_AUTOTUNE_ENABLED", False,
                          "Enable autotune suggestion generation."),
        SettingDescriptor("WATCH_AUTOTUNE_MIN_SUPPORT", "int",
                          "WATCH_AUTOTUNE_MIN_SUPPORT", 20,
                          "Minimum feedback samples before generating suggestions."),
        SettingDescriptor("WATCH_AUTOTUNE_PRECISION_LO", "float",
                          "WATCH_AUTOTUNE_PRECISION_LO", 0.5,
                          "Precision below which raise-threshold is suggested."),
        SettingDescriptor("WATCH_AUTOTUNE_PRECISION_HI", "float",
                          "WATCH_AUTOTUNE_PRECISION_HI", 0.9,
                          "Precision above which lower-threshold is suggested."),
        SettingDescriptor("WATCH_AUTOTUNE_PRECISION_TARGET", "float",
                          "WATCH_AUTOTUNE_PRECISION_TARGET", 0.7,
                          "Target precision for bisect threshold search."),
        SettingDescriptor("WATCH_AUTOTUNE_SKIP_WEIGHT", "float",
                          "WATCH_AUTOTUNE_SKIP_WEIGHT", 0.25,
                          "Weight of skip signals relative to bad feedback."),
        SettingDescriptor("WATCH_AUTOTUNE_LOOKBACK_DAYS", "int",
                          "WATCH_AUTOTUNE_LOOKBACK_DAYS", 30,
                          "Days of history to consider for autotune stats."),
        SettingDescriptor("WATCH_AUTOTUNE_REJECT_COOLDOWN_HOURS", "float",
                          "WATCH_AUTOTUNE_REJECT_COOLDOWN_HOURS", 168.0,
                          "Hours to wait before re-suggesting after rejection."),
        SettingDescriptor("WATCH_AUTOTUNE_AUTO_RUN", "bool",
                          "WATCH_AUTOTUNE_AUTO_RUN", False,
                          "Automatically generate suggestions on schedule."),
        # --- Rule Recommendation (new-rule suggestions from feedback) ---------
        SettingDescriptor("WATCH_RECOMMENDATION_ENABLED", "bool",
                          "WATCH_RECOMMENDATION_ENABLED", False,
                          "Enable rule recommendation generation."),
        SettingDescriptor("WATCH_RECOMMENDATION_UNCOVERED_ENABLED", "bool",
                          "WATCH_RECOMMENDATION_UNCOVERED_ENABLED", False,
                          "Enable uncovered-trend source (NOT IMPLEMENTED)."),
        SettingDescriptor("WATCH_RECOMMENDATION_MIN_SEED_FEEDBACK", "int",
                          "WATCH_RECOMMENDATION_MIN_SEED_FEEDBACK", 3,
                          "Minimum good-feedback hits to form a candidate."),
        SettingDescriptor("WATCH_RECOMMENDATION_NGRAM_MIN", "int",
                          "WATCH_RECOMMENDATION_NGRAM_MIN", 2,
                          "Minimum n-gram size for keyword extraction."),
        SettingDescriptor("WATCH_RECOMMENDATION_NGRAM_MAX", "int",
                          "WATCH_RECOMMENDATION_NGRAM_MAX", 4,
                          "Maximum n-gram size for keyword extraction."),
        SettingDescriptor("WATCH_RECOMMENDATION_LOOKBACK_DAYS", "int",
                          "WATCH_RECOMMENDATION_LOOKBACK_DAYS", 30,
                          "Days of history for recommendation seed."),
        SettingDescriptor("WATCH_RECOMMENDATION_DISMISS_COOLDOWN_DAYS", "float",
                          "WATCH_RECOMMENDATION_DISMISS_COOLDOWN_DAYS", 14.0,
                          "Days before a dismissed signature can be re-suggested."),
        SettingDescriptor("WATCH_RECOMMENDATION_MAX_CANDIDATES", "int",
                          "WATCH_RECOMMENDATION_MAX_CANDIDATES", 20,
                          "Maximum candidates per refresh run."),
        # --- A/B Testing (experiments) ----------------------------------------
        SettingDescriptor("WATCH_EXPERIMENTS_ENABLED", "bool",
                          "WATCH_EXPERIMENTS_ENABLED", False,
                          "Enable A/B testing for watch rules."),
        SettingDescriptor("WATCH_EXPERIMENTS_MIN_HITS", "int",
                          "WATCH_EXPERIMENTS_MIN_HITS", 30,
                          "Minimum hits per variant for sample_size_sufficient."),
        SettingDescriptor("WATCH_EXPERIMENTS_SPLIT_SEED", "int",
                          "WATCH_EXPERIMENTS_SPLIT_SEED", 0,
                          "Salt for traffic split hash (stable variant assignment)."),
        SettingDescriptor("WATCH_EXPERIMENTS_MAX_PER_RULE", "int",
                          "WATCH_EXPERIMENTS_MAX_PER_RULE", 1,
                          "Max concurrent running experiments per rule_name."),
    ]
    return {d.key: d for d in items}


REGISTRY: Dict[str, SettingDescriptor] = _build_registry()


# ---------------------------------------------------------------------------
# Coercion helpers
# ---------------------------------------------------------------------------


def coerce_value(raw: Any, value_type: ValueType) -> Any:
    """Coerce a stored / env string to its typed Python value.

    Raises :class:`ValueError` on type mismatch — callers in the API
    layer convert that to a 422 response.
    """
    if value_type == "int":
        if isinstance(raw, bool):
            raise ValueError("bool is not a valid int")
        return int(raw)
    if value_type == "float":
        if isinstance(raw, bool):
            raise ValueError("bool is not a valid float")
        return float(raw)
    if value_type == "str":
        return "" if raw is None else str(raw)
    if value_type == "bool":
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, (int, float)):
            return bool(raw)
        text = str(raw).strip().lower()
        if text in {"1", "true", "yes", "y", "on"}:
            return True
        if text in {"0", "false", "no", "n", "off", ""}:
            return False
        raise ValueError(f"cannot coerce to bool: {raw!r}")
    if value_type == "json":
        if isinstance(raw, (list, dict)):
            return raw
        return json.loads(raw)
    raise ValueError(f"unsupported value_type: {value_type!r}")


def encode_value(value: Any, value_type: ValueType) -> str:
    """Serialize a typed value to its stored string form."""
    if value_type == "json":
        return json.dumps(value, ensure_ascii=False)
    if value_type == "bool":
        return "1" if value else "0"
    return "" if value is None else str(value)


def mask_value(value: Any) -> str:
    """Mask a sensitive value for API responses / logs."""
    text = "" if value is None else str(value)
    if not text:
        return ""
    if len(text) <= 4:
        return "****"
    return "****" + text[-4:]


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


class SettingsService:
    """Process-singleton hot-update layer for tuning parameters.

    Construction is cheap; the cache is loaded lazily on first read so
    test fixtures can spin one up without a real DB. Subscribers are
    invoked synchronously after a successful set — they should be fast
    (build a new dataclass, swap an attribute) and tolerate concurrent
    set calls.
    """

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._lock = threading.RLock()
        self._cache: Optional[Dict[str, str]] = None
        self._cache_types: Dict[str, str] = {}
        self._subscribers: List[SubscriberCallback] = []
        # env snapshot taken on first load; subsequent env changes are
        # ignored so behaviour is deterministic during a process lifetime
        self._env_snapshot: Dict[str, str] = {}

    # ----- public read API --------------------------------------------------

    def get(self, key: str, *, raise_missing: bool = True) -> Any:
        """Return resolved typed value for ``key``."""
        resolved = self.get_resolved(key, raise_missing=raise_missing)
        if resolved is _MISSING:  # type: ignore[comparison-overlap]
            return None
        assert isinstance(resolved, SettingValue)
        return resolved.value

    def get_resolved(
        self, key: str, *, raise_missing: bool = True
    ) -> SettingValue:
        """Return a :class:`SettingValue` describing source + value."""
        descriptor = self._require_descriptor(key)
        with self._lock:
            self._ensure_loaded_locked()
            assert self._cache is not None
            if key in self._cache:
                raw = self._cache[key]
                source = "db"
            elif descriptor.env_key and self._env_snapshot.get(descriptor.env_key, "") != "":
                raw = self._env_snapshot[descriptor.env_key]
                source = "env"
            else:
                raw = encode_value(descriptor.default, descriptor.value_type)
                source = "default"
        try:
            value = coerce_value(raw, descriptor.value_type)
        except (ValueError, TypeError) as exc:
            if raise_missing:
                raise SettingsError(
                    f"setting {key!r} has invalid stored value: {exc}"
                ) from exc
            value = descriptor.default
            source = "default"
        return SettingValue(
            key=key,
            value=value,
            value_type=descriptor.value_type,
            source=source,
            sensitive=descriptor.sensitive,
        )

    def list_resolved(self) -> List[SettingValue]:
        """Return resolved entries for every registered key."""
        return [self.get_resolved(k) for k in REGISTRY]

    # ----- public write API -------------------------------------------------

    def set(self, key: str, value: Any, *, user: Optional[str] = None) -> SettingValue:
        """Persist ``value`` for ``key`` and notify subscribers."""
        descriptor = self._require_descriptor(key)
        try:
            typed = coerce_value(value, descriptor.value_type)
        except (ValueError, TypeError) as exc:
            raise SettingsError(
                f"invalid value for {key!r}: {exc}"
            ) from exc
        encoded = encode_value(typed, descriptor.value_type)
        now = datetime.now(tz=timezone.utc).isoformat()
        subscribers_snapshot: List[SubscriberCallback]
        with self._lock:
            self._ensure_loaded_locked()
            assert self._cache is not None
            self._write_row_locked(key, encoded, descriptor.value_type, now, user)
            self._cache[key] = encoded
            self._cache_types[key] = descriptor.value_type
            subscribers_snapshot = list(self._subscribers)
        for callback in subscribers_snapshot:
            try:
                callback(key, typed)
            except Exception:  # noqa: BLE001 - subscriber must not break writes
                logger.exception("SettingsService subscriber failed for key=%s", key)
        return SettingValue(
            key=key,
            value=typed,
            value_type=descriptor.value_type,
            source="db",
            sensitive=descriptor.sensitive,
        )

    def reset(self, key: str, *, user: Optional[str] = None) -> SettingValue:
        """Remove the DB override; resolved value falls back to env / default."""
        descriptor = self._require_descriptor(key)
        with self._lock:
            self._ensure_loaded_locked()
            assert self._cache is not None
            self._delete_row_locked(key)
            self._cache.pop(key, None)
            self._cache_types.pop(key, None)
            subscribers_snapshot = list(self._subscribers)
        resolved = self.get_resolved(key)
        for callback in subscribers_snapshot:
            try:
                callback(key, resolved.value)
            except Exception:  # noqa: BLE001
                logger.exception("SettingsService reset subscriber failed for key=%s", key)
        return resolved

    # ----- subscriber API ---------------------------------------------------

    def subscribe(self, callback: SubscriberCallback) -> None:
        with self._lock:
            self._subscribers.append(callback)

    def unsubscribe(self, callback: SubscriberCallback) -> None:
        with self._lock:
            try:
                self._subscribers.remove(callback)
            except ValueError:
                pass

    # ----- test seam --------------------------------------------------------

    def reload(self) -> None:
        """Drop the cached snapshot — next read re-fetches from DB + env."""
        with self._lock:
            self._cache = None
            self._cache_types.clear()
            self._env_snapshot.clear()

    # ----- internals --------------------------------------------------------

    @staticmethod
    def _require_descriptor(key: str) -> SettingDescriptor:
        descriptor = REGISTRY.get(key)
        if descriptor is None:
            raise SettingsKeyError(f"unknown setting key: {key!r}")
        return descriptor

    def _ensure_loaded_locked(self) -> None:
        if self._cache is not None:
            return
        cache: Dict[str, str] = {}
        types: Dict[str, str] = {}
        try:
            conn = sqlite3.connect(self._db_path)
            try:
                rows = conn.execute(
                    "SELECT key, value, value_type FROM web_admin_setting"
                ).fetchall()
            finally:
                conn.close()
            for key, value, value_type in rows:
                if key in REGISTRY:
                    cache[str(key)] = "" if value is None else str(value)
                    types[str(key)] = str(value_type)
        except sqlite3.OperationalError as exc:
            # Table missing → treat as empty; init_db will create it.
            logger.debug("SettingsService: DB load skipped (%s)", exc)
        self._cache = cache
        self._cache_types = types
        # Snapshot env now so reads remain deterministic.
        self._env_snapshot = {
            d.env_key: os.getenv(d.env_key, "") or ""
            for d in REGISTRY.values()
            if d.env_key
        }

    def _write_row_locked(
        self,
        key: str,
        value: str,
        value_type: str,
        updated_at: str,
        user: Optional[str],
    ) -> None:
        conn = sqlite3.connect(self._db_path, isolation_level=None)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO web_admin_setting
                    (key, value, value_type, updated_at, updated_by)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    value_type = excluded.value_type,
                    updated_at = excluded.updated_at,
                    updated_by = excluded.updated_by
                """,
                (key, value, value_type, updated_at, user),
            )
            conn.execute("COMMIT")
        finally:
            conn.close()

    def _delete_row_locked(self, key: str) -> None:
        conn = sqlite3.connect(self._db_path, isolation_level=None)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM web_admin_setting WHERE key = ?", (key,))
            conn.execute("COMMIT")
        finally:
            conn.close()


class SettingsError(RuntimeError):
    """Generic settings layer error (invalid value, missing row, ...)."""


class SettingsKeyError(SettingsError):
    """Raised when a caller addresses a key not in the registry."""


__all__ = [
    "REGISTRY",
    "SettingDescriptor",
    "SettingValue",
    "SettingsError",
    "SettingsKeyError",
    "SettingsService",
    "ValueType",
    "coerce_value",
    "encode_value",
    "mask_value",
]
