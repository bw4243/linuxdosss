"""Persistence and normalization for Web Admin watch sources.

Web Admin stores source configuration outside ``watch_profile.json`` so the
GUI profile remains unchanged.  Phase 2 Wave 2 upgrades the persisted shape
from the legacy raw-string wrapper::

    {"raw": "latest,tag:deals"}

to schema v2::

    {
      "schema_version": 2,
      "sources": [
        {"raw": "latest", "enabled": true, "interval_minutes": 5},
        {"raw": "tag:deals", "enabled": false}
      ]
    }

The public helpers keep the old ``load_sources_config`` /
``save_sources_config`` API for callers that only need the enabled raw
expression, while new code can work with :class:`WatchSourcesProfile`.
Invalid files fail open by returning ``None`` so callers can fall back to
env/default settings.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

logger = logging.getLogger(__name__)

SOURCES_SCHEMA_VERSION = 2


@dataclass(frozen=True)
class WatchSourceConfig:
    """One configured source entry in the Web Admin profile."""

    raw: str
    enabled: bool = True
    interval_minutes: Optional[int] = None

    def __post_init__(self) -> None:
        raw = str(self.raw or "").strip()
        if not raw:
            raise ValueError("source raw cannot be empty")
        interval = self.interval_minutes
        if interval is not None and int(interval) < 1:
            raise ValueError("source interval_minutes must be >= 1")
        object.__setattr__(self, "raw", raw)
        object.__setattr__(self, "enabled", bool(self.enabled))
        object.__setattr__(
            self,
            "interval_minutes",
            None if interval is None else int(interval),
        )

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"raw": self.raw, "enabled": self.enabled}
        if self.interval_minutes is not None:
            payload["interval_minutes"] = self.interval_minutes
        return payload


@dataclass(frozen=True)
class WatchSourcesProfile:
    """Persisted Web Admin source profile."""

    schema_version: int
    sources: tuple[WatchSourceConfig, ...]

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "sources": [source.to_payload() for source in self.sources],
        }

    def enabled_raw(self) -> str:
        return build_enabled_raw(self.sources)

    def interval_map(self) -> dict[str, int]:
        return build_interval_map(self.sources)


DEFAULT_SOURCES_PROFILE = WatchSourcesProfile(
    schema_version=SOURCES_SCHEMA_VERSION,
    sources=(WatchSourceConfig("latest"),),
)


def profile_from_raw(raw: Optional[str]) -> WatchSourcesProfile:
    """Build a v2 profile from a comma-separated legacy raw expression."""
    text = (raw or "").strip() or "latest"
    entries = tuple(
        WatchSourceConfig(part.strip())
        for part in text.split(",")
        if part.strip()
    )
    return WatchSourcesProfile(
        schema_version=SOURCES_SCHEMA_VERSION,
        sources=entries or DEFAULT_SOURCES_PROFILE.sources,
    )


def profile_from_sources(
    sources: Sequence[WatchSourceConfig | dict[str, Any]],
) -> WatchSourcesProfile:
    """Build a v2 profile from entry objects or dictionaries."""
    entries: list[WatchSourceConfig] = []
    for source in sources:
        if isinstance(source, WatchSourceConfig):
            entries.append(source)
            continue
        if not isinstance(source, dict):
            raise ValueError("source entry must be an object")
        entries.append(
            WatchSourceConfig(
                raw=str(source.get("raw", "")),
                enabled=bool(source.get("enabled", True)),
                interval_minutes=_optional_int(source.get("interval_minutes")),
            )
        )
    if not entries:
        raise ValueError("sources must contain at least one entry")
    return WatchSourcesProfile(
        schema_version=SOURCES_SCHEMA_VERSION,
        sources=tuple(entries),
    )


def parse_sources_payload(payload: Any) -> WatchSourcesProfile:
    """Parse raw/v1/v2 source payloads into a normalized v2 profile."""
    if isinstance(payload, WatchSourcesProfile):
        return payload
    if isinstance(payload, str):
        return profile_from_raw(payload)
    if not isinstance(payload, dict):
        raise ValueError("sources payload must be an object or raw string")
    if "sources" in payload:
        sources = payload.get("sources")
        if not isinstance(sources, list):
            raise ValueError("sources must be a list")
        return profile_from_sources(sources)
    if "raw" in payload:
        raw = payload.get("raw")
        if not isinstance(raw, str):
            raise ValueError("raw must be a string")
        return profile_from_raw(raw)
    raise ValueError("sources payload must contain raw or sources")


def load_sources_profile(path: Optional[Path]) -> Optional[WatchSourcesProfile]:
    """Return the persisted source profile, or ``None`` if unavailable."""
    if path is None:
        return None
    p = Path(path)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return parse_sources_payload(data)
    except (json.JSONDecodeError, OSError, TypeError, ValueError) as exc:
        logger.warning("watch sources config invalid at %s: %s", p, exc)
        return None


def load_sources_config(path: Optional[Path]) -> Optional[str]:
    """Return enabled raw source expression, or ``None`` if unavailable."""
    profile = load_sources_profile(path)
    if profile is None:
        return None
    return profile.enabled_raw()


def save_sources_profile(path: Path, profile: WatchSourcesProfile) -> None:
    """Atomically persist a normalized v2 source profile."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(profile.to_payload(), ensure_ascii=False, indent=2)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(payload, encoding="utf-8")
    tmp.replace(p)


def save_sources_config(path: Path, raw: str) -> None:
    """Atomically persist legacy raw input as a schema v2 profile."""
    save_sources_profile(path, profile_from_raw(raw))


def build_enabled_raw(sources: Iterable[WatchSourceConfig]) -> str:
    """Return comma-separated raw expression for enabled entries only."""
    return ",".join(source.raw for source in sources if source.enabled)


def build_interval_map(sources: Iterable[WatchSourceConfig]) -> dict[str, int]:
    """Return ``source_key -> interval`` for enabled entries with explicit intervals."""
    interval_map: dict[str, int] = {}
    for entry in sources:
        if not entry.enabled or entry.interval_minutes is None:
            continue
        for key in _keys_for_raw(entry.raw):
            interval_map[key] = entry.interval_minutes
    return interval_map


def _keys_for_raw(raw: str) -> list[str]:
    try:
        from ai_comment_core.monitor_source_parser import parse_sources

        return [source.key for source in parse_sources(raw)]
    except Exception as exc:  # noqa: BLE001 - invalid entries are rejected elsewhere
        logger.debug("watch sources: failed to derive key for %r: %s", raw, exc)
        return []


def _optional_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    return int(value)


__all__ = [
    "DEFAULT_SOURCES_PROFILE",
    "SOURCES_SCHEMA_VERSION",
    "WatchSourceConfig",
    "WatchSourcesProfile",
    "build_enabled_raw",
    "build_interval_map",
    "load_sources_config",
    "load_sources_profile",
    "parse_sources_payload",
    "profile_from_raw",
    "profile_from_sources",
    "save_sources_config",
    "save_sources_profile",
]
