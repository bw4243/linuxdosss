"""Author allowlist matching for watch fast-lane notifications."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from content_watch.models import WatchItem, WatchRule


@dataclass(frozen=True)
class AuthorAllowlistMatch:
    item: WatchItem
    entry: Mapping
    reason: str


def _normalize_username(value: str) -> str:
    return str(value or "").strip().casefold()


def system_rule_for_author_entry(entry: Mapping) -> WatchRule:
    user_id = int(entry["user_id"])
    return WatchRule(
        name=f"__author_allowlist__:{user_id}",
        enabled=True,
        source_expr="latest",
        include_keywords=(f"author_allowlist_user_id:{user_id}",),
        threshold=1.0,
        weight=1.0,
    )


def build_author_allowlist_matches(
    items: Sequence[WatchItem],
    entries: Sequence[Mapping],
) -> tuple[AuthorAllowlistMatch, ...]:
    by_user_id = {}
    by_username = {}
    for entry in entries:
        if not bool(entry.get("enabled", True)):
            continue
        username = str(entry.get("username") or "").strip()
        username_norm = _normalize_username(
            str(entry.get("username_normalized") or username)
        )
        if not username or not username_norm:
            continue
        try:
            user_id = int(entry["user_id"])
        except (KeyError, TypeError, ValueError):
            continue
        if user_id <= 0:
            continue
        by_user_id[user_id] = entry
        by_username[username_norm] = entry

    matches: list[AuthorAllowlistMatch] = []
    for item in items:
        raw_author = str(item.author or "").strip()
        if not raw_author:
            continue
        entry = None
        if raw_author.isdigit():
            entry = by_user_id.get(int(raw_author))
        if entry is None:
            entry = by_username.get(_normalize_username(raw_author))
        if entry is None:
            continue
        matches.append(
            AuthorAllowlistMatch(
                item=item,
                entry=entry,
                reason=f"作者关注名单: {entry['username']}#{int(entry['user_id'])}",
            )
        )
    return tuple(matches)


def display_rule_name(rule_name: str, entry: Mapping | None = None) -> str:
    if str(rule_name or "").startswith("__author_allowlist__:"):
        if entry is not None:
            return f"关注作者: {entry['username']}"
        return "关注作者"
    return rule_name


__all__ = [
    "AuthorAllowlistMatch",
    "build_author_allowlist_matches",
    "display_rule_name",
    "system_rule_for_author_entry",
]
