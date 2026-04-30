"""GUI runtime helpers shared between the lottery and draft tabs.

Extracted from ``linux_do_gui.py`` so that the GUI module no longer owns
~100 lines of stateless lottery-config coercion logic. These helpers are
pure functions of their arguments — no Tk imports, no module globals
beyond the plain ``Optional`` LinuxDo settings cache reset hook the
caller passes in.

The GUI module re-exports the public names so existing call sites keep
working (e.g. ``linux_do_gui._apply_lottery_runtime_overrides``).
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional


def coerce_recent_window_days(value: Any, default: float = 0.0, minimum: float = 0.0) -> float:
    """Parse a "recent window" input string. ``0`` means *no limit*; floats are kept."""
    try:
        parsed = float(str(value).strip())
    except Exception:
        parsed = float(default)
    return max(float(minimum), parsed)


def format_recent_window_label(value: Any) -> str:
    """Render the recent-window value as a short Chinese label."""
    recent_days = coerce_recent_window_days(value, 0.0, 0.0)
    if recent_days <= 0:
        return "不限"
    if recent_days < 1:
        hours = recent_days * 24
        return f"{hours:g}小时"
    return f"{recent_days:g}天"


def describe_recent_window(value: Any, by_created: bool = False) -> str:
    """Describe the recent-window value for log lines."""
    label = format_recent_window_label(value)
    if label == "不限":
        return "不限创建时间" if by_created else "不限时间范围内"
    if by_created:
        return f"最近创建{label}"
    return f"最近{label}内"


def format_wait_range_label(min_seconds: Any, max_seconds: Any) -> str:
    try:
        min_value = float(min_seconds)
        max_value = float(max_seconds)
    except Exception:
        return "3-8"
    if abs(min_value - max_value) < 1e-9:
        return f"{min_value:g}"
    return f"{min_value:g}-{max_value:g}"


def apply_lottery_runtime_overrides(
    cfg_dict: Dict[str, Any],
    lottery_settings: Optional[Any],
    *,
    set_runtime_cfg_attr: Callable[[str, Any], None],
    reset_settings_cache: Optional[Callable[[], None]] = None,
    log: Optional[Callable[[str], None]] = None,
    headless: Optional[bool] = None,
    profile_dir: Optional[str] = None,
) -> None:
    """Apply lottery-mode runtime overrides into ``cfg_dict`` and the live cfg.

    ``ai_reply_interval_minutes`` is hard-coded to ``0`` so the lottery
    pacing model (browse-wait + per-run cap) is the only knob; any leftover
    user value is intentionally discarded.
    """
    if not isinstance(cfg_dict, dict) or lottery_settings is None:
        return

    cfg_dict["proxy"] = lottery_settings.proxy
    cfg_dict["ai_reply_keywords"] = ",".join(lottery_settings.include_keywords)
    cfg_dict["ai_reply_exclude_keywords"] = ",".join(lottery_settings.exclude_keywords)
    cfg_dict["ai_context_reply_target"] = lottery_settings.context_replies
    cfg_dict["ai_reply_min_existing_replies"] = lottery_settings.min_existing_replies
    cfg_dict["ai_recent_days"] = lottery_settings.recent_window_days
    cfg_dict["recent_days"] = lottery_settings.recent_window_days
    cfg_dict["ai_reply_interval_minutes"] = 0
    cfg_dict["ai_reply_max_per_run"] = lottery_settings.max_per_run
    cfg_dict["wait_min"] = lottery_settings.wait_min_seconds
    cfg_dict["wait_max"] = lottery_settings.wait_max_seconds
    cfg_dict["lottery_monitor_include_existing"] = lottery_settings.include_existing
    cfg_dict["lottery_state_dir"] = lottery_settings.state_dir
    if headless is not None:
        cfg_dict["headless"] = bool(headless)
    if profile_dir:
        cfg_dict["profile_dir"] = str(profile_dir)

    set_runtime_cfg_attr("proxy_server", lottery_settings.proxy)
    set_runtime_cfg_attr("ai_reply_keywords", cfg_dict["ai_reply_keywords"])
    set_runtime_cfg_attr("ai_reply_exclude_keywords", cfg_dict["ai_reply_exclude_keywords"])
    set_runtime_cfg_attr("ai_reply_context_replies", lottery_settings.context_replies)
    set_runtime_cfg_attr(
        "ai_reply_min_existing_replies",
        lottery_settings.min_existing_replies,
    )
    set_runtime_cfg_attr("ai_reply_interval_minutes", 0)
    set_runtime_cfg_attr("ai_reply_max_per_run", lottery_settings.max_per_run)
    if reset_settings_cache is not None:
        try:
            reset_settings_cache()
        except Exception:
            pass

    if callable(log):
        log(
            "抽奖AI运行参数："
            f"关键词={cfg_dict['ai_reply_keywords']} | "
            f"上下文={lottery_settings.context_replies} | "
            f"最小回复={lottery_settings.min_existing_replies} | "
            f"排除标题关键词={cfg_dict['ai_reply_exclude_keywords'] or '无'} | "
            f"最近窗口={format_recent_window_label(lottery_settings.recent_window_days)} | "
            f"等待={format_wait_range_label(cfg_dict['wait_min'], cfg_dict['wait_max'])} | "
            f"单轮上限={lottery_settings.max_per_run}"
        )
