from __future__ import annotations

from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _source() -> str:
    root = _repo_root()
    return "\n".join(
        [
            (root / "linux_do_gui.py").read_text(encoding="utf-8"),
            (root / "linux_do_gui_lottery_tab.py").read_text(encoding="utf-8"),
        ]
    )


def test_gui_visible_copy_uses_general_ai_reply():
    src = _source()
    assert "通用AI回复" in src
    assert "开始通用AI" in src
    assert "启用通用AI回复" in src


def test_review_mode_is_available_and_persisted():
    src = _source()
    assert 'runtime_override in {"off", "dry_run", "review", "live"}' in src
    assert 'value="review"' in src
    assert '"mode": "review"' in src or '"review"' in src


def test_gui_filters_out_lottery_topics_for_general_reply():
    src = _source()
    assert "def _filter_topics_for_ai_reply" in src
    assert "excluded_lottery_topic" in src
    assert "_excluded_lottery_keywords" in src
    assert "命中抽奖/福利关键词" in src


def test_gui_review_mode_saves_draft_without_browser_publish():
    src = _source()
    assert "_save_ai_review_draft" in src
    assert "save_gui_review_draft" in src
    review_pos = src.index('ai_mode == "review"')
    live_pos = src.index('ai_mode == "live"')
    do_reply_pos = src.index("s.do_reply(reply_content)")
    assert review_pos < live_pos < do_reply_pos
    review_block = src[review_pos:live_pos]
    assert "s.do_reply(" not in review_block
    assert 'reply_policy="general"' in src


def test_source_category_is_carried_to_topic_metadata():
    src = _source()
    assert "_topic_with_source_category" in src
    assert "_source_category" in src
