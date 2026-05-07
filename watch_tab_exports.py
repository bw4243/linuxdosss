"""Tk-free watch tab helpers: CSV parsing, import/export, reports, history rendering."""

from __future__ import annotations

import csv
from collections import Counter
import io
import json
import re
from datetime import datetime
from typing import Any, Iterable, Optional

from content_watch.models import WatchRule
from content_watch.store import WatchRuleSummary, WatchRuleVersion, WatchRuleVersionSummary

_RULE_EXPORT_VERSION = 1
_EXCLUDE_SUGGEST_STOPWORDS = {
    "ai",
    "agent",
    "api",
    "chatgpt",
    "claude",
    "codex",
    "gemini",
    "gpt",
    "llm",
    "model",
    "openai",
    "plus",
    "pro",
    "tool",
    "tools",
}
_TITLE_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.#-]{1,}|[\u4e00-\u9fff]{2,}")
_RULE_VERSION_EVENT_LABELS = {
    "save": "保存",
    "delete": "删除前",
    "rollback": "回滚结果",
}
_STATE_LABELS = {
    "stopped": "未启动",
    "starting": "启动中",
    "running": "运行中",
    "stopping": "停止中",
}

def _format_timestamp(value: Any) -> str:
    """Render a UTC :class:`datetime` to local-naive ``HH:MM:SS`` for the panel.

    Falls back to ``"—"`` for ``None`` and to ``str(value)`` for non-datetime
    inputs so a misbehaving telemetry source does not crash the poll.
    """
    if value is None:
        return "—"
    try:
        # Mimic the GUI's other timestamp displays (lottery tab) which
        # show local wall-clock; the timezone-naive ``astimezone()``
        # without args converts UTC → local.
        return value.astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except Exception:  # noqa: BLE001
        return str(value)


def _truncate(text: str, limit: int) -> str:
    if not text:
        return "—"
    text = str(text).replace("\n", " ").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def parse_csv(value: str) -> tuple[str, ...]:
    """Split a comma-separated GUI string into a normalised tuple.

    Empty fragments (``"a,,b"``) and surrounding whitespace are dropped
    so the rule engine sees a clean ``tuple[str, ...]``. Returns an
    empty tuple for ``None`` or empty input.
    """
    if not value:
        return ()
    parts = [chunk.strip() for chunk in str(value).split(",")]
    return tuple(part for part in parts if part)


def format_csv(values: Iterable[str]) -> str:
    """Render a tuple back to a single GUI-friendly comma-joined string."""
    return ", ".join(str(v) for v in values if v)


