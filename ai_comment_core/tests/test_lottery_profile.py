from __future__ import annotations

from ai_comment_core.lottery_profile import default_lottery_profile, normalize_lottery_profile


def test_default_lottery_profile_uses_blank_proxy():
    profile = default_lottery_profile()

    assert profile["network"]["proxy"] == ""


def test_normalize_lottery_profile_preserves_explicit_blank_proxy():
    normalized = normalize_lottery_profile({"network": {"proxy": ""}})

    assert normalized["network"]["proxy"] == ""


def test_normalize_lottery_profile_preserves_review_reply_mode():
    normalized = normalize_lottery_profile({"reply": {"mode": "review"}})

    assert normalized["reply"]["mode"] == "review"
