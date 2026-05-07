"""Watch tab UI builder + form controller (P3-1).

Builds the "内容监控" tab onto ``s.notebook`` with:

- A **status panel** (placeholder labels at this phase; populated by the
  3000ms snapshot poll added in P3-3).
- A **lifecycle control row** (start / stop / restart buttons; the
  callbacks are wired into the watch service in P3-2).
- A **runtime log panel** that mirrors the watch service logger output.
- A **rule list + editor** with **explicit save** semantics — the form
  is dirty-tracked but never auto-persisted; the user must press
  "保存" for the change to land in :class:`content_watch.store.WatchStore`.
- A **schedule config row** (P3-4 fills the actual polling cadence; the
  inputs are part of the layout placeholder so the tab reads complete
  even while later phases are catching up).

The Tk-free helpers (:func:`parse_csv`, :class:`WatchRuleFormDraft`,
:class:`WatchTabController`) carry the validation + CRUD plumbing so
unit tests can drive the controller without spinning up a display.
"""

from __future__ import annotations

import csv
from collections import Counter
import io
import json
import logging
import re
import queue
import tkinter as tk
from dataclasses import dataclass, field, fields, replace
from datetime import datetime
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any, Callable, Iterable, List, Optional, Sequence

from content_watch.models import WatchRule
from content_watch.store import (
    WatchRuleSummary,
    WatchRuleVersion,
    WatchRuleVersionSummary,
    WatchStatusSummary,
    WatchStore,
)
from content_watch.watch_profile import (
    DEFAULT_PROFILE,
    SCHEDULE_MAX,
    SCHEDULE_MIN,
    WatchProfile,
    WatchProfileError,
    replace_schedule,
)

logger = logging.getLogger(__name__)

_WATCH_LOGGER_NAMES = (
    "content_watch",
    "ai_comment_core",
    "linux_do_gui",
    "__main__",
    "linux_do_gui_watch_tab",
)
_WATCH_LOG_POLL_MS = 500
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

# ---------------------------------------------------------------------------
# Display helpers (P3-3 status panel).
# ---------------------------------------------------------------------------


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


class _WatchLogQueueHandler(logging.Handler):
    """Queue-based log sink for the watch tab."""

    def __init__(self, sink: "queue.Queue[str]") -> None:
        super().__init__(level=logging.INFO)
        self._sink = sink
        self.setFormatter(
            logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                datefmt="%H:%M:%S",
            )
        )

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = self.format(record)
        except Exception:  # noqa: BLE001
            self.handleError(record)
            return
        try:
            self._sink.put_nowait(message)
        except queue.Full:
            try:
                self._sink.get_nowait()
                self._sink.put_nowait(message)
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Pure helpers (Tk-free) — exercised directly by unit tests.
# ---------------------------------------------------------------------------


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


@dataclass
class WatchRuleFormDraft:
    """In-progress edit state for a single rule.

    Mirrors :class:`WatchRule` fields one-to-one but stores list-valued
    fields as raw comma-separated strings so the user can edit them
    inline. :meth:`to_rule` validates and converts; :meth:`from_rule`
    is the inverse used to populate the form on selection.
    """

    name: str = ""
    enabled: bool = True
    source_expr: str = "latest"
    include_keywords: str = ""
    exclude_keywords: str = ""
    regex_patterns: str = ""
    author_blacklist: str = ""
    threshold: str = "1.0"
    weight: str = "1.0"

    @classmethod
    def from_rule(cls, rule: WatchRule) -> "WatchRuleFormDraft":
        return cls(
            name=rule.name,
            enabled=rule.enabled,
            source_expr=rule.source_expr,
            include_keywords=format_csv(rule.include_keywords),
            exclude_keywords=format_csv(rule.exclude_keywords),
            regex_patterns=format_csv(rule.regex_patterns),
            author_blacklist=format_csv(rule.author_blacklist),
            threshold=str(rule.threshold),
            weight=str(rule.weight),
        )

    def to_rule(self) -> WatchRule:
        """Validate the draft and produce a :class:`WatchRule`.

        Raises :class:`ValueError` with a user-readable Chinese message
        on any validation failure. The caller (the GUI save handler)
        surfaces these via ``messagebox.showerror``.
        """
        name = (self.name or "").strip()
        if not name:
            raise ValueError("规则名称不能为空")
        source = (self.source_expr or "").strip()
        if not source:
            raise ValueError("源表达式不能为空")
        threshold = _parse_non_negative_float(self.threshold, "阈值")
        weight = _parse_non_negative_float(self.weight, "权重")
        return WatchRule(
            name=name,
            enabled=bool(self.enabled),
            source_expr=source,
            include_keywords=parse_csv(self.include_keywords),
            exclude_keywords=parse_csv(self.exclude_keywords),
            regex_patterns=parse_csv(self.regex_patterns),
            author_blacklist=parse_csv(self.author_blacklist),
            threshold=threshold,
            weight=weight,
        )

    def update(self, field_name: str, value: Any) -> "WatchRuleFormDraft":
        """Return a copy with one field overridden.

        ``replace`` keeps the dataclass immutable-ish at the call site
        which makes dirty-tracking a one-line equality compare in
        :class:`WatchTabController`.
        """
        if field_name not in {f.name for f in fields(self)}:
            raise KeyError(f"WatchRuleFormDraft has no field {field_name!r}")
        return replace(self, **{field_name: value})


def _parse_non_negative_float(raw: str, label: str) -> float:
    text = (str(raw) if raw is not None else "").strip()
    if not text:
        raise ValueError(f"{label}必须填写")
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"{label}必须是数字") from exc
    if value < 0:
        raise ValueError(f"{label}不能为负数")
    return value


