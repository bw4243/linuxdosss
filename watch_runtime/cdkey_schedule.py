"""CDKey scheduling explanation helpers.

The current watch service invokes CDKey scan checks from the global
watch scan tick. CDKey has its own due interval, but the scan cannot
run more frequently than the global tick that calls it.
"""

from __future__ import annotations

from typing import Any


def _minutes(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 1
    return max(1, parsed)


def describe_cdkey_cadence(
    *,
    cdkey_scan_interval_minutes: Any,
    global_scan_interval_minutes: Any,
) -> dict[str, Any]:
    cdkey_interval = _minutes(cdkey_scan_interval_minutes)
    global_interval = _minutes(global_scan_interval_minutes)
    effective = max(cdkey_interval, global_interval)
    bounded = global_interval > cdkey_interval
    if bounded:
        note = (
            f"CDKey 配置周期为 {cdkey_interval} 分钟，但当前由全局 watch 扫描周期 "
            f"{global_interval} 分钟触发，因此实际最短约 {effective} 分钟。"
        )
    else:
        note = (
            f"CDKey 配置周期为 {cdkey_interval} 分钟；全局 watch 扫描周期 "
            f"{global_interval} 分钟不会放慢 CDKey 到期检查，实际最短约 {effective} 分钟。"
        )
    return {
        "configured_interval_minutes": cdkey_interval,
        "global_scan_interval_minutes": global_interval,
        "effective_min_interval_minutes": effective,
        "bounded_by_global_scan": bounded,
        "cadence_note": note,
    }


__all__ = ["describe_cdkey_cadence"]
