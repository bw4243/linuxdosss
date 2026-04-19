"""D0e — ``ai_reply_storage`` facade tests.

The facade is a thin wrapper over ``storage.py`` whose *only*
non-trivial job is enforcing the dual-write contract in
``mark_draft_published``: writing ``ai_reply_decision='published'`` +
``ai_reply_status='replied'`` in one call so callers can't forget one
of the two columns (D0b incident).

Layered guards:
  * **Static** — ``TestFacadeSource`` reads ``ai_reply_storage.py`` and
    pins the dual-write structure. Always runs; cheap.
  * **Behavioural** — ``TestFacadeRuntime`` exercises the functions with
    the storage layer monkeypatched. Skipped when the full dependency
    chain (``config.py`` PEP 585 generics, ``curl_cffi``) isn't available.
"""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import patch

import pytest


def _facade_source_path() -> Path:
    return Path(__file__).resolve().parents[2] / "LinuxDo" / "linuxdo" / "ai_reply_storage.py"


class TestFacadeSource:
    """Static guards — run in any environment, no runtime imports."""

    def test_mark_draft_published_writes_both_columns(self):
        src = _facade_source_path().read_text(encoding="utf-8")
        match = re.search(
            r"def mark_draft_published\(.*?(?=\ndef |\Z)",
            src,
            re.DOTALL,
        )
        assert match, "mark_draft_published not defined in facade"
        body = match.group(0)
        assert '"published"' in body, "decision must be 'published'"
        assert '"replied"' in body, "status must be 'replied'"
        assert "_update_ai_reply_decision(" in body, (
            "facade must call the decision writer"
        )
        assert "_update_ai_reply_status(" in body, (
            "facade must call the status writer — this is the whole "
            "point of D0e: one place that enforces the dual-write."
        )

    def test_discard_draft_clears_draft_body(self):
        src = _facade_source_path().read_text(encoding="utf-8")
        match = re.search(r"def discard_draft\(.*?(?=\ndef |\Z)", src, re.DOTALL)
        assert match, "discard_draft not defined in facade"
        body = match.group(0)
        assert '"skipped"' in body
        assert "draft=None" in body, (
            "discard must null out the draft body so list_drafts "
            "won't re-surface it."
        )


try:
    from linuxdo import ai_reply_storage

    _runtime_ok = True
except Exception:
    _runtime_ok = False


@pytest.mark.skipif(
    not _runtime_ok,
    reason="runtime import of ai_reply_storage unavailable (deps / Python <3.9)",
)
class TestFacadeRuntime:
    def test_list_drafts_delegates(self):
        with patch.object(
            ai_reply_storage,
            "_fetch_drafted_posts",
            return_value=[(1, 2, "t", "d", 0)],
        ) as fetch:
            rows = ai_reply_storage.list_drafts(limit=25)

        fetch.assert_called_once_with(limit=25)
        assert rows == [(1, 2, "t", "d", 0)]

    def test_list_drafts_default_limit(self):
        with patch.object(
            ai_reply_storage, "_fetch_drafted_posts", return_value=[]
        ) as fetch:
            ai_reply_storage.list_drafts()

        fetch.assert_called_once_with(limit=50)

    def test_set_drafted_writes_decision_only(self):
        with patch.object(
            ai_reply_storage, "_update_ai_reply_decision", return_value=True
        ) as decision, patch.object(
            ai_reply_storage, "_update_ai_reply_status"
        ) as status:
            ok = ai_reply_storage.set_drafted(post_id=5, draft="body")

        assert ok is True
        decision.assert_called_once_with(5, "drafted", draft="body")
        status.assert_not_called()

    def test_mark_draft_published_writes_decision_then_status(self):
        calls = []
        with patch.object(
            ai_reply_storage,
            "_update_ai_reply_decision",
            side_effect=lambda *a, **kw: (calls.append(("decision", a, kw)), True)[1],
        ), patch.object(
            ai_reply_storage,
            "_update_ai_reply_status",
            side_effect=lambda *a, **kw: (calls.append(("status", a, kw)), True)[1],
        ):
            ok = ai_reply_storage.mark_draft_published(post_id=9, draft="body")

        assert ok is True
        assert [c[0] for c in calls] == ["decision", "status"]
        assert calls[0][1] == (9, "published")
        assert calls[0][2] == {"draft": "body"}
        assert calls[1][1] == (9, "replied", "body")

    def test_mark_draft_published_reports_decision_failure(self):
        with patch.object(
            ai_reply_storage, "_update_ai_reply_decision", return_value=False
        ), patch.object(
            ai_reply_storage, "_update_ai_reply_status", return_value=True
        ):
            assert (
                ai_reply_storage.mark_draft_published(post_id=9, draft="body")
                is False
            )

    def test_mark_draft_published_reports_status_failure(self):
        with patch.object(
            ai_reply_storage, "_update_ai_reply_decision", return_value=True
        ), patch.object(
            ai_reply_storage, "_update_ai_reply_status", return_value=False
        ):
            assert (
                ai_reply_storage.mark_draft_published(post_id=9, draft="body")
                is False
            )

    def test_mark_draft_published_attempts_status_even_when_decision_fails(self):
        """Both writes are attempted regardless. Aborting early on the
        first failure would leave the column that could write unwritten,
        which is also bad — log the dual failure and move on."""
        with patch.object(
            ai_reply_storage, "_update_ai_reply_decision", return_value=False
        ), patch.object(
            ai_reply_storage, "_update_ai_reply_status", return_value=True
        ) as status:
            ai_reply_storage.mark_draft_published(post_id=9, draft="body")
        status.assert_called_once()

    def test_discard_draft_writes_skipped_and_nulls_body(self):
        with patch.object(
            ai_reply_storage, "_update_ai_reply_decision", return_value=True
        ) as decision:
            ok = ai_reply_storage.discard_draft(post_id=11)

        assert ok is True
        decision.assert_called_once_with(11, "skipped", draft=None)


