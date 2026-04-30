"""Shared lottery profile loader for GUI / CLI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Mapping

from .settings import (
    LotterySettings,
    build_lottery_settings_from_mapping,
    get_settings,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOTTERY_PROFILE_PATH = PROJECT_ROOT / "user_data" / "lottery_profile.json"
LOTTERY_PROFILE_SCHEMA_VERSION = 1


def _default_settings(defaults: LotterySettings | None = None) -> LotterySettings:
    return defaults or get_settings().lottery


def default_lottery_profile(defaults: LotterySettings | None = None) -> dict:
    settings = _default_settings(defaults)
    return {
        "schema_version": LOTTERY_PROFILE_SCHEMA_VERSION,
        "run": {
            "mode": settings.run_mode,
            "topics": settings.topics,
            "time_minutes": settings.time_minutes,
        },
        "reply": {
            "mode": settings.reply_mode,
            "include_keywords": list(settings.include_keywords),
            "exclude_keywords": list(settings.exclude_keywords),
            "context_replies": settings.context_replies,
            "min_existing_replies": settings.min_existing_replies,
            "max_per_run": settings.max_per_run,
        },
        "browse": {
            "recent_window_days": settings.recent_window_days,
            "include_existing": settings.include_existing,
            "wait": {
                "enabled": settings.wait_enabled,
                "min_seconds": settings.wait_min_seconds,
                "max_seconds": settings.wait_max_seconds,
            },
        },
        "network": {
            "proxy": settings.proxy,
        },
        "categories": list(settings.categories),
        "state": {
            "dir": settings.state_dir,
        },
    }


def normalize_lottery_profile(
    raw: Mapping | None,
    defaults: LotterySettings | None = None,
) -> dict:
    settings = build_lottery_settings_from_mapping(raw or {}, defaults=_default_settings(defaults))
    return default_lottery_profile(settings)


def load_lottery_profile(
    path: str | Path | None = None,
    *,
    create_if_missing: bool = False,
    defaults: LotterySettings | None = None,
) -> dict:
    profile_path = Path(path) if path is not None else LOTTERY_PROFILE_PATH
    if not profile_path.exists():
        profile = default_lottery_profile(defaults)
        if create_if_missing:
            save_lottery_profile(profile, path=profile_path, defaults=defaults)
        return profile

    try:
        raw = json.loads(profile_path.read_text(encoding="utf-8"))
    except Exception:
        raw = {}
    return normalize_lottery_profile(raw if isinstance(raw, Mapping) else {}, defaults=defaults)


def save_lottery_profile(
    profile: Mapping,
    *,
    path: str | Path | None = None,
    defaults: LotterySettings | None = None,
) -> dict:
    profile_path = Path(path) if path is not None else LOTTERY_PROFILE_PATH
    normalized = normalize_lottery_profile(profile, defaults=defaults)
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = profile_path.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp_path.replace(profile_path)
    return normalized