def _csv_tuple_from_json(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return parse_csv(value)
    if isinstance(value, (list, tuple)):
        parts = [str(item).strip() for item in value]
        return tuple(part for part in parts if part)
    raise ValueError(f"不支持的关键词字段类型：{type(value).__name__}")


def _rule_to_dict(rule: WatchRule) -> dict[str, Any]:
    return {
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


def _rule_from_dict(data: Any) -> WatchRule:
    if not isinstance(data, dict):
        raise ValueError("规则导入文件格式不正确：规则项必须是对象")
    try:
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


def suggest_exclude_keywords_from_titles(
    titles: Iterable[str],
    *,
    include_keywords: Iterable[str] = (),
    exclude_keywords: Iterable[str] = (),
    limit: int = 5,
) -> tuple[str, ...]:
    """Heuristically suggest extra exclude keywords from recent hit titles."""
    if limit <= 0:
        return ()
    include_set = {str(value).strip().casefold() for value in include_keywords if str(value).strip()}
    exclude_set = {str(value).strip().casefold() for value in exclude_keywords if str(value).strip()}
    counts: Counter[str] = Counter()
    title_count = 0
    for title in titles:
        text = str(title or "").strip()
        if not text:
            continue
        title_count += 1
        seen: set[str] = set()
        for token in _TITLE_TOKEN_RE.findall(text):
            norm = token.casefold()
            if len(norm) < 2:
                continue
            if norm in include_set or norm in exclude_set or norm in _EXCLUDE_SUGGEST_STOPWORDS:
                continue
            if norm in seen:
                continue
            seen.add(norm)
            counts[norm] += 1
    if not counts:
        return ()
    floor = 2 if title_count >= 3 else 1
    ranked = [
        (token, freq)
        for token, freq in counts.items()
        if freq >= floor or (title_count and freq / title_count >= 0.25)
    ]
    ranked.sort(key=lambda pair: (-pair[1], -len(pair[0]), pair[0]))
    return tuple(token for token, _freq in ranked[:limit])


def _format_percent(value: float) -> str:
    return f"{max(0, min(100, round(value * 100)))}%"


def _rule_feedback_metrics(summary: WatchRuleSummary) -> tuple[float, float, float, str]:
    hits = max(1, summary.hits_total)
    notify_rate = summary.notified_count / hits
    pending_rate = summary.pending_count / hits
    skipped_rate = summary.skipped_count / hits
    if summary.hits_total < 3:
        advice = "继续观察"
    elif notify_rate < 0.25 and (pending_rate >= 0.25 or skipped_rate >= 0.25):
        advice = "补排除词"
    elif notify_rate < 0.5 and pending_rate >= notify_rate:
        advice = "提阈值"
    elif notify_rate >= 0.75:
        advice = "表现稳定"
    else:
        advice = "观察"
    return notify_rate, pending_rate, skipped_rate, advice


def summarize_rule_feedback(
    summaries: Iterable[WatchRuleSummary],
    *,
    limit: int = 3,
) -> str:
    """Render a compact rule-feedback string for the stats panel."""
    rows: list[str] = []
    for summary in summaries:
        if summary.hits_total <= 0:
            continue
        notify_rate, pending_rate, _skipped_rate, advice = _rule_feedback_metrics(summary)
        rows.append(
            f"{summary.rule_name} "
            f"通知率 {_format_percent(notify_rate)} / "
            f"待推送 {_format_percent(pending_rate)} → {advice}"
        )
        if len(rows) >= limit:
            break
    if not rows:
        return "反馈：暂无有效命中"
    return "反馈：" + "；".join(rows)


def summarize_rule_version_comparison(
    before: Optional[WatchRuleVersionSummary],
    after: Optional[WatchRuleSummary],
) -> str:
    """Summarize hit-rate changes before/after rollback for the history dialog."""
    if before is None and after is None:
        return "回滚对比：暂无可用数据"
    if before is None:
        total = max(1, after.hits_total) if after is not None else 1
        return (
            "回滚对比："
            f"当前命中 {after.hits_total if after is not None else 0}，"
            f"通知率 {_format_percent((after.notified_count if after else 0) / total)}"
        )
    before_total = max(1, before.hits_total)
    before_notify = before.notified_count / before_total
    before_pending = before.pending_count / before_total
    before_skipped = before.skipped_count / before_total
    if after is None:
        return (
            "回滚对比："
            f"版本命中 {before.hits_total}，"
            f"通知率 {_format_percent(before_notify)}，"
            "当前暂无统计"
        )
    after_total = max(1, after.hits_total)
    after_notify = after.notified_count / after_total
    after_pending = after.pending_count / after_total
    after_skipped = after.skipped_count / after_total
    return (
        "回滚前后："
        f"命中 {before.hits_total}→{after.hits_total}，"
        f"通知率 {_format_percent(before_notify)}→{_format_percent(after_notify)}，"
        f"待推送 {_format_percent(before_pending)}→{_format_percent(after_pending)}，"
        f"已跳过 {_format_percent(before_skipped)}→{_format_percent(after_skipped)}"
    )


def _comparison_rate_triplet(
    hits_total: int,
    pending_count: int,
    notified_count: int,
    skipped_count: int,
) -> tuple[float, float, float]:
    total = max(1, hits_total)
    return (
        notified_count / total,
        pending_count / total,
        skipped_count / total,
    )


def render_rule_version_comparison_rows(
    version: WatchRuleVersion,
    before: Optional[WatchRuleVersionSummary],
    after: Optional[WatchRuleSummary],
) -> list[tuple[str, ...]]:
    """Render before/after rows for the version comparison export."""
    rows: list[tuple[str, ...]] = []
    if before is not None:
        notify_rate, pending_rate, skipped_rate = _comparison_rate_triplet(
            before.hits_total,
            before.pending_count,
            before.notified_count,
            before.skipped_count,
        )
        rows.append(
            (
                f"回滚前 #{before.id}",
                _RULE_VERSION_EVENT_LABELS.get(before.event, before.event),
                str(before.hits_total),
                str(before.pending_count),
                str(before.notified_count),
                str(before.skipped_count),
                _format_percent(notify_rate),
                _format_percent(pending_rate),
                _format_percent(skipped_rate),
                _format_timestamp(before.last_seen_at),
            )
        )
    if after is not None:
        notify_rate, pending_rate, skipped_rate = _comparison_rate_triplet(
            after.hits_total,
            after.pending_count,
            after.notified_count,
            after.skipped_count,
        )
        rows.append(
            (
                "当前",
                "current",
                str(after.hits_total),
                str(after.pending_count),
                str(after.notified_count),
                str(after.skipped_count),
                _format_percent(notify_rate),
                _format_percent(pending_rate),
                _format_percent(skipped_rate),
                _format_timestamp(after.last_seen_at),
            )
        )
    if not rows:
        rows.append(("—", "—", "0", "0", "0", "0", "0%", "0%", "0%", "—"))
    return rows


def render_rule_version_comparison_markdown(
    version: WatchRuleVersion,
    before: Optional[WatchRuleVersionSummary],
    after: Optional[WatchRuleSummary],
    *,
    current_rule: Optional[WatchRule] = None,
) -> str:
    rows = render_rule_version_comparison_rows(version, before, after)
    header = [
        "阶段",
        "事件",
        "命中",
        "待推送",
        "已通知",
        "已跳过",
        "通知率",
        "待推送率",
        "跳过率",
        "最近命中",
    ]
    lines = [
        f"# 规则回滚前后对比 - {version.rule_name}",
        "",
        summarize_rule_version_comparison(before, after),
        "",
        render_rule_version_details(version, current_rule=current_rule),
        "",
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * len(header)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines) + "\n"


def render_rule_version_comparison_csv(
    version: WatchRuleVersion,
    before: Optional[WatchRuleVersionSummary],
    after: Optional[WatchRuleSummary],
) -> str:
    rows = render_rule_version_comparison_rows(version, before, after)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "stage",
            "event",
            "hits_total",
            "pending_count",
            "notified_count",
            "skipped_count",
            "notify_rate",
            "pending_rate",
            "skipped_rate",
            "last_seen_at",
        ]
    )
    writer.writerows(rows)
    return buf.getvalue()


