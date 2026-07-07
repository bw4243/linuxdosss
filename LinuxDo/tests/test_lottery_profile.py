from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from LinuxDo.linuxdo.lottery_profile import (
    default_lottery_profile,
    load_lottery_profile,
    normalize_lottery_profile,
    save_lottery_profile,
)
from LinuxDo.linuxdo.settings import get_settings


def test_default_lottery_profile_uses_settings_defaults():
    profile = default_lottery_profile()
    settings = get_settings().lottery
    assert profile["run"]["mode"] == settings.run_mode
    assert profile["reply"]["max_per_run"] == settings.max_per_run
    assert profile["network"]["proxy"] == ""
    assert settings.proxy == ""
    assert profile["state"]["dir"] == settings.state_dir


def test_normalize_lottery_profile_accepts_csv_like_inputs():
    normalized = normalize_lottery_profile(
        {
            "run": {"mode": "topics", "topics": "9"},
            "reply": {
                "mode": "live",
                "include_keywords": "抽奖,免费",
                "exclude_keywords": ["结束", "已开奖"],
                "context_replies": "4",
                "min_existing_replies": "6",
                "max_per_run": "7",
            },
            "browse": {
                "recent_window_days": "0.5",
                "include_existing": False,
                "wait": {"enabled": False, "min_seconds": "2", "max_seconds": "4"},
            },
            "network": {"proxy": "127.0.0.1:9000"},
            "categories": ["/c/welfare/36", "/c/resource/14"],
            "state": {"dir": "dev_data/test-cli"},
        }
    )
    assert normalized["run"]["mode"] == "topics"
    assert normalized["run"]["topics"] == 9
    assert normalized["reply"]["include_keywords"] == ["抽奖", "免费"]
    assert normalized["reply"]["exclude_keywords"] == ["结束", "已开奖"]
    assert normalized["browse"]["recent_window_days"] == 0.5
    assert normalized["browse"]["wait"]["enabled"] is False
    assert normalized["state"]["dir"] == "dev_data/test-cli"


def test_normalize_lottery_profile_preserves_explicit_blank_proxy():
    normalized = normalize_lottery_profile({"network": {"proxy": ""}})

    assert normalized["network"]["proxy"] == ""


def test_normalize_lottery_profile_preserves_review_reply_mode():
    normalized = normalize_lottery_profile({"reply": {"mode": "review"}})

    assert normalized["reply"]["mode"] == "review"


def test_save_and_load_lottery_profile_roundtrip(tmp_path: Path):
    profile_path = tmp_path / "lottery_profile.json"
    saved = save_lottery_profile(
        {
            "run": {"mode": "time", "time_minutes": 45},
            "categories": ["/c/welfare/36"],
            "state": {"dir": "dev_data/custom"},
        },
        path=profile_path,
    )
    loaded = load_lottery_profile(profile_path)
    assert profile_path.exists()
    assert loaded == saved
    assert loaded["run"]["mode"] == "time"
    assert loaded["run"]["time_minutes"] == 45
    assert loaded["state"]["dir"] == "dev_data/custom"
