"""Tk-free rule import/export helpers shared by GUI and Web Admin.

The actual JSON shape (``{"version": 1, "rules": [...]}``) and field
coercion logic live here so both the desktop GUI and the Web Admin
backend can round-trip rule sets without importing ``watch_tab_*``
modules. Error messages stay Chinese to match GUI ``messagebox`` UX.
"""

from __future__ import annotations

import json
from typing import Any, Iterable

from .models import WatchRule

_RULE_EXPORT_VERSION = 1


def _csv_tuple_from_json(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        parts = [chunk.strip() for chunk in value.split(",")]
        return tuple(part for part in parts if part)
    if isinstance(value, (list, tuple)):
        parts = [str(item).strip() for item in value]
        return tuple(part for part in parts if part)
    raise ValueError(f"不支持的关键词字段类型：{type(value).__name__}")


def _rule_to_dict(rule: WatchRule) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": rule.name,
        "enabled": rule.enabled,
        "source_expr": rule.source_expr,
        "include_keywords": list(rule.include_keywords),
        "exclude_keywords": list(rule.exclude_keywords),
        "regex_patterns": list(rule.regex_patterns),
        "author_blacklist": list(rule.author_blacklist),
        "threshold": rule.threshold,
        "weight": rule.weight,
    }
    if rule.matching_mode != "keyword":
        d["matching_mode"] = rule.matching_mode
    if rule.llm_prompt:
        d["llm_prompt"] = rule.llm_prompt
    if rule.llm_must_match_keywords:
        d["llm_must_match_keywords"] = rule.llm_must_match_keywords
    return d


def _rule_from_dict(data: Any) -> WatchRule:
    if not isinstance(data, dict):
        raise ValueError("规则导入文件格式不正确：规则项必须是对象")
    try:
        matching_mode = data.get("matching_mode", "keyword") or "keyword"
        llm_prompt = data.get("llm_prompt") or None
        # Backward compat: if llm_first but no prompt, downgrade to keyword
        if matching_mode == "llm_first" and not (llm_prompt or "").strip():
            matching_mode = "keyword"
        return WatchRule(
            name=str(data["name"]),
            enabled=bool(data.get("enabled", True)),
            source_expr=str(data["source_expr"]),
            include_keywords=_csv_tuple_from_json(data.get("include_keywords")),
            exclude_keywords=_csv_tuple_from_json(data.get("exclude_keywords")),
            regex_patterns=_csv_tuple_from_json(data.get("regex_patterns")),
            author_blacklist=_csv_tuple_from_json(data.get("author_blacklist")),
            threshold=float(data.get("threshold", 1.0)),
            weight=float(data.get("weight", 1.0)),
            matching_mode=matching_mode,
            llm_prompt=llm_prompt,
            llm_must_match_keywords=bool(data.get("llm_must_match_keywords", False)),
        )
    except KeyError as exc:
        raise ValueError(f"规则导入文件缺少字段：{exc.args[0]}") from exc


def export_rules_payload(rules: Iterable[WatchRule]) -> dict[str, Any]:
    rules_list = list(rules)
    return {
        "version": _RULE_EXPORT_VERSION,
        "rules": [_rule_to_dict(rule) for rule in rules_list],
    }


def rules_from_export_payload(payload: Any) -> tuple[WatchRule, ...]:
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        items = payload.get("rules", [])
    else:
        raise ValueError("规则导入文件格式不正确：顶层必须是对象或数组")
    if not isinstance(items, list):
        raise ValueError("规则导入文件格式不正确：rules 必须是数组")
    return tuple(_rule_from_dict(item) for item in items)


def export_rules_json(rules: Iterable[WatchRule]) -> str:
    return json.dumps(export_rules_payload(rules), ensure_ascii=False, indent=2)


def import_rules_json(text: str) -> tuple[WatchRule, ...]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"规则导入失败：JSON 解析失败（{exc.msg}）") from exc
    return rules_from_export_payload(payload)


__all__ = [
    "export_rules_payload",
    "export_rules_json",
    "import_rules_json",
    "rules_from_export_payload",
]
