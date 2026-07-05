"""Regression guard for lottery GUI monitor semantics.

Importing ``linux_do_gui`` would pull Tk/browser dependencies at test time,
so these checks pin the source text instead.
"""

from __future__ import annotations

from pathlib import Path


def _gui_source() -> str:
    """Concatenated source of the GUI module + its extracted helpers.

    The lottery tab body lives in ``linux_do_gui_lottery_tab`` and the
    runtime helpers in ``linux_do_gui_runtime``. Tests in this file
    string-match against the GUI surface as a whole, so we glue the
    relevant modules together to keep the regression checks meaningful
    after the extractions.
    """
    repo_root = Path(__file__).resolve().parents[2]
    parts = []
    for filename in (
        "linux_do_gui.py",
        "linux_do_gui_lottery_tab.py",
        "linux_do_gui_runtime.py",
    ):
        path = repo_root / filename
        assert path.exists(), f"{filename} not found at {path}"
        parts.append(path.read_text(encoding="utf-8"))
    return "\n".join(parts)


def test_general_reply_endless_mode_is_labeled_as_monitor():
    source = _gui_source()
    assert 'text="新帖监控"' in source
    assert 'value="endless"' in source
    assert "抽奖/福利类已屏蔽" in source


def test_lottery_run_session_reports_monitor_mode_and_waits_for_next_check():
    source = _gui_source()
    assert "运行模式: 新帖监控 (手动停止)" in source
    assert "开始监控" in source
    assert "等待下一次新帖检查..." in source


def test_lottery_browse_cat_uses_new_topic_monitor_branch():
    source = _gui_source()
    assert "def _is_lottery_monitor_mode" in source
    assert "def _browse_cat_new_topics_only" in source
    assert "尚未回复的帖子（包含启动前已有帖子）" in source
    assert "待处理候选帖子" in source
    assert "return s._browse_cat_new_topics_only(cat, topics)" in source


def test_lottery_monitor_includes_existing_recent_posts_by_default():
    source = _gui_source()
    assert '"lottery_monitor_include_existing": True' in source
    assert "s._topic_replied_in_history(topic)" in source
    assert "已排除跨运行已回复帖子" in source


def test_legacy_lottery_monitor_state_is_ignored_when_backfilling_recent_window():
    source = _gui_source()
    assert "def _load_lottery_monitor_state" in source
    assert "def _save_lottery_monitor_state" in source
    assert "s._load_lottery_monitor_state()" in source
    assert "已忽略旧的新帖基线状态" in source


def test_lottery_monitor_uses_ai_max_per_run_limit():
    source = _gui_source()
    assert 's.cfg.get("ai_reply_max_per_run")' in source


def test_lottery_max_per_run_ends_current_round_instead_of_stopping_session():
    source = _gui_source()
    assert "def _reset_ai_reply_round_state" in source
    assert "manager.reset_run_counter()" in source
    assert "结束当前轮次；" in source
    assert "等待一段时间后进入下一轮新帖检查。" in source
    assert "本轮回复额度已用尽，等待下一轮新帖检查..." in source
    assert "def _wait_before_next_monitor_round" in source


def test_lottery_monitor_retriable_skip_keeps_topic_pending():
    source = _gui_source()
    assert "def _should_retry_ai_skip" in source
    assert 'manager_review_reason in {"insufficient_replies", "no_existing_replies"}' in source
    assert "保留待处理状态，下一轮继续尝试" in source

    browse_block = source[source.index("def _browse_selected_topics"): source.index("def _browse_cat_new_topics_only")]
    assert browse_block.index("browse_ok = s.browse_topic(topic)") < browse_block.index("seen_keys.add(topic_key)")


def test_lottery_bot_is_constructed_with_monitor_flag():
    source = _gui_source()
    assert "lottery_mode=True" in source
