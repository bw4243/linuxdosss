"""Compatibility facade for the split watch tab modules."""

from watch_tab_controller import WatchRuleFormDraft, WatchTabController
from watch_tab_exports import (
    _STATE_LABELS,
    _format_timestamp,
    _truncate,
    export_rule_report_text,
    export_rule_version_comparison_text,
    export_rule_version_history_text,
    export_rules_json,
    format_csv,
    import_rules_json,
    parse_csv,
    render_rule_report_csv,
    render_rule_report_markdown,
    render_rule_report_rows,
    render_rule_version_comparison_csv,
    render_rule_version_comparison_markdown,
    render_rule_version_comparison_rows,
    render_rule_version_details,
    render_rule_version_diff,
    render_rule_version_history_csv,
    render_rule_version_history_markdown,
    render_rule_version_history_rows,
    suggest_exclude_keywords_from_titles,
    summarize_rule_feedback,
    summarize_rule_version_comparison,
)
from watch_tab_widgets import (
    _WATCH_LOGGER_NAMES,
    _WatchLogQueueHandler,
    _WatchTabViewState,
    WatchTabLifecycle,
    init_watch_tab,
)

CDKEY_WEB_ADMIN_PATH = "/cdkey"


def cdkey_web_admin_label() -> str:
    return "CDKey 监控"


def cdkey_web_admin_url(base_url: str) -> str:
    return f"{base_url.rstrip('/')}{CDKEY_WEB_ADMIN_PATH}"


__all__ = [
    "CDKEY_WEB_ADMIN_PATH",
    "_STATE_LABELS",
    "_WATCH_LOGGER_NAMES",
    "_WatchLogQueueHandler",
    "_WatchTabViewState",
    "_format_timestamp",
    "_truncate",
    "export_rules_json",
    "export_rule_report_text",
    "export_rule_version_comparison_text",
    "export_rule_version_history_text",
    "WatchRuleFormDraft",
    "WatchTabController",
    "WatchTabLifecycle",
    "cdkey_web_admin_label",
    "cdkey_web_admin_url",
    "format_csv",
    "import_rules_json",
    "init_watch_tab",
    "parse_csv",
    "render_rule_report_csv",
    "render_rule_report_markdown",
    "render_rule_report_rows",
    "render_rule_version_comparison_csv",
    "render_rule_version_comparison_markdown",
    "render_rule_version_comparison_rows",
    "render_rule_version_details",
    "render_rule_version_diff",
    "render_rule_version_history_csv",
    "render_rule_version_history_markdown",
    "render_rule_version_history_rows",
    "suggest_exclude_keywords_from_titles",
    "summarize_rule_feedback",
    "summarize_rule_version_comparison",
]
