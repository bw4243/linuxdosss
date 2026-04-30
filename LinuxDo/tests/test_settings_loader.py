"""Tests for LinuxDo/linuxdo/settings.py (A1 — Plans.md)."""

from __future__ import annotations

import os
import sys
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from LinuxDo.linuxdo import settings as settings_mod
from LinuxDo.linuxdo.config import Config, cfg as _legacy_cfg
from LinuxDo.linuxdo.settings import (
    AiReplySettings,
    AppSettings,
    GuiSettings,
    LotterySettings,
    MonitoringSettings,
    PublisherSettings,
    ScraperSettings,
    build_settings_for_test,
    get_settings,
    reset_settings_cache,
    validate_ai_reply_prompt_template,
)


# ---------------------------------------------------------------------------
# prompt_template dry-run — mirrors c96c970
# ---------------------------------------------------------------------------


def test_prompt_template_accepts_valid_template():
    tpl = "Title={title} Content={content} Style={style_analysis} Max={max_length}"
    validate_ai_reply_prompt_template(tpl)  # should not raise


def test_prompt_template_rejects_missing_placeholder():
    tpl = "Title={title} Content={content}"  # missing style_analysis, max_length
    with pytest.raises(ValueError, match="缺少占位符"):
        validate_ai_reply_prompt_template(tpl)


def test_prompt_template_rejects_unescaped_braces():
    tpl = (
        '{title}{content}{style_analysis}{max_length}'
        ' example: {"style": "casual"}'
    )
    with pytest.raises(ValueError, match="未转义"):
        validate_ai_reply_prompt_template(tpl)


def test_prompt_template_accepts_escaped_braces():
    tpl = (
        '{title}{content}{style_analysis}{max_length}'
        ' example: {{"style": "casual"}}'
    )
    validate_ai_reply_prompt_template(tpl)  # should not raise


def test_prompt_template_accepts_extended_placeholders():
    tpl = (
        "{title}{content}{style_analysis}{max_length}"
        "{requirements_block}{replies_examples}{target_length_min}{target_length_max}{min_length}"
    )
    validate_ai_reply_prompt_template(tpl)  # should not raise


# ---------------------------------------------------------------------------
# AppSettings structure / frozen / subgroup independence
# ---------------------------------------------------------------------------


def test_get_settings_returns_appsettings():
    s = get_settings()
    assert isinstance(s, AppSettings)
    assert isinstance(s.scraper, ScraperSettings)
    assert isinstance(s.ai_reply, AiReplySettings)
    assert isinstance(s.publisher, PublisherSettings)
    assert isinstance(s.gui, GuiSettings)
    assert isinstance(s.monitoring, MonitoringSettings)
    assert isinstance(s.lottery, LotterySettings)


def test_get_settings_is_cached():
    reset_settings_cache()
    a = get_settings()
    b = get_settings()
    assert a is b


def test_appsettings_is_frozen():
    s = get_settings()
    with pytest.raises(FrozenInstanceError):
        s.scraper.base_url = "x"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        s.ai_reply.enabled = True  # type: ignore[misc]


def test_brush_and_ai_lottery_subsystems_are_independent():
    """Direction A (Plans.md PD-1): 刷帖/点赞 (gui, scraper) 和 AI 抽奖/回复 (ai_reply,
    monitoring) 必须能独立读，改其中一组不污染另一组。"""
    s = get_settings()
    # Swap in alternates and verify the other group unchanged
    brush_only = replace(s.scraper, headless=not s.scraper.headless)
    lottery_only = replace(s.ai_reply, enabled=not s.ai_reply.enabled)
    assert brush_only.headless != s.scraper.headless
    assert lottery_only.enabled != s.ai_reply.enabled
    # The original instance is unaffected
    assert s.scraper.headless == get_settings().scraper.headless
    assert s.ai_reply.enabled == get_settings().ai_reply.enabled


def test_gui_user_data_dir_reads_env(monkeypatch):
    monkeypatch.setenv("LINUXDO_USER_DATA_DIR", "/tmp/test-linuxdo-profile")
    s = build_settings_for_test(_legacy_cfg)
    assert s.gui.user_data_dir == "/tmp/test-linuxdo-profile"


def test_gui_user_data_dir_empty_when_unset(monkeypatch):
    monkeypatch.delenv("LINUXDO_USER_DATA_DIR", raising=False)
    s = build_settings_for_test(_legacy_cfg)
    assert s.gui.user_data_dir == ""


def test_environment_tag_propagates():
    s = get_settings()
    assert s.environment == _legacy_cfg.environment


def test_raw_escape_hatch_is_legacy_config():
    s = get_settings()
    assert s.raw is _legacy_cfg


def test_lottery_defaults_are_available():
    s = get_settings()
    assert s.lottery.run_mode == "endless"
    assert s.lottery.reply_mode in {"dry_run", "live"}
    assert s.lottery.state_dir == "dev_data"
    assert "/c/welfare/36" in s.lottery.categories
