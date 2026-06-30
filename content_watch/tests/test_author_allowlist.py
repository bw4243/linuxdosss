from __future__ import annotations

from datetime import datetime, timezone

from content_watch.author_allowlist import (
    build_author_allowlist_matches,
    display_rule_name,
    system_rule_for_author_entry,
)
from content_watch.models import WatchItem


def _item(author: str) -> WatchItem:
    return WatchItem(
        topic_id=123,
        source_key="latest",
        title="hello",
        url="https://linux.do/t/123",
        author=author,
        created_at=datetime.now(tz=timezone.utc),
    )


def _entry(**overrides):
    base = {
        "id": 7,
        "username": "Alice",
        "username_normalized": "alice",
        "user_id": 42,
        "enabled": True,
        "note": "",
        "created_at": "2026-06-30T00:00:00+00:00",
        "updated_at": "2026-06-30T00:00:00+00:00",
        "last_verified_at": "2026-06-30T00:00:00+00:00",
    }
    base.update(overrides)
    return base


def test_matches_numeric_author_user_id() -> None:
    matches = build_author_allowlist_matches([_item("42")], [_entry()])

    assert len(matches) == 1
    assert matches[0].entry["username"] == "Alice"
    assert matches[0].reason == "作者关注名单: Alice#42"


def test_matches_username_case_insensitive() -> None:
    matches = build_author_allowlist_matches([_item("ALICE")], [_entry()])

    assert len(matches) == 1


def test_disabled_entries_do_not_match() -> None:
    matches = build_author_allowlist_matches([_item("42")], [_entry(enabled=False)])

    assert matches == ()


def test_malformed_entries_do_not_match() -> None:
    matches = build_author_allowlist_matches(
        [_item("42")],
        [_entry(user_id="bad"), _entry(username="", username_normalized="")],
    )

    assert matches == ()


def test_system_rule_is_stable_for_user_id() -> None:
    before = system_rule_for_author_entry(_entry(username="Alice"))
    after = system_rule_for_author_entry(_entry(username="AliceNew"))

    assert before.name == after.name
    assert before.include_keywords == ("author_allowlist_user_id:42",)


def test_display_rule_name_hides_internal_author_allowlist_rule() -> None:
    assert display_rule_name("__author_allowlist__:42") == "关注作者"
    assert display_rule_name("__author_allowlist__:42", _entry()) == "关注作者: Alice"
    assert display_rule_name("normal") == "normal"
