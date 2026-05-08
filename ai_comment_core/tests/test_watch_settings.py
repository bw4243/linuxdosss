"""Tests for WatchSettings parsing & AppSettings wiring (P0-1).

Sprint: GUI-native content-watch mode. WatchSettings is the runtime
configuration surface for the watch loop; field semantics are pinned
in Plans.md §5.1.

Coverage:
- defaults applied when env is empty
- env vars override defaults
- invalid int / float values raise from Config.from_env
- AppSettings._build wires the watch field
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator
from unittest.mock import patch

import pytest

from ai_comment_core.config import Config
from ai_comment_core.settings import AppSettings, WatchSettings, build_settings_for_test


# Env keys that drive WatchSettings. Cleared per test so leakage from the
# host shell (or another test) cannot mask a regression.
WATCH_ENV_KEYS = (
    "WATCH_SCAN_INTERVAL_MINUTES",
    "WATCH_BATCH_PUSH_INTERVAL_MINUTES",
    "WATCH_MAX_REPLIES_PER_TOPIC",
    "WATCH_DEDUP_COOLDOWN_HOURS",
    "WATCH_SCORE_TITLE_WEIGHT",
    "WATCH_SCORE_BODY_WEIGHT",
    "WATCH_SCORE_REPLY_WEIGHT",
    "WATCH_SCORE_AUTHOR_WEIGHT",
    "WATCH_DOWNGRADE_FAILURE_THRESHOLD",
    "WATCH_DOWNGRADE_RETRY_MINUTES",
    "WATCH_INSTANT_PUSH_SCORE_THRESHOLD",
    "WATCH_GENERIC_KEYWORDS",
    "WATCH_GENERIC_KEYWORD_FLOOR",
)


@contextmanager
def _clean_watch_env(**overrides: str) -> Iterator[None]:
    """Run with all WATCH_* env keys removed, then optionally set overrides.

    ``patch.dict(os.environ, ..., clear=False)`` does not remove keys, so
    we explicitly drop and restore the keys we care about. This isolates
    the test from whatever the developer happened to have exported.
    """
    saved: dict[str, str] = {}
    for key in WATCH_ENV_KEYS:
        if key in os.environ:
            saved[key] = os.environ.pop(key)
    try:
        with patch.dict(os.environ, overrides, clear=False):
            yield
    finally:
        for key in WATCH_ENV_KEYS:
            os.environ.pop(key, None)
        for key, value in saved.items():
            os.environ[key] = value


def _watch_from_env() -> WatchSettings:
    """Build WatchSettings via the real Config.from_env path.

    Uses ``build_settings_for_test`` so the lru_cache on ``get_settings``
    does not poison cross-test state.
    """
    cfg = Config.from_env()
    app = build_settings_for_test(cfg)
    return app.watch


class TestWatchSettingsDefaults:
    """Default values must be sane out of the box (Plans.md §5.1)."""

    def test_defaults_match_plan_md(self) -> None:
        with _clean_watch_env():
            watch = _watch_from_env()

        assert watch.scan_interval_minutes == 5
        assert watch.batch_push_interval_minutes == 30
        assert watch.max_replies_per_topic == 50
        assert watch.dedup_cooldown_hours == pytest.approx(24.0)
        assert watch.score_title_weight == pytest.approx(3.0)
        assert watch.score_body_weight == pytest.approx(1.5)
        assert watch.score_reply_weight == pytest.approx(1.0)
        assert watch.score_author_weight == pytest.approx(0.5)
        # Plans.md §7: 3-failure downgrade gate, 30-min API retry probe.
        assert watch.downgrade_failure_threshold == 3
        assert watch.downgrade_retry_minutes == 30
        assert watch.instant_push_score_threshold == pytest.approx(5.0)
        assert watch.generic_keywords == (
            "gpt",
            "ai",
            "llm",
            "model",
            "agent",
            "chatgpt",
            "claude",
            "deepseek",
            "gemini",
            "prompt",
            "token",
            "api",
        )
        assert watch.generic_keyword_floor == pytest.approx(4.0)


class TestWatchSettingsEnvOverride:
    """Env vars must override the defaults end-to-end."""

    def test_env_vars_propagate(self) -> None:
        overrides = {
            "WATCH_SCAN_INTERVAL_MINUTES": "10",
            "WATCH_BATCH_PUSH_INTERVAL_MINUTES": "60",
            "WATCH_MAX_REPLIES_PER_TOPIC": "0",  # 0 is allowed (skip replies)
            "WATCH_DEDUP_COOLDOWN_HOURS": "12.5",
            "WATCH_SCORE_TITLE_WEIGHT": "4.0",
            "WATCH_SCORE_BODY_WEIGHT": "2.0",
            "WATCH_SCORE_REPLY_WEIGHT": "1.25",
            "WATCH_SCORE_AUTHOR_WEIGHT": "0.0",
            "WATCH_DOWNGRADE_FAILURE_THRESHOLD": "5",
            "WATCH_DOWNGRADE_RETRY_MINUTES": "15",
            "WATCH_INSTANT_PUSH_SCORE_THRESHOLD": "7.5",
            "WATCH_GENERIC_KEYWORDS": "gpu, coupon",
            "WATCH_GENERIC_KEYWORD_FLOOR": "6.5",
        }
        with _clean_watch_env(**overrides):
            watch = _watch_from_env()

        assert watch.scan_interval_minutes == 10
        assert watch.batch_push_interval_minutes == 60
        assert watch.max_replies_per_topic == 0
        assert watch.dedup_cooldown_hours == pytest.approx(12.5)
        assert watch.score_title_weight == pytest.approx(4.0)
        assert watch.score_body_weight == pytest.approx(2.0)
        assert watch.score_reply_weight == pytest.approx(1.25)
        assert watch.score_author_weight == pytest.approx(0.0)
        assert watch.downgrade_failure_threshold == 5
        assert watch.downgrade_retry_minutes == 15
        assert watch.instant_push_score_threshold == pytest.approx(7.5)
        assert watch.generic_keywords == ("gpu", "coupon")
        assert watch.generic_keyword_floor == pytest.approx(6.5)


class TestWatchSettingsInvalidValues:
    """Bogus env vars must fail loudly, not silently fall back."""

    def test_zero_scan_interval_rejected(self) -> None:
        # min_val=1 — must reject 0.
        with _clean_watch_env(WATCH_SCAN_INTERVAL_MINUTES="0"):
            with pytest.raises(ValueError):
                Config.from_env()

    def test_negative_dedup_cooldown_rejected(self) -> None:
        # _validate_float_range with min_val=0.0 must reject negative.
        with _clean_watch_env(WATCH_DEDUP_COOLDOWN_HOURS="-1.0"):
            with pytest.raises(ValueError):
                Config.from_env()

    def test_non_numeric_score_weight_rejected(self) -> None:
        with _clean_watch_env(WATCH_SCORE_TITLE_WEIGHT="not-a-number"):
            with pytest.raises(ValueError):
                Config.from_env()

    def test_negative_generic_keyword_floor_rejected(self) -> None:
        with _clean_watch_env(WATCH_GENERIC_KEYWORD_FLOOR="-0.1"):
            with pytest.raises(ValueError):
                Config.from_env()


class TestAppSettingsWiring:
    """_build() must expose `watch` on AppSettings (the field is the contract)."""

    def test_app_settings_exposes_watch(self) -> None:
        with _clean_watch_env():
            cfg = Config.from_env()
            app = build_settings_for_test(cfg)

        assert isinstance(app, AppSettings)
        assert isinstance(app.watch, WatchSettings)
        # The frozen dataclass guards against accidental mutation by
        # the watch loop; sanity-check that contract here too.
        with pytest.raises(Exception):
            app.watch.scan_interval_minutes = 999  # type: ignore[misc]