def export_rule_version_comparison_text(
    version: WatchRuleVersion,
    before: Optional[WatchRuleVersionSummary],
    after: Optional[WatchRuleSummary],
    *,
    current_rule: Optional[WatchRule] = None,
    format: str = "md",
) -> str:
    fmt = (format or "md").strip().lower()
    if fmt == "csv":
        return render_rule_version_comparison_csv(version, before, after)
    return render_rule_version_comparison_markdown(
        version,
        before,
        after,
        current_rule=current_rule,
    )


def render_rule_report_rows(
    summaries: Iterable[WatchRuleSummary],
) -> list[tuple[str, ...]]:
    rows: list[tuple[str, ...]] = []
    for summary in summaries:
        notify_rate, pending_rate, skipped_rate, advice = _rule_feedback_metrics(summary)
        rows.append(
            (
                summary.rule_name,
                "启用" if summary.enabled else "停用",
                summary.source_expr,
                str(summary.hits_total),
                str(summary.pending_count),
                str(summary.notified_count),
                str(summary.skipped_count),
                f"{notify_rate:.0%}",
                f"{pending_rate:.0%}",
                f"{skipped_rate:.0%}",
                _format_timestamp(summary.last_seen_at),
                advice,
            )
        )
    return rows


def render_rule_report_markdown(
    summaries: Iterable[WatchRuleSummary],
) -> str:
    rows = render_rule_report_rows(summaries)
    header = [
        "规则",
        "状态",
        "来源",
        "命中",
        "待推送",
        "已通知",
        "已跳过",
        "通知率",
        "待推送率",
        "跳过率",
        "最近命中",
        "建议",
    ]
    lines = [
        "# 规则反馈报表",
        "",
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * len(header)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    if len(rows) == 0:
        lines.append("| - | - | - | - | - | - | - | - | - | - | - | - |")
    return "\n".join(lines) + "\n"


def render_rule_report_csv(
    summaries: Iterable[WatchRuleSummary],
) -> str:
    rows = render_rule_report_rows(summaries)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "rule_name",
            "enabled",
            "source_expr",
            "hits_total",
            "pending_count",
            "notified_count",
            "skipped_count",
            "notify_rate",
            "pending_rate",
            "skipped_rate",
            "last_seen_at",
            "advice",
        ]
    )
    writer.writerows(rows)
    return buf.getvalue()


def export_rule_report_text(
    summaries: Iterable[WatchRuleSummary],
    *,
    format: str = "md",
) -> str:
    fmt = (format or "md").strip().lower()
    if fmt == "csv":
        return render_rule_report_csv(summaries)
    return render_rule_report_markdown(summaries)


def _format_rule_field_value(value: Any) -> str:
    if isinstance(value, bool):
        return "启用" if value else "停用"
    if isinstance(value, tuple):
        return format_csv(value) or "—"
    if isinstance(value, float):
        return f"{value:g}"
    text = str(value).strip()
    return text or "—"


def render_rule_version_diff(
    current_rule: WatchRule,
    snapshot_rule: WatchRule,
) -> tuple[str, ...]:
    """Render human-readable field diffs between current and snapshot rules."""
    field_specs = (
        ("enabled", "状态"),
        ("source_expr", "来源"),
        ("include_keywords", "包含词"),
        ("exclude_keywords", "排除词"),
        ("regex_patterns", "正则"),
        ("author_blacklist", "作者黑名单"),
        ("threshold", "阈值"),
        ("weight", "权重"),
    )
    lines: list[str] = []
    for field_name, label in field_specs:
        current_value = getattr(current_rule, field_name)
        snapshot_value = getattr(snapshot_rule, field_name)
        if current_value == snapshot_value:
            continue
        lines.append(
            f"- {label}：当前 {_format_rule_field_value(current_value)}"
            f" ← 版本 {_format_rule_field_value(snapshot_value)}"
        )
    if not lines:
        return ("- 该版本与当前规则一致",)
    return tuple(lines)


