"""Watch schedule profile (P3-4).

Persistence and validation for the user-editable watch scheduling
parameters. The GUI saves them explicitly (no autosave); the runner /
service picks them up at :meth:`WatchService.start` time and again at
``restart`` so the contract "运行中修改需重启生效" stays simple.

The profile lives in its own JSON file (parallel to the existing
``lottery_profile.json``) so:

- writes are atomic via ``tmp.replace``;
- ``schema_version`` lets us evolve the shape in later sprints
  without dragging GUI settings or lottery profile along;
- the data model is tiny and self-describing — no external deps.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Mapping, Optional

logger = logging.getLogger(__name__)

SCHEDULE_MIN = 1
SCHEDULE_MAX = 1440  # one day, sanity-cap so a typo cannot park watch indefinitely
PROFILE_SCHEMA_VERSION = 1


class WatchProfileError(ValueError):
    """Raised on invalid profile payloads (bad type / out-of-range minutes)."""


def validate_interval_minutes(value: Any, label: str) -> int:
    """Coerce ``value`` to ``int`` and verify it is within ``[1, 1440]``.

    The GUI passes raw ``StringVar`` payloads; coercion lives here so
    the same validation runs whether the call came from the user
    pressing "保存调度" or from a programmatic restore that just
    loaded JSON off disk.
    """
    if isinstance(value, bool):
        # ``bool`` is an ``int`` subclass — explicitly reject so the GUI
        # cannot accidentally store ``True`` / ``False`` as a minute count.
        raise WatchProfileError(f"{label} 必须是整数，收到 bool")
    try:
        coerced = int(value)
    except (TypeError, ValueError) as exc:
        raise WatchProfileError(f"{label} 必须是整数（1..{SCHEDULE_MAX}）") from exc
    if not (SCHEDULE_MIN <= coerced <= SCHEDULE_MAX):
        raise WatchProfileError(
            f"{label} 取值必须在 {SCHEDULE_MIN}..{SCHEDULE_MAX} 之间，收到 {coerced}"
        )
    return coerced


@dataclass(frozen=True)
class WatchSchedule:
    """User-facing scheduling knobs for the watch loop."""

    scan_interval_minutes: int = 10
    batch_push_interval_minutes: int = 60

    def __post_init__(self) -> None:
        validate_interval_minutes(
            self.scan_interval_minutes, "scan_interval_minutes"
        )
        validate_interval_minutes(
            self.batch_push_interval_minutes, "batch_push_interval_minutes"
        )

    @property
    def scan_interval_seconds(self) -> float:
        return float(self.scan_interval_minutes) * 60.0

    @property
    def batch_push_interval_seconds(self) -> float:
        return float(self.batch_push_interval_minutes) * 60.0


@dataclass(frozen=True)
class WatchProfile:
    schema_version: int
    schedule: WatchSchedule

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "schedule": {
                "scan_interval_minutes": self.schedule.scan_interval_minutes,
                "batch_push_interval_minutes": self.schedule.batch_push_interval_minutes,
            },
        }


DEFAULT_PROFILE = WatchProfile(
    schema_version=PROFILE_SCHEMA_VERSION,
    schedule=WatchSchedule(),
)


def parse_profile_payload(payload: Mapping[str, Any]) -> WatchProfile:
    """Build a :class:`WatchProfile` from a JSON-shaped mapping.

    Missing fields fall back to defaults so a partially-populated file
    written by an older version still loads cleanly.
    """
    if not isinstance(payload, Mapping):
        raise WatchProfileError("watch profile payload 必须是对象")
    schedule_raw = payload.get("schedule") or {}
    if not isinstance(schedule_raw, Mapping):
        raise WatchProfileError("watch profile.schedule 必须是对象")
    scan_minutes = schedule_raw.get(
        "scan_interval_minutes", DEFAULT_PROFILE.schedule.scan_interval_minutes
    )
    push_minutes = schedule_raw.get(
        "batch_push_interval_minutes",
        DEFAULT_PROFILE.schedule.batch_push_interval_minutes,
    )
    schedule = WatchSchedule(
        scan_interval_minutes=validate_interval_minutes(scan_minutes, "scan_interval_minutes"),
        batch_push_interval_minutes=validate_interval_minutes(
            push_minutes, "batch_push_interval_minutes"
        ),
    )
    schema_version = payload.get("schema_version", PROFILE_SCHEMA_VERSION)
    try:
        schema_int = int(schema_version)
    except (TypeError, ValueError):
        schema_int = PROFILE_SCHEMA_VERSION
    return WatchProfile(schema_version=schema_int, schedule=schedule)


def load_watch_profile(path: Path) -> WatchProfile:
    """Read the profile from disk, falling back to defaults on miss."""
    p = Path(path)
    if not p.exists():
        return DEFAULT_PROFILE
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 — corrupt file should not break GUI
        logger.warning("watch profile %s unreadable: %s; using defaults", p, exc)
        return DEFAULT_PROFILE
    try:
        return parse_profile_payload(raw)
    except WatchProfileError as exc:
        logger.warning("watch profile %s invalid: %s; using defaults", p, exc)
        return DEFAULT_PROFILE


def save_watch_profile(profile: WatchProfile, path: Path) -> WatchProfile:
    """Atomically write the profile. Returns the persisted instance.

    Atomicity matters because the watch tab calls ``save`` from the Tk
    main loop on every "保存调度" click — a partial write must not
    leave behind a half-baked file the next session can't parse.
    """
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = profile.to_payload()
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)
    return profile


def replace_schedule(
    profile: WatchProfile,
    *,
    scan_interval_minutes: Optional[int] = None,
    batch_push_interval_minutes: Optional[int] = None,
) -> WatchProfile:
    """Return a copy of ``profile`` with the schedule fields updated.

    Convenience for the GUI save handler so it can stage the new
    schedule shape without manually rebuilding the dataclasses.
    """
    schedule = profile.schedule
    if scan_interval_minutes is not None:
        schedule = replace(
            schedule,
            scan_interval_minutes=validate_interval_minutes(
                scan_interval_minutes, "scan_interval_minutes"
            ),
        )
    if batch_push_interval_minutes is not None:
        schedule = replace(
            schedule,
            batch_push_interval_minutes=validate_interval_minutes(
                batch_push_interval_minutes, "batch_push_interval_minutes"
            ),
        )
    return WatchProfile(schema_version=profile.schema_version, schedule=schedule)


__all__ = [
    "DEFAULT_PROFILE",
    "PROFILE_SCHEMA_VERSION",
    "SCHEDULE_MAX",
    "SCHEDULE_MIN",
    "WatchProfile",
    "WatchProfileError",
    "WatchSchedule",
    "load_watch_profile",
    "parse_profile_payload",
    "replace_schedule",
    "save_watch_profile",
    "validate_interval_minutes",
]
