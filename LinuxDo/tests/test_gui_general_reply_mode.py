from __future__ import annotations

import re
import importlib
from pathlib import Path
from types import SimpleNamespace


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
    runtime_src = (_repo_root() / "linux_do_gui_runtime.py").read_text(encoding="utf-8")
    assert "通用AI运行参数" in runtime_src


def test_review_mode_is_available_and_persisted():
    src = _source()
    assert 'runtime_override in {"off", "dry_run", "review"}' in src
    assert 'runtime_override in {"off", "dry_run", "review", "live"}' not in src
    assert 'value="review"' in src
    assert '"mode": "review"' in src or '"review"' in src


def test_gui_default_proxy_is_blank(monkeypatch):
    monkeypatch.syspath_prepend(str(_repo_root()))
    linux_do_gui = importlib.import_module("linux_do_gui")

    assert linux_do_gui.CFG["proxy"] == ""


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


def test_review_save_prepares_draft_storage_before_persisting():
    src = (_repo_root() / "linux_do_gui.py").read_text(encoding="utf-8")
    match = re.search(r"def _save_ai_review_draft\(s, topic, reply_content\):.*?(?=\n    def )", src, re.DOTALL)
    assert match, "_save_ai_review_draft helper is missing"
    body = match.group(0)
    assert "s._ensure_draft_storage_ready()" in body
    assert body.index("s._ensure_draft_storage_ready()") < body.index("_save_gui_review_draft(")


def test_draft_publish_uses_browser_composer_not_api_publisher():
    src = (_repo_root() / "linux_do_gui.py").read_text(encoding="utf-8")
    match = re.search(r"def _draft_publish\(s\):.*?(?=\n    def )", src, re.DOTALL)
    assert match, "_draft_publish helper is missing"
    body = match.group(0)
    assert "_publish_draft_via_browser" in body
    assert "mgr.publish_draft" not in body
    assert "_get_preview_manager" not in body


def test_browser_draft_publish_marks_review_draft_published_after_reply():
    src = (_repo_root() / "linux_do_gui.py").read_text(encoding="utf-8")
    match = re.search(r"def _publish_draft_via_browser\(s,.*?(?=\n    def )", src, re.DOTALL)
    assert match, "_publish_draft_via_browser helper is missing"
    body = match.group(0)
    do_reply_pos = body.index("bot.do_reply(")
    mark_pos = body.index("_mark_draft_published(")
    gate_pos = body.rfind("if not _live_publish_allowed():", 0, do_reply_pos)
    assert gate_pos != -1
    assert gate_pos < do_reply_pos
    assert do_reply_pos < mark_pos
    assert "browser_publish_failed" in body


def test_bot_review_save_prepares_storage_and_persists_draft(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(_repo_root()))
    linux_do_gui = importlib.import_module("linux_do_gui")

    logs = []
    saved = {}

    bot = linux_do_gui.Bot(
        {**linux_do_gui.CFG, "lottery_state_dir": str(tmp_path)},
        [],
        logs.append,
        enable_reply=True,
        ai_mode_override="review",
        lottery_mode=True,
    )

    monkeypatch.setattr(
        linux_do_gui,
        "_verify_ai_reply_schema",
        lambda _columns: SimpleNamespace(ok=True, error=""),
    )
    monkeypatch.setattr(linux_do_gui, "_init_storage_db", lambda: None)
    monkeypatch.setattr(linux_do_gui, "_DatabaseMigrator", None)
    monkeypatch.setattr(
        linux_do_gui,
        "_has_pending_review_draft",
        lambda *, topic_id, url: False,
    )

    def fake_save_gui_review_draft(**kwargs):
        saved.update(kwargs)
        return 123

    monkeypatch.setattr(linux_do_gui, "_save_gui_review_draft", fake_save_gui_review_draft)

    assert bot._save_ai_review_draft(
        {
            "id": 456,
            "url": "/t/example/456",
            "title": "示例标题",
            "_source_category": "资源荟萃",
        },
        "这是一条用于审批的通用 AI 草稿回复，长度足够。",
    ) is True

    assert saved["topic_id"] == 456
    assert saved["url"] == "https://linux.do/t/example/456"
    assert saved["title"] == "示例标题"
    assert saved["source_category"] == "资源荟萃"
    assert saved["draft"] == "这是一条用于审批的通用 AI 草稿回复，长度足够。"
    assert any("[review] 已保存待审草稿 post_id=123" in message for message in logs)


def test_source_category_is_carried_to_topic_metadata():
    src = _source()
    assert "_topic_with_source_category" in src
    assert "_source_category" in src


def test_general_ai_sanitizes_proxy_before_flushing_settings():
    src = (_repo_root() / "linux_do_gui.py").read_text(encoding="utf-8")
    match = re.search(r"def _start_lottery\(s\):.*?(?=\n    def )", src, re.DOTALL)
    assert match, "_start_lottery helper is missing"
    body = match.group(0)
    assert "s._sanitize_configured_proxy(" in body
    assert body.index("s._sanitize_configured_proxy(") < body.index("s._flush_gui_settings()")
    assert 'var_attr_name="ai_proxy_var"' in body