def render_rule_version_details(
    version: WatchRuleVersion,
    *,
    current_rule: Optional[WatchRule] = None,
) -> str:
    """Render one history snapshot for the version dialog preview pane."""
    rule = version.rule
    lines = [
        f"规则：{version.rule_name}",
        f"版本 ID：{version.id}",
        f"事件：{_RULE_VERSION_EVENT_LABELS.get(version.event, version.event)}",
        f"时间：{_format_timestamp(version.created_at)}",
        "",
        "快照内容：",
        f"- 状态：{_format_rule_field_value(rule.enabled)}",
        f"- 来源：{_format_rule_field_value(rule.source_expr)}",
        f"- 包含词：{_format_rule_field_value(rule.include_keywords)}",
        f"- 排除词：{_format_rule_field_value(rule.exclude_keywords)}",
        f"- 正则：{_format_rule_field_value(rule.regex_patterns)}",
        f"- 作者黑名单：{_format_rule_field_value(rule.author_blacklist)}",
        f"- 阈值：{_format_rule_field_value(rule.threshold)}",
        f"- 权重：{_format_rule_field_value(rule.weight)}",
    ]
    if current_rule is not None:
        lines.extend(("", "与当前规则对比：", *render_rule_version_diff(current_rule, rule)))
    return "\n".join(lines)


def render_rule_version_history_rows(
    versions: Iterable[WatchRuleVersion],
    *,
    current_rule: Optional[WatchRule] = None,
) -> list[tuple[str, ...]]:
    rows: list[tuple[str, ...]] = []
    for version in versions:
        diff = "；".join(render_rule_version_diff(current_rule, version.rule)) if current_rule is not None else "—"
        rows.append(
            (
                str(version.id),
                _RULE_VERSION_EVENT_LABELS.get(version.event, version.event),
                _format_timestamp(version.created_at),
                _format_rule_field_value(version.rule.enabled),
                _format_rule_field_value(version.rule.source_expr),
                _format_rule_field_value(version.rule.include_keywords),
                _format_rule_field_value(version.rule.exclude_keywords),
                _format_rule_field_value(version.rule.threshold),
                _format_rule_field_value(version.rule.weight),
                _truncate(diff, 64),
            )
        )
    return rows


def render_rule_version_history_markdown(
    versions: Iterable[WatchRuleVersion],
    *,
    rule_name: Optional[str] = None,
    current_rule: Optional[WatchRule] = None,
) -> str:
    rows = render_rule_version_history_rows(versions, current_rule=current_rule)
    header = [
        "版本ID",
        "事件",
        "时间",
        "状态",
        "来源",
        "包含词",
        "排除词",
        "阈值",
        "权重",
        "与当前对比",
    ]
    lines = [
        f"# 规则版本历史{f' - {rule_name}' if rule_name else ''}",
        "",
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * len(header)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    if not rows:
        lines.append("| - | - | - | - | - | - | - | - | - | - |")
    return "\n".join(lines) + "\n"


def render_rule_version_history_csv(
    versions: Iterable[WatchRuleVersion],
    *,
    current_rule: Optional[WatchRule] = None,
) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "version_id",
            "event",
            "created_at",
            "enabled",
            "source_expr",
            "include_keywords",
            "exclude_keywords",
            "threshold",
            "weight",
            "diff",
        ]
    )
    for version in versions:
        diff = (
            "；".join(render_rule_version_diff(current_rule, version.rule))
            if current_rule is not None
            else "—"
        )
        writer.writerow(
            [
                str(version.id),
                version.event,
                _format_timestamp(version.created_at),
                _format_rule_field_value(version.rule.enabled),
                _format_rule_field_value(version.rule.source_expr),
                _format_rule_field_value(version.rule.include_keywords),
                _format_rule_field_value(version.rule.exclude_keywords),
                _format_rule_field_value(version.rule.threshold),
                _format_rule_field_value(version.rule.weight),
                _truncate(diff, 64),
            ]
        )
    return buf.getvalue()


def export_rule_version_history_text(
    versions: Iterable[WatchRuleVersion],
    *,
    rule_name: Optional[str] = None,
    current_rule: Optional[WatchRule] = None,
    format: str = "md",
) -> str:
    fmt = (format or "md").strip().lower()
    if fmt == "csv":
        return render_rule_version_history_csv(
            versions,
            current_rule=current_rule,
        )
    return render_rule_version_history_markdown(
        versions,
        rule_name=rule_name,
        current_rule=current_rule,
    )