class WatchTabController:
    """Headless rule-editor state machine for the watch tab.

    The Tk widgets in :func:`init_watch_tab` push variable changes into
    this controller via :meth:`update_field`; the controller owns the
    dirty flag, the currently-loaded rule list and the
    :class:`WatchStore` round-trips. Tests instantiate the controller
    directly with a fake/in-memory store.
    """

    EMPTY_DRAFT = WatchRuleFormDraft()

    def __init__(self, store_provider: Callable[[], WatchStore]) -> None:
        self._store_provider = store_provider
        self._rules: List[WatchRule] = []
        self._selected_name: Optional[str] = None
        self._draft = WatchRuleFormDraft()
        self._baseline = WatchRuleFormDraft()

    # ----- read-only views --------------------------------------------

    @property
    def rules(self) -> tuple[WatchRule, ...]:
        return tuple(self._rules)

    @property
    def selected_name(self) -> Optional[str]:
        return self._selected_name

    @property
    def draft(self) -> WatchRuleFormDraft:
        return self._draft

    def is_dirty(self) -> bool:
        return self._draft != self._baseline

    # ----- rule list mutation -----------------------------------------

    def reload(self) -> tuple[WatchRule, ...]:
        """Refresh the in-memory rule list from the store.

        Preserves the current selection if the rule still exists;
        otherwise falls back to "no selection" and clears the form.
        """
        store = self._store_provider()
        self._rules = list(store.list_rules())
        if self._selected_name is not None:
            existing = self._find_rule(self._selected_name)
            if existing is None:
                self._selected_name = None
                self._set_draft(WatchRuleFormDraft())
        return tuple(self._rules)

    def rule_summaries(
        self, *, limit: Optional[int] = 8
    ) -> tuple[WatchRuleSummary, ...]:
        """Return the per-rule hit summary used by the stats panel."""
        store = self._store_provider()
        return tuple(store.list_rule_summaries(limit=limit))

    def export_rules_json(self) -> str:
        """Serialize the current rule set for file export."""
        return export_rules_json(self.reload())

    def import_rules(self, rules: Iterable[WatchRule]) -> int:
        """Upsert imported rules and refresh the cached list."""
        store = self._store_provider()
        selected_name = self._selected_name
        count = 0
        for rule in rules:
            store.upsert_rule(rule)
            count += 1
        self.reload()
        if selected_name is not None:
            refreshed = self._find_rule(selected_name)
            if refreshed is not None:
                self._set_draft(WatchRuleFormDraft.from_rule(refreshed))
        return count

    def suggest_exclude_keywords(self, rule_name: Optional[str] = None) -> tuple[str, ...]:
        """Suggest exclusion keywords from the recent hit titles of one rule."""
        target_name = rule_name or self._selected_name
        if not target_name:
            return ()
        rule = self._find_rule(target_name)
        if rule is None:
            raise KeyError(f"unknown rule: {target_name!r}")
        store = self._store_provider()
        titles = store.list_recent_hit_titles(rule.name, limit=30)
        return suggest_exclude_keywords_from_titles(
            titles,
            include_keywords=rule.include_keywords,
            exclude_keywords=rule.exclude_keywords,
        )

    def auto_clean_selected_rule(self) -> tuple[str, ...]:
        """Merge suggested exclude keywords into the selected rule and save."""
        if self._selected_name is None:
            return ()
        rule = self._draft.to_rule()
        suggestions = self.suggest_exclude_keywords(rule.name)
        if not suggestions:
            return ()
        merged = tuple(dict.fromkeys((*rule.exclude_keywords, *suggestions)))
        if merged == rule.exclude_keywords:
            return ()
        cleaned = replace(rule, exclude_keywords=merged)
        store = self._store_provider()
        store.upsert_rule(cleaned)
        self._selected_name = cleaned.name
        self.reload()
        canonical = self._find_rule(cleaned.name) or cleaned
        self._set_draft(WatchRuleFormDraft.from_rule(canonical))
        return suggestions

    def export_rule_report(self, *, format: str = "md") -> str:
        """Render a full rule feedback report as Markdown or CSV text."""
        summaries = self.rule_summaries(limit=None)
        return export_rule_report_text(summaries, format=format)

    def export_rule_history(
        self,
        rule_name: Optional[str] = None,
        *,
        format: str = "md",
    ) -> str:
        """Render the selected rule's version history as Markdown or CSV text."""
        target_name = rule_name or self._selected_name
        if not target_name:
            return export_rule_version_history_text((), format=format)
        store = self._store_provider()
        versions = tuple(store.list_rule_versions(target_name, limit=50))
        current_rule = self._find_rule(target_name)
        return export_rule_version_history_text(
            versions,
            rule_name=target_name,
            current_rule=current_rule,
            format=format,
        )

    def export_rule_version_comparison(
        self,
        version_id: int,
        *,
        rule_name: Optional[str] = None,
        format: str = "md",
    ) -> str:
        """Render one selected version against the current rule telemetry."""
        target_name = rule_name or self._selected_name
        if not target_name:
            raise KeyError("no rule selected")
        store = self._store_provider()
        versions = tuple(store.list_rule_version_summaries(target_name, limit=50))
        version_summary = next((v for v in versions if v.id == int(version_id)), None)
        if version_summary is None:
            raise KeyError(f"unknown rule version id: {version_id!r}")
        raw_version = next(
            (
                v
                for v in store.list_rule_versions(target_name, limit=50)
                if v.id == int(version_id)
            ),
            None,
        )
        if raw_version is None:
            raise KeyError(f"unknown rule version id: {version_id!r}")
        current_summary = self.rule_summary(target_name)
        current_rule = self._find_rule(target_name)
        return export_rule_version_comparison_text(
            raw_version,
            version_summary,
            current_summary,
            current_rule=current_rule,
            format=format,
        )

    def latest_rule_version_comparison(
        self,
        rule_name: Optional[str] = None,
    ) -> str:
        """Return the latest version-vs-current comparison for one rule."""
        target_name = rule_name or self._selected_name
        if not target_name:
            return "最近对比：请选择规则"
        store = self._store_provider()
        latest_versions = tuple(store.list_rule_version_summaries(target_name, limit=1))
        if not latest_versions:
            return "最近对比：暂无历史版本"
        current_summary = self.rule_summary(target_name)
        return "最近对比：" + summarize_rule_version_comparison(
            latest_versions[0],
            current_summary,
        )

    def rule_version_summaries(
        self,
        rule_name: Optional[str] = None,
        *,
        limit: int = 20,
    ) -> tuple[WatchRuleVersionSummary, ...]:
        target_name = rule_name or self._selected_name
        if not target_name:
            return ()
        store = self._store_provider()
        return tuple(store.list_rule_version_summaries(target_name, limit=limit))

    def rule_summary(self, rule_name: Optional[str] = None) -> Optional[WatchRuleSummary]:
        target_name = rule_name or self._selected_name
        if not target_name:
            return None
        for summary in self.rule_summaries(limit=None):
            if summary.rule_name == target_name:
                return summary
        return None

    def current_rule(self) -> Optional[WatchRule]:
        if self._selected_name is None:
            return None
        return self._find_rule(self._selected_name)

    def rule_versions(
        self,
        rule_name: Optional[str] = None,
        *,
        limit: int = 20,
    ) -> tuple[WatchRuleVersion, ...]:
        target_name = rule_name or self._selected_name
        if not target_name:
            return ()
        store = self._store_provider()
        return tuple(store.list_rule_versions(target_name, limit=limit))

    def rollback_rule_version(self, version_id: int) -> WatchRule:
        store = self._store_provider()
        restored = store.rollback_rule_version(version_id)
        self._selected_name = restored.name
        self.reload()
        canonical = self._find_rule(restored.name) or restored
        self._set_draft(WatchRuleFormDraft.from_rule(canonical))
        return canonical

    def select(self, name: str) -> WatchRuleFormDraft:
        """Load an existing rule into the form.

        Replaces the current draft + baseline so :meth:`is_dirty`
        reads false until the user edits a field.
        """
        rule = self._find_rule(name)
        if rule is None:
            raise KeyError(f"unknown rule: {name!r}")
        self._selected_name = name
        self._set_draft(WatchRuleFormDraft.from_rule(rule))
        return self._draft

    def begin_new(self) -> WatchRuleFormDraft:
        """Switch the form into "new rule" mode with empty defaults."""
        self._selected_name = None
        self._set_draft(WatchRuleFormDraft())
        return self._draft

    def update_field(self, field_name: str, value: Any) -> None:
        self._draft = self._draft.update(field_name, value)

    # ----- store round-trips ------------------------------------------

    def save(self) -> WatchRule:
        """Validate the draft and upsert it into the store.

        The rule list is reloaded so the GUI sees the new ordering and
        the baseline is rebuilt from the persisted shape (which may
        differ in whitespace / parsed weights from what the user typed).
        """
        rule = self._draft.to_rule()
        store = self._store_provider()
        store.upsert_rule(rule)
        self._selected_name = rule.name
        self.reload()
        canonical = self._find_rule(rule.name) or rule
        self._set_draft(WatchRuleFormDraft.from_rule(canonical))
        return canonical

    def delete_selected(self) -> bool:
        """Delete the currently-selected rule, if any.

        Returns ``True`` on a successful delete. The form clears so the
        user is not left staring at a phantom row.
        """
        if self._selected_name is None:
            return False
        store = self._store_provider()
        deleted = store.delete_rule(self._selected_name)
        self._selected_name = None
        self._set_draft(WatchRuleFormDraft())
        self.reload()
        return deleted

    # ----- internals ---------------------------------------------------

    def _find_rule(self, name: str) -> Optional[WatchRule]:
        for rule in self._rules:
            if rule.name == name:
                return rule
        return None

    def _set_draft(self, draft: WatchRuleFormDraft) -> None:
        self._draft = draft
        self._baseline = draft


# ---------------------------------------------------------------------------
# Tk widget tree.
# ---------------------------------------------------------------------------


# Snapshot field labels — the placeholder texts P3-3 will replace.
_STATUS_LABELS: Sequence[tuple[str, str, str]] = (
    ("status_state", "状态", "未启动"),
    ("status_source", "当前源", "—"),
    ("status_hits", "命中数", "0"),
    ("status_pending", "待推送", "0"),
    ("status_last_run", "最近运行", "—"),
    ("status_last_error", "最近错误", "—"),
)

_RULE_STATS_LIMIT = 8