@pytest.mark.skipif(
    not _runtime_ok,
    reason="runtime import of ai_reply_storage unavailable (deps / Python <3.9)",
)
class TestVerifySchema:
    """D1x-a — schema preflight fail-fast for D1 evaluation scripts.

    Each test writes a real SQLite file through ``sqlite3`` directly
    (not via storage.py) so the probe exercises its own file/table/column
    checks rather than the migration helper. Scripts pass ``db_path``
    to avoid touching ``cfg``.
    """

    def test_missing_db_file_returns_error(self, tmp_path):
        missing = tmp_path / "ghost.db"
        result = ai_reply_storage.verify_schema(
            ["ai_reply_decision"], db_path=str(missing)
        )
        assert result.ok is False
        assert "not found" in result.error
        assert str(missing) in result.error
        assert result.missing == (str(missing),)

    def test_db_path_is_directory_rejected(self, tmp_path):
        result = ai_reply_storage.verify_schema(
            ["ai_reply_decision"], db_path=str(tmp_path)
        )
        assert result.ok is False
        assert "not a regular file" in result.error

    def test_missing_posts_table(self, tmp_path):
        import sqlite3 as _sqlite3

        db_path = tmp_path / "no_posts.db"
        conn = _sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE other(x INTEGER)")
        conn.close()

        result = ai_reply_storage.verify_schema(
            ["ai_reply_decision"], db_path=str(db_path)
        )
        assert result.ok is False
        assert "posts" in result.error
        assert result.missing == ("posts",)

    def test_missing_one_required_column(self, tmp_path):
        import sqlite3 as _sqlite3

        db_path = tmp_path / "partial.db"
        conn = _sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE posts(id INTEGER, ai_reply_decision TEXT)")
        conn.close()

        result = ai_reply_storage.verify_schema(
            ["ai_reply_decision", "ai_reply_decided_at"], db_path=str(db_path)
        )
        assert result.ok is False
        assert result.missing == ("ai_reply_decided_at",)
        assert "ai_reply_decided_at" in result.error

    def test_multiple_missing_columns_listed(self, tmp_path):
        import sqlite3 as _sqlite3

        db_path = tmp_path / "minimal.db"
        conn = _sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE posts(id INTEGER)")
        conn.close()

        result = ai_reply_storage.verify_schema(
            ["ai_reply_decision", "ai_reply_decided_at", "ai_reply_draft"],
            db_path=str(db_path),
        )
        assert result.ok is False
        assert result.missing == (
            "ai_reply_decision",
            "ai_reply_decided_at",
            "ai_reply_draft",
        )
        # All three names show up in the error line for Day-0 diagnosis
        for col in result.missing:
            assert col in result.error

    def test_all_columns_present(self, tmp_path):
        import sqlite3 as _sqlite3

        db_path = tmp_path / "ok.db"
        conn = _sqlite3.connect(str(db_path))
        conn.execute(
            "CREATE TABLE posts("
            "id INTEGER PRIMARY KEY, "
            "ai_reply_decision TEXT, "
            "ai_reply_decided_at INTEGER, "
            "ai_reply_draft TEXT"
            ")"
        )
        conn.close()

        result = ai_reply_storage.verify_schema(
            ["ai_reply_decision", "ai_reply_decided_at", "ai_reply_draft"],
            db_path=str(db_path),
        )
        assert result.ok is True
        assert result.error is None
        assert result.missing == ()

    def test_empty_valid_db_probes_as_ok(self, tmp_path):
        """Empty-but-schema-valid DB must pass — callers then render runs=0."""
        import sqlite3 as _sqlite3

        db_path = tmp_path / "empty_ok.db"
        conn = _sqlite3.connect(str(db_path))
        conn.execute(
            "CREATE TABLE posts(id INTEGER PRIMARY KEY, ai_reply_decision TEXT)"
        )
        conn.close()

        result = ai_reply_storage.verify_schema(
            ["ai_reply_decision"], db_path=str(db_path)
        )
        assert result.ok is True
        assert result.missing == ()

    def test_probe_does_not_create_db_file(self, tmp_path):
        """D1x-a invariant: a failing probe must NOT leave a DB file behind
        (otherwise a later retry wrongly succeeds with an empty schema)."""
        ghost = tmp_path / "should_not_appear.db"
        ai_reply_storage.verify_schema(
            ["ai_reply_decision"], db_path=str(ghost)
        )
        assert not ghost.exists(), (
            "verify_schema opened the DB in read-only URI mode, so a "
            "missing file must stay missing."
        )

