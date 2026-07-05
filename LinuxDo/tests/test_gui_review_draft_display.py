from __future__ import annotations

from pathlib import Path


def _gui_source() -> str:
    return (Path(__file__).resolve().parents[2] / "linux_do_gui.py").read_text(encoding="utf-8")


def test_draft_tab_uses_review_drafts_with_source_category():
    src = _gui_source()
    assert "_list_review_drafts" in src
    assert "list_review_drafts" in src
    assert '"source_category"' in src
    assert 'text="版块"' in src
    assert "row.source_category" in src


def test_draft_row_shape_includes_url_and_category():
    src = _gui_source()
    assert "post_id, topic_id, url, source_category, title, draft, decided_at" in src
    assert "s._draft_rows[iid] = (post_id, topic_id, url, source_category, title, draft, decided_at)" in src