def init_watch_tab(
    s: Any,
    *,
    font_family: str,
    font_mono: str,
    controller_factory: Callable[[], WatchTabController],
    lifecycle: Optional["WatchTabLifecycle"] = None,
) -> None:
    """Build the watch tab onto ``s.notebook``.

    Args:
        s: the GUI bot instance (read for ``notebook``; mutated to
           attach ``_watch_tab`` state holding controller + Tk vars).
        font_family / font_mono: fonts inherited from
           ``linux_do_gui.py`` so the tab matches the rest of the UI.
        controller_factory: zero-arg callable returning a fresh
           :class:`WatchTabController`. Indirected so callers can
           defer ``WatchStore`` instantiation until first use.
        lifecycle: optional :class:`WatchTabLifecycle` providing
           start / stop / restart / is_running callbacks. When ``None``
           the buttons display a "未接入" placeholder dialog (P3-1
           fallback).
    """
    tab = tk.Frame(s.notebook, bg="#1a1a2e")
    s.notebook.add(tab, text="内容监控")
    s._watch_tab_frame = tab

    controller = controller_factory()

    state = _WatchTabViewState(controller=controller, lifecycle=lifecycle)
    s._watch_tab = state

    _build_status_panel(state, tab, font_family=font_family)
    _build_rule_stats_panel(state, tab, font_family=font_family)
    _build_lifecycle_row(state, tab, font_family=font_family)
    _build_schedule_row(state, tab, font_family=font_family)
    _build_debug_panel(state, tab, font_family=font_family)
    _build_log_panel(state, tab, font_family=font_family, font_mono=font_mono)
    _build_rule_editor(state, tab, font_family=font_family, font_mono=font_mono)

    state.attach_log_streaming(
        after=lambda ms, fn: tab.after(ms, fn),
        after_cancel=tab.after_cancel,
        interval_ms=_WATCH_LOG_POLL_MS,
    )

    def _detach_jobs(_event: Any = None) -> None:
        state.detach_status_polling()
        state.detach_log_streaming()

    # Initial population. We catch errors so the tab still renders even
    # if the DB / migrations are temporarily unavailable; the user sees
    # an empty list and an error toast rather than a half-broken window.
    try:
        state.refresh_rule_list()
    except Exception as exc:  # noqa: BLE001
        logger.exception("watch tab: initial reload failed")
        messagebox.showerror("内容监控", f"加载规则失败：{exc}")

    # Sync the lifecycle button enable/disable state once at the end so
    # the tab matches whatever the service is currently doing.
    state.refresh_lifecycle_buttons()

    # Status polling (P3-3): 3-second cadence using the tab's own
    # ``after`` so the job dies cleanly when the widget is destroyed.
    if lifecycle is not None and (
        lifecycle.snapshot is not None or lifecycle.summary_provider is not None
    ):
        state.attach_status_polling(
            after=lambda ms, fn: tab.after(ms, fn),
            after_cancel=tab.after_cancel,
            interval_ms=3000,
        )
    # Cancel the polls if the tab is destroyed (e.g. window close).
    tab.bind("<Destroy>", _detach_jobs, add="+")


# ---------------------------------------------------------------------------
# Internal view-state holder.
# ---------------------------------------------------------------------------


@dataclass
class WatchTabLifecycle:
    """Plug-in for the start / stop / restart buttons (P3-2).

    Decouples the tab from :class:`content_watch.service.WatchService`
    so tests can drive the tab with a stub. Each callback is expected
    to be **non-blocking** — long-running stop work should happen on
    the watch background thread, not the Tk main loop.

    ``snapshot`` is optional and used by P3-3 status polling: when
    present the tab pulls the live :class:`WatchSnapshot` shape
    (state / current_source / last_error / etc.) on every poll tick.
    """

    start: Callable[[], None]
    stop: Callable[[], None]
    restart: Callable[[], None]
    is_running: Callable[[], bool]
    snapshot: Optional[Callable[[], Any]] = None
    summary_provider: Optional[Callable[[], Optional[WatchStatusSummary]]] = None
    schedule_provider: Optional[Callable[[], WatchProfile]] = None
    save_schedule: Optional[Callable[[WatchProfile], WatchProfile]] = None
    is_available: Optional[Callable[[], bool]] = None


