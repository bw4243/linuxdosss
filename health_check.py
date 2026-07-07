#!/usr/bin/env python3
"""Health check for the Linux.do cookie / session state.

Checks:
- cookies.json exists and is readable
- _t, _forum_session, cf_clearance are present
- cf_clearance age is known (not None means CookieManager.meta is synced)
- /latest.json API probe returns 200
- Cooldown: if the last N checks all failed, does NOT retry
  (avoids hammering Cloudflare with failing requests)

Usage:
    python health_check.py                  # print summary, exit non-zero if unhealthy
    python health_check.py --json           # machine-readable JSON
    python health_check.py --quiet          # exit 0/1 only, no output

Exit codes:
    0 - healthy (all checks pass)
    1 - warning (cf_clearance is old or missing but auth cookies present)
    2 - error (auth cookies missing, API probe fails, or cookies.json absent)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent
HEALTH_LOG_PATH = ROOT / "logs" / "cookie-health.jsonl"
MAX_LOG_ENTRIES = 100


def _load_cookies() -> dict[str, str]:
    try:
        from ai_comment_core.cookie_manager import CookieManager
        return CookieManager().load_cookies()
    except Exception:
        return {}


def _get_cf_clearance_age() -> Optional[int]:
    try:
        from ai_comment_core.cookie_manager import CookieManager
        return CookieManager().get_cf_clearance_age_seconds()
    except Exception:
        return None


def _cookies_file_exists() -> bool:
    try:
        from ai_comment_core.cookie_manager import CookieManager

        return Path(CookieManager().cookie_file).exists()
    except Exception:
        return False


def _probe_api() -> dict[str, Any]:
    """Hit /latest.json with curl_cffi to verify the session works."""
    result: dict[str, Any] = {"status_code": None, "error": None, "ok": False}

    try:
        from ai_comment_core.anti_cf_session import (
            choose_impersonate,
            get_curl_cffi_requests,
        )
        from ai_comment_core.config import cfg
    except Exception as exc:
        result["error"] = f"Import failed: {exc}"
        return result

    cookies = _load_cookies()
    if not cookies:
        result["error"] = "No cookies to probe with"
        return result

    curl = get_curl_cffi_requests()
    if curl is None:
        result["error"] = "curl_cffi not installed"
        return result

    try:
        resp = curl.get(
            f"{cfg.base_url}/latest.json",
            headers={
                "Accept": "application/json",
                "X-Requested-With": "XMLHttpRequest",
            },
            cookies=cookies,
            timeout=15,
            impersonate=choose_impersonate(cfg.user_agent),
        )
        result["status_code"] = resp.status_code
        if resp.status_code == 200:
            result["ok"] = True
        else:
            body = (resp.text or "")[:500]
            result["error"] = f"HTTP {resp.status_code}: {body}"
    except Exception as exc:
        result["error"] = str(exc)

    return result


def _rotate_health_log(entry: dict[str, Any]) -> None:
    """Append to the JSONL log, keeping at most MAX_LOG_ENTRIES."""
    try:
        HEALTH_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        lines = []
        if HEALTH_LOG_PATH.exists():
            lines = HEALTH_LOG_PATH.read_text(encoding="utf-8").strip().split("\n")
        lines.append(json.dumps(entry, ensure_ascii=False))
        # Keep tail
        if len(lines) > MAX_LOG_ENTRIES:
            lines = lines[-MAX_LOG_ENTRIES:]
        HEALTH_LOG_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception:
        pass


def _recent_failure_streak(threshold_minutes: float = 30.0) -> int:
    """Count how many consecutive recent checks were unhealthy."""
    if not HEALTH_LOG_PATH.exists():
        return 0
    try:
        lines = HEALTH_LOG_PATH.read_text(encoding="utf-8").strip().split("\n")
    except Exception:
        return 0

    streak = 0
    now = time.time()
    for line in reversed(lines):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if now - entry.get("ts", 0) > threshold_minutes * 60:
            break
        if not entry.get("healthy", False):
            streak += 1
        else:
            break
    return streak


def run_health_check(probe_api: bool = True, cooldown_threshold: int = 5) -> dict[str, Any]:
    now = time.time()
    result: dict[str, Any] = {
        "ts": now,
        "healthy": False,
        "status": "error",
        "cookies_file_exists": False,
        "has_auth": False,
        "has_cf_clearance": False,
        "cf_clearance_age_seconds": None,
        "cf_clearance_age_hours": None,
        "api_probe": None,
        "failure_streak": 0,
        "cooldown_active": False,
        "errors": [],
    }

    # Check failure streak for cooldown
    streak = _recent_failure_streak()
    result["failure_streak"] = streak
    if streak >= cooldown_threshold:
        result["cooldown_active"] = True
        result["errors"].append(
            f"Cooldown active: {streak} consecutive failures in recent window"
        )
        # Still report truth but don't probe API
        probe_api = False

    result["cookies_file_exists"] = _cookies_file_exists()
    cookies = _load_cookies()

    if not cookies:
        result["errors"].append("cookies.json is empty or missing")
    else:
        result["has_auth"] = bool(cookies.get("_t") and cookies.get("_forum_session"))
        result["has_cf_clearance"] = bool(cookies.get("cf_clearance"))
        if not result["has_auth"]:
            result["errors"].append("Missing auth cookies (_t, _forum_session)")
        if not result["has_cf_clearance"]:
            result["errors"].append("Missing cf_clearance cookie")

    # cf_clearance age
    age = _get_cf_clearance_age()
    result["cf_clearance_age_seconds"] = age
    if age is not None:
        result["cf_clearance_age_hours"] = round(age / 3600, 1)
        if age > 24 * 3600:
            result["errors"].append(f"cf_clearance is {result['cf_clearance_age_hours']}h old (>24h)")
    else:
        if result["has_cf_clearance"]:
            result["errors"].append("cf_clearance age unknown - CookieManager meta not synced")

    # API probe
    if probe_api and result["has_auth"] and not result["cooldown_active"]:
        result["api_probe"] = _probe_api()
        if not result["api_probe"]["ok"]:
            result["errors"].append(f"API probe failed: {result['api_probe'].get('error', 'unknown')}")

    # Determine status
    fatal = (
        not result["cookies_file_exists"]
        or not result["has_auth"]
        or result["cooldown_active"]
        or bool(result["api_probe"] and not result["api_probe"]["ok"])
    )
    if not result["errors"]:
        result["healthy"] = True
        result["status"] = "ok"
    elif not fatal and result["has_auth"]:
        result["status"] = "warning"
        result["healthy"] = True  # Warning is still usable
    else:
        result["status"] = "error"
        result["healthy"] = False

    _rotate_health_log(result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Linux.do cookie / session health check")
    parser.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    parser.add_argument("--quiet", action="store_true", help="No output; exit code only")
    parser.add_argument("--no-probe", action="store_true", help="Skip the /latest.json API probe")
    parser.add_argument("--cooldown", type=int, default=5,
                        help="Max consecutive failures before cooldown (default: 5)")
    args = parser.parse_args()

    result = run_health_check(
        probe_api=not args.no_probe,
        cooldown_threshold=args.cooldown,
    )

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif not args.quiet:
        status_icon = "OK" if result["status"] == "ok" else ("WARN" if result["status"] == "warning" else "ERROR")
        print(f"[{status_icon}] status={result['status']}")
        print(f"  cookies_file: {'present' if result['cookies_file_exists'] else 'MISSING'}")
        print(f"  auth cookies: {'present' if result['has_auth'] else 'MISSING'}")
        print(f"  cf_clearance: {'present' if result['has_cf_clearance'] else 'MISSING'}", end="")
        age_h = result.get("cf_clearance_age_hours")
        if age_h is not None:
            print(f" (age={age_h}h)")
        else:
            print(" (age=UNKNOWN)")
        if result["api_probe"]:
            probe = result["api_probe"]
            if probe.get("ok"):
                print(f"  API probe: 200 OK")
            else:
                print(f"  API probe: {probe.get('status_code', '?')} {probe.get('error', '')}")
        if result["cooldown_active"]:
            print(f"  COOLDOWN: {result['failure_streak']} consecutive failures - skipping API probe")
        for err in result["errors"]:
            print(f"  error: {err}")

    if result["status"] == "warning":
        return 1
    if result["healthy"]:
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