@dataclass
class _WatchTabViewState:
    """Holds Tk vars + widget refs the callbacks need to mutate.

    Kept as a dataclass so debugging in a REPL prints the live values
    cleanly. Not part of the public surface — callers should reach
    through ``s._watch_tab`` only.
    """

    controller: WatchTabController
    lifecycle: Optional[WatchTabLifecycle] = None
    # Filled in during _build_* below.
    rule_tree: Optional[ttk.Treeview] = None
    rule_stats_tree: Optional[ttk.Treeview] = None
    feedback_var: Optional[tk.StringVar] = None
    comparison_var: Optional[tk.StringVar] = None
    name_var: Optional[tk.StringVar] = None
    enabled_var: Optional[tk.BooleanVar] = None
    source_var: Optional[tk.StringVar] = None
    include_var: Optional[tk.StringVar] = None
    exclude_var: Optional[tk.StringVar] = None
    regex_var: Optional[tk.StringVar] = None
    blacklist_var: Optional[tk.StringVar] = None
    threshold_var: Optional[tk.StringVar] = None
    weight_var: Optional[tk.StringVar] = None
    dirty_var: Optional[tk.StringVar] = None
    save_btn: Optional[tk.Button] = None
    delete_btn: Optional[tk.Button] = None
    start_btn: Optional[tk.Button] = None
    stop_btn: Optional[tk.Button] = None
    restart_btn: Optional[tk.Button] = None
    debug_titles_var: Optional[tk.BooleanVar] = None
    log_widget: Optional[scrolledtext.ScrolledText] = None
    status_vars: dict[str, tk.StringVar] = field(default_factory=dict)
    schedule_scan_var: Optional[tk.StringVar] = None
    schedule_push_var: Optional[tk.StringVar] = None
    # Status polling state (P3-3).
    _poll_after_id: Optional[str] = None
    _poll_after: Optional[Callable[..., Any]] = None
    _poll_cancel: Optional[Callable[[str], None]] = None
    _poll_interval_ms: int = 3000
    # Log streaming state.
    _log_queue: "queue.Queue[str]" = field(
        default_factory=lambda: queue.Queue(maxsize=1000)
    )
    _log_after_id: Optional[str] = None
    _log_after: Optional[Callable[..., Any]] = None
    _log_cancel: Optional[Callable[[str], None]] = None
    _log_interval_ms: int = _WATCH_LOG_POLL_MS
    _log_handler: Optional[logging.Handler] = None
    _log_logger_names: tuple[str, ...] = field(default_factory=tuple)
    _log_logger_levels: dict[str, int] = field(default_factory=dict)
    # Suppresses the trace_add → controller.update_field round-trip
    # while we programmatically refresh the form on selection / save.
    _suppress_var_trace: bool = False

    # ----- rule list refresh -----------------------------------------

    def refresh_rule_list(self) -> None:
        rules = self.controller.reload()
        if self.rule_tree is not None:
            self.rule_tree.delete(*self.rule_tree.get_children())
            for rule in rules:
                self.rule_tree.insert(
                    "",
                    tk.END,
                    iid=rule.name,
                    values=(rule.name, "启用" if rule.enabled else "停用", rule.source_expr),
                )
            # Re-select the controller's current rule if any so the UI does
            # not drop selection after a save.
            selected = self.controller.selected_name
            if selected is not None and self.rule_tree.exists(selected):
                self.rule_tree.selection_set(selected)
                self.rule_tree.see(selected)
        self._refresh_form_from_controller()
        self.refresh_rule_stats()

    def refresh_rule_stats(self) -> None:
        try:
            summaries = self.controller.rule_summaries(limit=_RULE_STATS_LIMIT)
        except Exception:
            logger.exception("watch tab: rule stats reload failed")
            if self.feedback_var is not None:
                self.feedback_var.set("反馈：统计失败")
            if self.comparison_var is not None:
                self.comparison_var.set("最近对比：统计失败")
            return
        if self.comparison_var is not None:
            self.comparison_var.set(self.controller.latest_rule_version_comparison())
        if self.rule_stats_tree is None:
            if self.feedback_var is not None:
                self.feedback_var.set(summarize_rule_feedback(summaries))
            return
        self.rule_stats_tree.delete(*self.rule_stats_tree.get_children())
        for summary in summaries:
            self.rule_stats_tree.insert(
                "",
                tk.END,
                iid=summary.rule_name,
                values=(
                    summary.rule_name,
                    "启用" if summary.enabled else "停用",
                    summary.hits_total,
                    summary.pending_count,
                    summary.notified_count,
                    summary.skipped_count,
                    summary.source_expr,
                    _format_timestamp(summary.last_seen_at),
                ),
            )
        if self.feedback_var is not None:
            self.feedback_var.set(summarize_rule_feedback(summaries))

    # ----- form ↔ controller sync ------------------------------------

    def _refresh_form_from_controller(self) -> None:
        draft = self.controller.draft
        self._suppress_var_trace = True
        try:
            if self.name_var is not None:
                self.name_var.set(draft.name)
            if self.enabled_var is not None:
                self.enabled_var.set(bool(draft.enabled))
            if self.source_var is not None:
                self.source_var.set(draft.source_expr)
            if self.include_var is not None:
                self.include_var.set(draft.include_keywords)
            if self.exclude_var is not None:
                self.exclude_var.set(draft.exclude_keywords)
            if self.regex_var is not None:
                self.regex_var.set(draft.regex_patterns)
            if self.blacklist_var is not None:
                self.blacklist_var.set(draft.author_blacklist)
            if self.threshold_var is not None:
                self.threshold_var.set(draft.threshold)
            if self.weight_var is not None:
                self.weight_var.set(draft.weight)
        finally:
            self._suppress_var_trace = False
        self._update_dirty_indicator()

    def push_field_change(self, field_name: str, value: Any) -> None:
        if self._suppress_var_trace:
            return
        self.controller.update_field(field_name, value)
        self._update_dirty_indicator()

    def _update_dirty_indicator(self) -> None:
        if self.dirty_var is None:
            return
        self.dirty_var.set("● 未保存" if self.controller.is_dirty() else "")

    # ----- log streaming ---------------------------------------------

    def attach_log_streaming(
        self,
        *,
        after: Callable[..., Any],
        after_cancel: Callable[[str], None],
        interval_ms: int = _WATCH_LOG_POLL_MS,
        logger_names: Sequence[str] = _WATCH_LOGGER_NAMES,
    ) -> None:
        """Attach the watch log bridge and start polling the queue."""
        self._log_after = after
        self._log_cancel = after_cancel
        self._log_interval_ms = max(200, int(interval_ms))
        if self._log_handler is None:
            self._log_handler = _WatchLogQueueHandler(self._log_queue)
            self._log_logger_names = tuple(logger_names)
            for name in self._log_logger_names:
                logger_obj = logging.getLogger(name)
                self._log_logger_levels[name] = logger_obj.level
                if logger_obj.getEffectiveLevel() > logging.INFO:
                    logger_obj.setLevel(logging.INFO)
                logger_obj.addHandler(self._log_handler)
        self._schedule_log_poll()

    def detach_log_streaming(self) -> None:
        """Stop log polling and remove the queue handler."""
        if self._log_after_id is not None and self._log_cancel is not None:
            try:
                self._log_cancel(self._log_after_id)
            except Exception:  # noqa: BLE001
                pass
        self._log_after_id = None
        if self._log_handler is not None:
            for name in self._log_logger_names:
                logger_obj = logging.getLogger(name)
                try:
                    logger_obj.removeHandler(self._log_handler)
                except Exception:  # noqa: BLE001
                    pass
                if name in self._log_logger_levels:
                    try:
                        logger_obj.setLevel(self._log_logger_levels[name])
                    except Exception:  # noqa: BLE001
                        pass
            self._log_logger_names = ()
            self._log_logger_levels.clear()
            try:
                self._log_handler.close()
            except Exception:  # noqa: BLE001
                pass
            self._log_handler = None

    def _schedule_log_poll(self) -> None:
        if self._log_after is None or self._log_handler is None:
            return
        try:
            self._log_after_id = self._log_after(
                self._log_interval_ms,
                self._on_log_tick,
            )
        except Exception:  # noqa: BLE001
            self._log_after_id = None

    def _on_log_tick(self) -> None:
        try:
            self._drain_log_queue()
        except Exception:  # noqa: BLE001
            logger.exception("watch tab: log poll render failed")
        self._schedule_log_poll()

    def _drain_log_queue(self) -> None:
        if self.log_widget is None:
            return
        pending: list[str] = []
        while True:
            try:
                pending.append(self._log_queue.get_nowait())
            except queue.Empty:
                break
        if not pending:
            return
        widget = self.log_widget
        widget.config(state=tk.NORMAL)
        try:
            for line in pending:
                widget.insert(tk.END, line if line.endswith("\n") else f"{line}\n")
            widget.see(tk.END)
        finally:
            widget.config(state=tk.DISABLED)

    # ----- lifecycle button sync -------------------------------------

    def refresh_lifecycle_buttons(self) -> None:
        """Toggle start / stop / restart enable state from the service.

        Called after init and from the snapshot poll (P3-3). Robust to
        ``lifecycle`` being ``None`` (P3-1 placeholder mode) — the
        buttons stay enabled but their callbacks display the "未接入"
        notice.
        """
        running = False
        if self.lifecycle is not None:
            try:
                running = bool(self.lifecycle.is_running())
            except Exception:  # noqa: BLE001
                running = False
        start_state = tk.DISABLED if running else tk.NORMAL
        stop_state = tk.NORMAL if running else tk.DISABLED
        restart_state = tk.NORMAL if running else tk.DISABLED
        if self.start_btn is not None:
            self.start_btn.config(state=start_state)
        if self.stop_btn is not None:
            self.stop_btn.config(state=stop_state)
        if self.restart_btn is not None:
            self.restart_btn.config(state=restart_state)
        if "status_state" in self.status_vars:
            self.status_vars["status_state"].set("运行中" if running else "未启动")

    # ----- status polling (P3-3) -------------------------------------

    def attach_status_polling(
        self,
        *,
        after: Callable[..., Any],
        after_cancel: Callable[[str], None],
        interval_ms: int = 3000,
    ) -> None:
        """Wire the 3-second snapshot poll into the Tk main loop.

        ``after`` / ``after_cancel`` are passed in (rather than reaching
        for ``self.tab.tk``) so unit tests can substitute a fake
        scheduler. Polling stops when :meth:`detach_status_polling` is
        called or when ``after`` raises (e.g. window destroyed).
        """
        self._poll_after = after
        self._poll_cancel = after_cancel
        self._poll_interval_ms = max(500, int(interval_ms))
        self._schedule_next_poll()

    def detach_status_polling(self) -> None:
        """Cancel the scheduled poll job. Safe to call multiple times."""
        if self._poll_after_id is not None and self._poll_cancel is not None:
            try:
                self._poll_cancel(self._poll_after_id)
            except Exception:  # noqa: BLE001
                pass
        self._poll_after_id = None

    def poll_status_now(self) -> None:
        """Run one render pass synchronously (for tests / forced refresh)."""
        self._render_status()
        self.refresh_lifecycle_buttons()

    def _schedule_next_poll(self) -> None:
        if self._poll_after is None:
            return
        try:
            self._poll_after_id = self._poll_after(
                self._poll_interval_ms, self._on_poll_tick
            )
        except Exception:  # noqa: BLE001
            self._poll_after_id = None

    def _on_poll_tick(self) -> None:
        # Render first; if it raises we still re-schedule so a transient
        # store error does not silently kill the polling loop.
        try:
            self._render_status()
            self.refresh_lifecycle_buttons()
        except Exception:  # noqa: BLE001
            logger.exception("watch tab: status poll render failed")
        self._schedule_next_poll()

    def _render_status(self) -> None:
        """Pull snapshot + store summary into the status labels."""
        if not self.status_vars:
            return

        # ----- service snapshot side ---------------------------------
        snap = None
        if self.lifecycle is not None and self.lifecycle.snapshot is not None:
            try:
                snap = self.lifecycle.snapshot()
            except Exception:  # noqa: BLE001
                snap = None

        running_text = "未启动"
        current_source = "—"
        last_error = "—"
        if snap is not None:
            running_text = _STATE_LABELS.get(getattr(snap, "state", ""), running_text)
            current_source = getattr(snap, "current_source", None) or "—"
            err = getattr(snap, "last_error", None)
            if err:
                last_error = _truncate(err, 60)

        if "status_state" in self.status_vars:
            self.status_vars["status_state"].set(running_text)
        if "status_source" in self.status_vars:
            self.status_vars["status_source"].set(current_source)
        if "status_last_error" in self.status_vars:
            self.status_vars["status_last_error"].set(last_error)

        # ----- store summary side ------------------------------------
        summary: Optional[WatchStatusSummary] = None
        if self.lifecycle is not None and self.lifecycle.summary_provider is not None:
            try:
                summary = self.lifecycle.summary_provider()
            except Exception:  # noqa: BLE001
                summary = None

        if summary is not None:
            if "status_hits" in self.status_vars:
                self.status_vars["status_hits"].set(str(summary.hits_total))
            if "status_pending" in self.status_vars:
                self.status_vars["status_pending"].set(str(summary.pending_count))
            if "status_last_run" in self.status_vars:
                self.status_vars["status_last_run"].set(
                    _format_timestamp(summary.last_run_at)
                )
            # Prefer per-run error from the store if the service did not
            # report one in-memory — restored across restarts.
            if (
                summary.last_run_error
                and "status_last_error" in self.status_vars
                and self.status_vars["status_last_error"].get() == "—"
            ):
                self.status_vars["status_last_error"].set(
                    _truncate(summary.last_run_error, 60)
                )

        self.refresh_rule_stats()


# ---------------------------------------------------------------------------
# Widget builders.
# ---------------------------------------------------------------------------


def _build_status_panel(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
) -> None:
    box = tk.LabelFrame(
        parent,
        text=" 运行状态 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    box.pack(fill=tk.X, padx=15, pady=(8, 4))

    inner = tk.Frame(box, bg="#1a1a2e")
    inner.pack(fill=tk.X, padx=10, pady=6)

    state.status_vars = {}
    for col, (key, label, default) in enumerate(_STATUS_LABELS):
        cell = tk.Frame(inner, bg="#1a1a2e")
        cell.grid(row=0, column=col, padx=8, sticky=tk.W)
        tk.Label(
            cell,
            text=f"{label}:",
            bg="#1a1a2e",
            fg="#7aa2f7",
            font=(font_family, 9),
        ).pack(side=tk.LEFT)
        var = tk.StringVar(value=default)
        state.status_vars[key] = var
        tk.Label(
            cell,
            textvariable=var,
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(font_family, 9, "bold"),
        ).pack(side=tk.LEFT, padx=(4, 0))


def _build_rule_stats_panel(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
) -> None:
    box = tk.LabelFrame(
        parent,
        text=" 规则统计 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    box.pack(fill=tk.X, padx=15, pady=(0, 4))

    header = tk.Frame(box, bg="#1a1a2e")
    header.pack(fill=tk.X, padx=10, pady=(6, 2))
    tk.Label(
        header,
        text="按命中数 / 待推送数排序，优先暴露最吵的规则",
        bg="#1a1a2e",
        fg="#9fb3c8",
        font=(font_family, 9),
        anchor="w",
    ).pack(side=tk.LEFT)
    tk.Button(
        header,
        text="刷新统计",
        command=state.refresh_rule_stats,
        bg="#2c3e50",
        fg="#ffffff",
        activebackground="#34495e",
        activeforeground="#ffffff",
        relief=tk.FLAT,
        cursor="hand2",
        padx=10,
    ).pack(side=tk.RIGHT)
    tk.Button(
        header,
        text="导出报表",
        command=lambda: _on_export_report(state),
        bg="#2c3e50",
        fg="#ffffff",
        activebackground="#34495e",
        activeforeground="#ffffff",
        relief=tk.FLAT,
        cursor="hand2",
        padx=10,
    ).pack(side=tk.RIGHT, padx=(0, 6))

    columns = (
        "rule_name",
        "enabled",
        "hits_total",
        "pending_count",
        "notified_count",
        "skipped_count",
        "source_expr",
        "last_seen_at",
    )
    tree = ttk.Treeview(box, columns=columns, show="headings", height=_RULE_STATS_LIMIT)
    headings = {
        "rule_name": "规则",
        "enabled": "状态",
        "hits_total": "命中",
        "pending_count": "待推送",
        "notified_count": "已通知",
        "skipped_count": "已跳过",
        "source_expr": "来源",
        "last_seen_at": "最近命中",
    }
    widths = {
        "rule_name": 150,
        "enabled": 60,
        "hits_total": 60,
        "pending_count": 70,
        "notified_count": 70,
        "skipped_count": 70,
        "source_expr": 150,
        "last_seen_at": 120,
    }
    for col in columns:
        tree.heading(col, text=headings[col])
        tree.column(
            col,
            width=widths[col],
            anchor="w",
            stretch=col in {"rule_name", "source_expr"},
        )
    tree.pack(fill=tk.X, padx=10, pady=(4, 10))
    state.rule_stats_tree = tree

    state.feedback_var = tk.StringVar(value="反馈：暂无有效命中")
    tk.Label(
        box,
        textvariable=state.feedback_var,
        bg="#1a1a2e",
        fg="#ffb86c",
        font=(font_family, 9),
        anchor="w",
        justify=tk.LEFT,
        wraplength=860,
    ).pack(fill=tk.X, padx=10, pady=(0, 10))

    state.comparison_var = tk.StringVar(value="最近对比：请选择规则")
    tk.Label(
        box,
        textvariable=state.comparison_var,
        bg="#1a1a2e",
        fg="#9fb3c8",
        font=(font_family, 9),
        anchor="w",
        justify=tk.LEFT,
        wraplength=860,
    ).pack(fill=tk.X, padx=10, pady=(0, 10))


def _on_export_report(state: _WatchTabViewState) -> None:
    path = filedialog.asksaveasfilename(
        title="导出规则报表",
        defaultextension=".md",
        filetypes=[
            ("Markdown 文件", "*.md"),
            ("CSV 文件", "*.csv"),
            ("所有文件", "*.*"),
        ],
        initialfile="watch-rule-report.md",
    )
    if not path:
        return
    fmt = "csv" if path.lower().endswith(".csv") else "md"
    try:
        payload = state.controller.export_rule_report(format=fmt)
    except Exception as exc:  # noqa: BLE001
        logger.exception("watch tab: export report failed")
        messagebox.showerror("内容监控", f"导出报表失败：{exc}")
        return
    try:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(payload)
    except Exception as exc:  # noqa: BLE001
        logger.exception("watch tab: write report failed")
        messagebox.showerror("内容监控", f"写入报表失败：{exc}")
        return
    messagebox.showinfo("内容监控", f"已导出报表：{path}")


def _build_lifecycle_row(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
) -> None:
    """Start / stop / restart buttons.

    When ``state.lifecycle`` is set (P3-2 onwards), the buttons drive
    the :class:`content_watch.service.WatchService`. Without a
    lifecycle (legacy / partial init) they show a "未接入" dialog so
    the tab still renders cleanly.
    """
    bar = tk.Frame(parent, bg="#1a1a2e")
    bar.pack(fill=tk.X, padx=15, pady=4)

    def _placeholder(action: str) -> Callable[[], None]:
        def _impl() -> None:
            messagebox.showinfo(
                "内容监控",
                f"{action} 暂未接入（请确认 watch 服务是否初始化）",
            )

        return _impl

    def _wrap_lifecycle(action: str, callback: Callable[[], None]) -> Callable[[], None]:
        def _impl() -> None:
            try:
                callback()
            except Exception as exc:  # noqa: BLE001
                logger.exception("watch tab: %s callback raised", action)
                messagebox.showerror("内容监控", f"{action}失败：{exc}")
                return
            state.refresh_lifecycle_buttons()

        return _impl

    lifecycle_available = state.lifecycle is not None
    if lifecycle_available and state.lifecycle.is_available is not None:
        try:
            lifecycle_available = bool(state.lifecycle.is_available())
        except Exception:  # noqa: BLE001
            lifecycle_available = False

    if state.lifecycle is not None:
        start_cmd = _wrap_lifecycle("启动", state.lifecycle.start)
        stop_cmd = _wrap_lifecycle("停止", state.lifecycle.stop)
        restart_cmd = _wrap_lifecycle("重启", state.lifecycle.restart)
    else:
        start_cmd = _placeholder("启动")
        stop_cmd = _placeholder("停止")
        restart_cmd = _placeholder("重启")

    state.start_btn = tk.Button(
        bar,
        text="启动监控",
        command=start_cmd,
        width=10,
        bg="#0f3460",
        fg="white",
        font=(font_family, 10, "bold"),
    )
    state.start_btn.pack(side=tk.LEFT, padx=(0, 6))

    state.stop_btn = tk.Button(
        bar,
        text="停止",
        command=stop_cmd,
        width=8,
        bg="#e94560",
        fg="white",
    )
    state.stop_btn.pack(side=tk.LEFT, padx=(0, 6))

    state.restart_btn = tk.Button(
        bar,
        text="重启",
        command=restart_cmd,
        width=8,
        bg="#16213e",
        fg="white",
    )
    state.restart_btn.pack(side=tk.LEFT, padx=(0, 6))

    if state.lifecycle is None:
        tk.Label(
            bar,
            text="（启停未接入；P3-2 启停联动负责注入 lifecycle）",
            bg="#1a1a2e",
            fg="#888888",
            font=(font_family, 8),
        ).pack(side=tk.LEFT, padx=10)
    elif not lifecycle_available:
        tk.Label(
            bar,
            text="（watch 服务初始化失败；点击按钮可查看原因）",
            bg="#1a1a2e",
            fg="#888888",
            font=(font_family, 8),
        ).pack(side=tk.LEFT, padx=10)
    else:
        tk.Label(
            bar,
        text="（运行中修改规则 / 调度，需点‘重启’才能生效）",
        bg="#1a1a2e",
        fg="#888888",
        font=(font_family, 8),
    ).pack(side=tk.LEFT, padx=10)


def _build_log_panel(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
    font_mono: str,
) -> None:
    box = tk.LabelFrame(
        parent,
        text=" 运行日志 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    box.pack(fill=tk.X, padx=15, pady=4)

    tk.Label(
        box,
        text="显示 watch 服务与依赖初始化日志",
        bg="#1a1a2e",
        fg="#888888",
        font=(font_family, 8),
    ).pack(anchor=tk.W, padx=10, pady=(6, 0))

    state.log_widget = scrolledtext.ScrolledText(
        box,
        height=8,
        bg="#16213e",
        fg="#eaeaea",
        font=(font_mono, 9),
        insertbackground="#eaeaea",
    )
    state.log_widget.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)
    state.log_widget.config(state=tk.DISABLED)


def _build_debug_panel(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
) -> None:
    box = tk.LabelFrame(
        parent,
        text=" 调试 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    box.pack(fill=tk.X, padx=15, pady=4)

    state.debug_titles_var = tk.BooleanVar(value=False)
    tk.Checkbutton(
        box,
        text="输出每轮扫描到的帖子标题列表",
        variable=state.debug_titles_var,
        bg="#1a1a2e",
        fg="#eaeaea",
        selectcolor="#0f3460",
        activebackground="#1a1a2e",
        font=(font_family, 9),
    ).pack(anchor=tk.W, padx=10, pady=6)

    tk.Label(
        box,
        text="仅影响 watch 扫描日志；开启后每个 source 会输出 fetched 标题列表。",
        bg="#1a1a2e",
        fg="#888888",
        font=(font_family, 8),
    ).pack(anchor=tk.W, padx=10, pady=(0, 6))


def _build_schedule_row(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
) -> None:
    """Schedule (scan / push) inputs with explicit save (P3-4).

    Persistence is delegated to ``state.lifecycle.save_schedule`` —
    typically backed by :func:`content_watch.watch_profile.save_watch_profile`.
    The save is **not** automatic: the user must press "保存调度";
    runtime tasks pick up the new schedule on the next service
    ``restart``, matching Plans.md §3 ("不做保存后热更新").
    """
    bar = tk.LabelFrame(
        parent,
        text=" 调度配置 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    bar.pack(fill=tk.X, padx=15, pady=4)

    inner = tk.Frame(bar, bg="#1a1a2e")
    inner.pack(fill=tk.X, padx=10, pady=6)

    # Initial values come from the configured provider, falling back
    # to the package-default so a fresh install renders sane numbers.
    initial = DEFAULT_PROFILE
    if state.lifecycle is not None and state.lifecycle.schedule_provider is not None:
        try:
            loaded = state.lifecycle.schedule_provider()
            if isinstance(loaded, WatchProfile):
                initial = loaded
        except Exception:
            logger.exception("watch tab: schedule_provider failed; using defaults")

    tk.Label(
        inner,
        text="扫描间隔(分钟):",
        bg="#1a1a2e",
        fg="#eaeaea",
        font=(font_family, 9),
    ).pack(side=tk.LEFT)
    state.schedule_scan_var = tk.StringVar(
        value=str(initial.schedule.scan_interval_minutes)
    )
    tk.Entry(
        inner,
        textvariable=state.schedule_scan_var,
        width=6,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT, padx=(4, 16))

    tk.Label(
        inner,
        text="批量推送间隔(分钟):",
        bg="#1a1a2e",
        fg="#eaeaea",
        font=(font_family, 9),
    ).pack(side=tk.LEFT)
    state.schedule_push_var = tk.StringVar(
        value=str(initial.schedule.batch_push_interval_minutes)
    )
    tk.Entry(
        inner,
        textvariable=state.schedule_push_var,
        width=6,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT, padx=4)

    def _on_save_schedule() -> None:
        if state.lifecycle is None or state.lifecycle.save_schedule is None:
            messagebox.showinfo("内容监控", "调度保存未接入")
            return
        try:
            base = (
                state.lifecycle.schedule_provider()
                if state.lifecycle.schedule_provider is not None
                else DEFAULT_PROFILE
            )
            if not isinstance(base, WatchProfile):
                base = DEFAULT_PROFILE
            scan_raw = (
                state.schedule_scan_var.get()
                if state.schedule_scan_var is not None
                else ""
            )
            push_raw = (
                state.schedule_push_var.get()
                if state.schedule_push_var is not None
                else ""
            )
            updated = replace_schedule(
                base,
                scan_interval_minutes=int(scan_raw) if scan_raw.strip() else None,
                batch_push_interval_minutes=int(push_raw) if push_raw.strip() else None,
            )
        except WatchProfileError as exc:
            messagebox.showerror("内容监控", str(exc))
            return
        except (TypeError, ValueError):
            messagebox.showerror(
                "内容监控",
                f"间隔必须是 {SCHEDULE_MIN}..{SCHEDULE_MAX} 之间的整数",
            )
            return
        try:
            state.lifecycle.save_schedule(updated)
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: save_schedule failed")
            messagebox.showerror("内容监控", f"保存调度失败：{exc}")
            return
        running_hint = ""
        if state.lifecycle is not None:
            try:
                if state.lifecycle.is_running():
                    running_hint = "\n（运行中：请点‘重启’让新调度生效）"
            except Exception:
                pass
        messagebox.showinfo("内容监控", "调度已保存。" + running_hint)

    tk.Button(
        inner,
        text="保存调度",
        command=_on_save_schedule,
        bg="#0f3460",
        fg="white",
        font=(font_family, 9, "bold"),
    ).pack(side=tk.LEFT, padx=(12, 0))

    tk.Label(
        inner,
        text=f"取值范围 {SCHEDULE_MIN}..{SCHEDULE_MAX} 分钟；运行中需重启生效",
        bg="#1a1a2e",
        fg="#888888",
        font=(font_family, 8),
    ).pack(side=tk.LEFT, padx=10)


def _build_rule_editor(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
    font_mono: str,
) -> None:
    main = tk.Frame(parent, bg="#1a1a2e")
    main.pack(fill=tk.BOTH, expand=True, padx=15, pady=8)

    # ----- left: rule list ---------------------------------------------
    left = tk.LabelFrame(
        main,
        text=" 规则列表 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))

    tree = ttk.Treeview(
        left,
        columns=("name", "enabled", "source"),
        show="headings",
        height=14,
    )
    tree.heading("name", text="名称")
    tree.heading("enabled", text="状态")
    tree.heading("source", text="源")
    tree.column("name", width=150, anchor=tk.W)
    tree.column("enabled", width=60, anchor=tk.CENTER)
    tree.column("source", width=140, anchor=tk.W)
    tree.pack(fill=tk.Y, padx=8, pady=6)
    state.rule_tree = tree

    def _on_select(event: Any = None) -> None:
        sel = tree.selection()
        if not sel:
            return
        try:
            state.controller.select(sel[0])
        except KeyError:
            return
        state._refresh_form_from_controller()
        state.refresh_rule_stats()

    tree.bind("<<TreeviewSelect>>", _on_select)

    btn_bar = tk.Frame(left, bg="#1a1a2e")
    btn_bar.pack(fill=tk.X, padx=8, pady=(0, 6))

    def _on_new() -> None:
        state.controller.begin_new()
        if state.rule_tree is not None:
            state.rule_tree.selection_remove(state.rule_tree.selection())
        state._refresh_form_from_controller()

    def _on_delete() -> None:
        if state.controller.selected_name is None:
            messagebox.showinfo("内容监控", "请先选择要删除的规则")
            return
        if not messagebox.askyesno(
            "内容监控",
            f"确认删除规则 '{state.controller.selected_name}' ？",
        ):
            return
        try:
            state.controller.delete_selected()
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: delete failed")
            messagebox.showerror("内容监控", f"删除失败：{exc}")
            return
        state.refresh_rule_list()

    def _on_export() -> None:
        try:
            payload = state.controller.export_rules_json()
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: export failed")
            messagebox.showerror("内容监控", f"导出失败：{exc}")
            return
        path = filedialog.asksaveasfilename(
            title="导出规则",
            defaultextension=".json",
            filetypes=[("JSON 文件", "*.json"), ("所有文件", "*.*")],
            initialfile="watch-rules.json",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.write("\n")
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: export write failed")
            messagebox.showerror("内容监控", f"写入失败：{exc}")
            return
        messagebox.showinfo("内容监控", f"已导出到：{path}")

    def _on_import() -> None:
        path = filedialog.askopenfilename(
            title="导入规则",
            filetypes=[("JSON 文件", "*.json"), ("所有文件", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                imported = import_rules_json(fh.read())
        except ValueError as exc:
            messagebox.showerror("内容监控", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: import read failed")
            messagebox.showerror("内容监控", f"读取失败：{exc}")
            return
        if not imported:
            messagebox.showinfo("内容监控", "导入文件里没有规则")
            return
        if not messagebox.askyesno(
            "内容监控",
            f"确认导入 {len(imported)} 条规则？同名规则会被覆盖。",
        ):
            return
        try:
            count = state.controller.import_rules(imported)
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: import failed")
            messagebox.showerror("内容监控", f"导入失败：{exc}")
            return
        state.refresh_rule_list()
        messagebox.showinfo("内容监控", f"已导入 {count} 条规则")

    def _on_suggest_exclude() -> None:
        try:
            suggestions = state.controller.suggest_exclude_keywords()
        except KeyError:
            messagebox.showinfo("内容监控", "请先选择一条规则")
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: suggest exclude failed")
            messagebox.showerror("内容监控", f"建议排除词失败：{exc}")
            return
        if not suggestions:
            messagebox.showinfo("内容监控", "没有找到足够稳定的排除词候选")
            return
        suggestion_text = ", ".join(suggestions)
        if not messagebox.askyesno(
            "内容监控",
            f"建议排除词：{suggestion_text}\n\n是否填入当前规则？",
        ):
            return
        current = parse_csv(state.exclude_var.get() if state.exclude_var is not None else "")
        merged = tuple(dict.fromkeys((*current, *suggestions)))
        if state.exclude_var is not None:
            state.exclude_var.set(format_csv(merged))
        messagebox.showinfo("内容监控", f"已填入：{suggestion_text}")

    def _on_auto_clean() -> None:
        try:
            suggestions = state.controller.suggest_exclude_keywords()
        except KeyError:
            messagebox.showinfo("内容监控", "请先选择一条规则")
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: auto clean preview failed")
            messagebox.showerror("内容监控", f"预览失败：{exc}")
            return
        if not suggestions:
            messagebox.showinfo("内容监控", "没有找到可自动清理的噪声词")
            return
        if not messagebox.askyesno(
            "内容监控",
            f"将自动补充并保存：{', '.join(suggestions)}\n\n是否继续？",
        ):
            return
        try:
            applied = state.controller.auto_clean_selected_rule()
        except ValueError as exc:
            messagebox.showerror("内容监控", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: auto clean failed")
            messagebox.showerror("内容监控", f"自动清理失败：{exc}")
            return
        state.refresh_rule_list()
        messagebox.showinfo(
            "内容监控",
            f"已自动清理并保存：{', '.join(applied)}",
        )

    def _on_history() -> None:
        current_rule = state.controller.current_rule()
        if current_rule is None:
            messagebox.showinfo("内容监控", "请先选择一条规则")
            return
        try:
            versions = list(state.controller.rule_versions(current_rule.name, limit=30))
            version_summaries = {
                str(summary.id): summary
                for summary in state.controller.rule_version_summaries(
                    current_rule.name,
                    limit=30,
                )
            }
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: load history failed")
            messagebox.showerror("内容监控", f"加载版本历史失败：{exc}")
            return
        if not versions:
            messagebox.showinfo("内容监控", "当前规则还没有历史版本")
            return

        dialog = tk.Toplevel(main.winfo_toplevel())
        dialog.title(f"规则版本历史 - {current_rule.name}")
        dialog.configure(bg="#1a1a2e")
        dialog.geometry("980x520")
        dialog.transient(main.winfo_toplevel())
        dialog.grab_set()

        header = tk.Label(
            dialog,
            text=f"规则：{current_rule.name}（最近 {len(versions)} 条快照）",
            bg="#1a1a2e",
            fg="#00d9ff",
            font=(font_family, 10, "bold"),
            anchor="w",
        )
        header.pack(fill=tk.X, padx=12, pady=(12, 6))

        content = tk.Frame(dialog, bg="#1a1a2e")
        content.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 10))

        version_tree = ttk.Treeview(
            content,
            columns=("id", "event", "created_at", "source", "threshold", "keywords"),
            show="headings",
            height=12,
        )
        version_tree.heading("id", text="版本ID")
        version_tree.heading("event", text="事件")
        version_tree.heading("created_at", text="时间")
        version_tree.heading("source", text="来源")
        version_tree.heading("threshold", text="阈值")
        version_tree.heading("keywords", text="包含词")
        version_tree.column("id", width=70, anchor=tk.CENTER)
        version_tree.column("event", width=80, anchor=tk.CENTER)
        version_tree.column("created_at", width=150, anchor=tk.W)
        version_tree.column("source", width=150, anchor=tk.W)
        version_tree.column("threshold", width=70, anchor=tk.CENTER)
        version_tree.column("keywords", width=220, anchor=tk.W)
        version_tree.pack(side=tk.LEFT, fill=tk.Y)

        details = scrolledtext.ScrolledText(
            content,
            width=60,
            height=18,
            bg="#16213e",
            fg="#eaeaea",
            insertbackground="#eaeaea",
            relief=tk.FLAT,
            font=(font_mono, 9),
            wrap=tk.WORD,
        )
        details.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0))

        versions_by_id = {str(version.id): version for version in versions}

        def _set_details(text: str) -> None:
            details.config(state=tk.NORMAL)
            try:
                details.delete("1.0", tk.END)
                details.insert("1.0", text)
            finally:
                details.config(state=tk.DISABLED)

        for version in versions:
            version_tree.insert(
                "",
                tk.END,
                iid=str(version.id),
                values=(
                    version.id,
                    _RULE_VERSION_EVENT_LABELS.get(version.event, version.event),
                    _format_timestamp(version.created_at),
                    version.rule.source_expr,
                    f"{version.rule.threshold:g}",
                    _truncate(format_csv(version.rule.include_keywords), 28),
                ),
            )

        def _selected_version() -> Optional[WatchRuleVersion]:
            selection = version_tree.selection()
            if not selection:
                return None
            return versions_by_id.get(selection[0])

        def _refresh_details(_event: Any = None) -> None:
            latest_current = state.controller.current_rule() or current_rule
            latest_summary = state.controller.rule_summary(current_rule.name)
            version = _selected_version()
            if version is None:
                _set_details("请选择左侧一个版本查看详情。")
                return
            version_summary = version_summaries.get(str(version.id))
            comparison = summarize_rule_version_comparison(
                version_summary,
                latest_summary,
            )
            _set_details(
                "\n\n".join(
                    [
                        render_rule_version_details(version, current_rule=latest_current),
                        comparison,
                    ]
                )
            )

        def _on_rollback_version() -> None:
            version = _selected_version()
            if version is None:
                messagebox.showinfo("内容监控", "请先选择要回滚的版本", parent=dialog)
                return
            dirty_hint = ""
            if state.controller.is_dirty():
                dirty_hint = "\n\n当前表单有未保存修改，回滚后会被覆盖。"
            if not messagebox.askyesno(
                "内容监控",
                (
                    f"确认将规则 '{version.rule_name}' 回滚到版本 #{version.id} "
                    f"（{_RULE_VERSION_EVENT_LABELS.get(version.event, version.event)}）？"
                    f"{dirty_hint}"
                ),
                parent=dialog,
            ):
                return
            try:
                state.controller.rollback_rule_version(version.id)
            except Exception as exc:  # noqa: BLE001
                logger.exception("watch tab: rollback version failed")
                messagebox.showerror("内容监控", f"回滚失败：{exc}", parent=dialog)
                return
            state.refresh_rule_list()
            messagebox.showinfo(
                "内容监控",
                f"已回滚到版本 #{version.id}",
                parent=dialog,
            )
            dialog.destroy()

        def _on_export_history() -> None:
            path = filedialog.asksaveasfilename(
                title="导出规则历史",
                defaultextension=".md",
                filetypes=[
                    ("Markdown 文件", "*.md"),
                    ("CSV 文件", "*.csv"),
                    ("所有文件", "*.*"),
                ],
                initialfile=f"watch-rule-history-{current_rule.name}.md",
                parent=dialog,
            )
            if not path:
                return
            fmt = "csv" if path.lower().endswith(".csv") else "md"
            try:
                payload = state.controller.export_rule_history(
                    current_rule.name,
                    format=fmt,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("watch tab: export history failed")
                messagebox.showerror("内容监控", f"导出历史失败：{exc}", parent=dialog)
                return
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(payload)
                    fh.write("\n")
            except Exception as exc:  # noqa: BLE001
                logger.exception("watch tab: export history write failed")
                messagebox.showerror("内容监控", f"写入失败：{exc}", parent=dialog)
                return
            messagebox.showinfo("内容监控", f"已导出到：{path}", parent=dialog)

        def _on_export_comparison() -> None:
            version = _selected_version()
            if version is None:
                messagebox.showinfo("内容监控", "请先选择要导出的版本", parent=dialog)
                return
            path = filedialog.asksaveasfilename(
                title="导出回滚前后对比",
                defaultextension=".md",
                filetypes=[
                    ("Markdown 文件", "*.md"),
                    ("CSV 文件", "*.csv"),
                    ("所有文件", "*.*"),
                ],
                initialfile=f"watch-rule-compare-{current_rule.name}-{version.id}.md",
                parent=dialog,
            )
            if not path:
                return
            fmt = "csv" if path.lower().endswith(".csv") else "md"
            try:
                payload = state.controller.export_rule_version_comparison(
                    version.id,
                    rule_name=current_rule.name,
                    format=fmt,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("watch tab: export comparison failed")
                messagebox.showerror("内容监控", f"导出对比失败：{exc}", parent=dialog)
                return
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(payload)
                    fh.write("\n")
            except Exception as exc:  # noqa: BLE001
                logger.exception("watch tab: export comparison write failed")
                messagebox.showerror("内容监控", f"写入失败：{exc}", parent=dialog)
                return
            messagebox.showinfo("内容监控", f"已导出到：{path}", parent=dialog)

        version_tree.bind("<<TreeviewSelect>>", _refresh_details)
        if versions:
            version_tree.selection_set(str(versions[0].id))
        _refresh_details()

        footer = tk.Frame(dialog, bg="#1a1a2e")
        footer.pack(fill=tk.X, padx=12, pady=(0, 12))
        tk.Button(
            footer,
            text="导出历史",
            command=_on_export_history,
            bg="#2c3e50",
            fg="white",
        ).pack(side=tk.RIGHT, padx=(6, 0))
        tk.Button(
            footer,
            text="导出对比",
            command=_on_export_comparison,
            bg="#2c3e50",
            fg="white",
        ).pack(side=tk.RIGHT, padx=(6, 0))
        tk.Button(
            footer,
            text="回滚到所选版本",
            command=_on_rollback_version,
            bg="#e67e22",
            fg="white",
        ).pack(side=tk.RIGHT)
        tk.Button(
            footer,
            text="关闭",
            command=dialog.destroy,
            bg="#2c3e50",
            fg="white",
        ).pack(side=tk.RIGHT, padx=(0, 6))

    tk.Button(
        btn_bar,
        text="新建",
        command=_on_new,
        bg="#0f3460",
        fg="white",
    ).pack(side=tk.LEFT, padx=(0, 4))
    state.delete_btn = tk.Button(
        btn_bar,
        text="删除",
        command=_on_delete,
        bg="#e94560",
        fg="white",
    )
    state.delete_btn.pack(side=tk.LEFT)
    tk.Button(
        btn_bar,
        text="导出JSON",
        command=_on_export,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.LEFT, padx=(6, 4))
    tk.Button(
        btn_bar,
        text="导入JSON",
        command=_on_import,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.LEFT)
    tk.Button(
        btn_bar,
        text="建议排除词",
        command=_on_suggest_exclude,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.LEFT, padx=(6, 0))
    tk.Button(
        btn_bar,
        text="自动清理",
        command=_on_auto_clean,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.LEFT, padx=(6, 0))
    tk.Button(
        btn_bar,
        text="版本历史",
        command=_on_history,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.LEFT, padx=(6, 0))

    # ----- right: edit form --------------------------------------------
    right = tk.LabelFrame(
        main,
        text=" 规则编辑 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    body = tk.Frame(right, bg="#1a1a2e")
    body.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

    state.name_var = _row_entry(body, "规则名称:", row=0, font_family=font_family)
    state.enabled_var = _row_check(body, "启用", row=1, font_family=font_family)
    state.source_var = _row_entry(
        body,
        "源表达式:",
        row=2,
        font_family=font_family,
        hint="支持 latest / category:5 / tag:foo（逗号分隔多源）",
    )
    state.include_var = _row_entry(
        body,
        "包含关键词:",
        row=3,
        font_family=font_family,
        hint="逗号分隔，命中其一即匹配",
    )
    state.exclude_var = _row_entry(
        body,
        "排除关键词:",
        row=4,
        font_family=font_family,
        hint="逗号分隔，命中其一直接淘汰",
    )
    state.regex_var = _row_entry(
        body,
        "正则表达式:",
        row=5,
        font_family=font_family,
        hint="逗号分隔，每个表达式独立匹配",
    )
    state.blacklist_var = _row_entry(
        body,
        "作者黑名单:",
        row=6,
        font_family=font_family,
        hint="逗号分隔的用户名",
    )
    state.threshold_var = _row_entry(
        body,
        "阈值:",
        row=7,
        font_family=font_family,
        width=8,
    )
    state.weight_var = _row_entry(
        body,
        "权重:",
        row=8,
        font_family=font_family,
        width=8,
    )

    # Wire all vars → controller.update_field on every keystroke.
    _bind_var(state, "name", state.name_var)
    _bind_var(state, "enabled", state.enabled_var)
    _bind_var(state, "source_expr", state.source_var)
    _bind_var(state, "include_keywords", state.include_var)
    _bind_var(state, "exclude_keywords", state.exclude_var)
    _bind_var(state, "regex_patterns", state.regex_var)
    _bind_var(state, "author_blacklist", state.blacklist_var)
    _bind_var(state, "threshold", state.threshold_var)
    _bind_var(state, "weight", state.weight_var)

    footer = tk.Frame(right, bg="#1a1a2e")
    footer.pack(fill=tk.X, padx=10, pady=(0, 8))

    state.dirty_var = tk.StringVar(value="")
    tk.Label(
        footer,
        textvariable=state.dirty_var,
        bg="#1a1a2e",
        fg="#ffb86c",
        font=(font_family, 9, "bold"),
    ).pack(side=tk.LEFT)

    def _on_save() -> None:
        try:
            state.controller.save()
        except ValueError as exc:
            messagebox.showerror("内容监控", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: save failed")
            messagebox.showerror("内容监控", f"保存失败：{exc}")
            return
        state.refresh_rule_list()

    state.save_btn = tk.Button(
        footer,
        text="保存规则",
        command=_on_save,
        bg="#0f3460",
        fg="white",
        font=(font_family, 10, "bold"),
    )
    state.save_btn.pack(side=tk.RIGHT, padx=(0, 0))


def _row_entry(
    parent: tk.Frame,
    label: str,
    *,
    row: int,
    font_family: str,
    width: int = 38,
    hint: str = "",
) -> tk.StringVar:
    tk.Label(
        parent,
        text=label,
        bg="#1a1a2e",
        fg="#eaeaea",
        font=(font_family, 9),
    ).grid(row=row, column=0, sticky=tk.W, padx=(0, 8), pady=2)
    var = tk.StringVar(value="")
    tk.Entry(
        parent,
        textvariable=var,
        width=width,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).grid(row=row, column=1, sticky=tk.W, pady=2)
    if hint:
        tk.Label(
            parent,
            text=hint,
            bg="#1a1a2e",
            fg="#7aa2f7",
            font=(font_family, 8),
        ).grid(row=row, column=2, sticky=tk.W, padx=(8, 0), pady=2)
    return var


def _row_check(
    parent: tk.Frame,
    label: str,
    *,
    row: int,
    font_family: str,
) -> tk.BooleanVar:
    var = tk.BooleanVar(value=True)
    tk.Checkbutton(
        parent,
        text=label,
        variable=var,
        bg="#1a1a2e",
        fg="#eaeaea",
        selectcolor="#0f3460",
        activebackground="#1a1a2e",
        font=(font_family, 9),
    ).grid(row=row, column=1, sticky=tk.W, pady=2)
    return var


def _bind_var(
    state: _WatchTabViewState,
    field_name: str,
    var: Optional[tk.Variable],
) -> None:
    if var is None:
        return

    def _on_write(*_args: Any) -> None:
        try:
            value = var.get()
        except Exception:  # noqa: BLE001 — Tk var read can fail mid-teardown
            return
        state.push_field_change(field_name, value)

    try:
        var.trace_add("write", _on_write)
    except Exception:  # noqa: BLE001 — older Tk may not have trace_add
        pass


__all__ = [
    "export_rules_json",
    "export_rule_report_text",
    "export_rule_version_comparison_text",
    "export_rule_version_history_text",
    "WatchRuleFormDraft",
    "WatchTabController",
    "format_csv",
    "init_watch_tab",
    "import_rules_json",
    "parse_csv",
    "render_rule_version_comparison_csv",
    "render_rule_version_comparison_markdown",
    "render_rule_version_comparison_rows",
    "render_rule_version_details",
    "render_rule_version_diff",
    "render_rule_version_history_csv",
    "render_rule_version_history_markdown",
    "render_rule_version_history_rows",
    "render_rule_report_csv",
    "render_rule_report_markdown",
    "render_rule_report_rows",
    "suggest_exclude_keywords_from_titles",
    "summarize_rule_feedback",
    "summarize_rule_version_comparison",
]
