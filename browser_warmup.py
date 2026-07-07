#!/usr/bin/env python3
"""Manual profile warmup script for Cloudflare challenge resolution.

Opens the project Chrome profile in a headed browser, navigates to
linux.do, and waits for the user to manually complete any Cloudflare
Turnstile / Managed Challenge.  Once a complete cookie set (_t,
_forum_session, cf_clearance) is detected, writes them through the
unified cookie path so the API client can use them.

Usage:
    python browser_warmup.py --url https://linux.do --wait 120
    python browser_warmup.py --profile browser_data/uc_profile --wait 60

For cron / headless environments that still need a display:
    xvfb-run -a --server-args="-screen 0 1920x1080x24" \\
      python browser_warmup.py --profile browser_data/uc_profile --wait 120

IMPORTANT: This script does NOT automatically solve Turnstile.
It waits for a HUMAN to click the checkbox in the visible browser
window.  Running it unattended under xvfb is only useful when the
profile already has a valid cf_clearance that just needs refreshing.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Optional

# Project root
ROOT = Path(__file__).resolve().parent

# Profile lock path - shared with refresh_api_cookies.py
PROFILE_LOCK_PATH = Path("/tmp/linuxdosss-profile.lock")
_PROFILE_LOCK = None

LOGIN_URL = "https://linux.do"
DEFAULT_PROFILE_DIR = ROOT / "browser_data" / "uc_profile"

# Minimum interval between challenge checks
POLL_INTERVAL = 3.0


def _timestamp() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _log(msg: str) -> None:
    print(f"[warmup {_timestamp()}] {msg}", flush=True)


def _acquire_profile_lock() -> bool:
    """Try to acquire the profile lock. Return True on success."""
    global _PROFILE_LOCK
    from profile_lock import acquire_profile_lock

    if _PROFILE_LOCK is not None:
        return False
    lock = acquire_profile_lock(PROFILE_LOCK_PATH)
    if lock is None:
        return False
    _PROFILE_LOCK = lock
    return True


def _release_profile_lock() -> None:
    global _PROFILE_LOCK
    if _PROFILE_LOCK is None:
        return
    _PROFILE_LOCK.release()
    _PROFILE_LOCK = None


def _clean_stale_singleton_locks(profile_dir: Path) -> None:
    """Remove stale SingletonLock files only when no Chrome process is using them."""
    import subprocess

    try:
        result = subprocess.run(
            ["lsof", str(profile_dir)],
            capture_output=True, text=True, timeout=5,
        )
        if str(profile_dir) in (result.stdout or "") + (result.stderr or ""):
            _log("Profile is in use by another process; skipping SingletonLock cleanup")
            return
    except Exception as exc:
        _log(f"Cannot verify profile usage ({exc}); skipping SingletonLock cleanup")
        return

    for lock_name in ("SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"):
        lock_path = profile_dir / lock_name
        try:
            lock_path.unlink(missing_ok=True)
        except Exception:
            pass
        if lock_name == "SingletonLock":
            for suffix in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
                p = profile_dir / suffix
                try:
                    if p.is_symlink() or p.is_file():
                        p.unlink()
                except Exception:
                    pass


def _page_has_challenge(page) -> bool:
    """Return True if the current page shows a CF challenge."""
    if hasattr(page, "has_human_verification"):
        try:
            return bool(page.has_human_verification(strict=True))
        except TypeError:
            return bool(page.has_human_verification())
    return False


def _page_cookies(page) -> dict[str, str]:
    """Extract cookies from a browser page into a flat dict."""
    if hasattr(page, "cookies"):
        raw = page.cookies()
    elif hasattr(page, "get_cookies"):
        raw = page.get_cookies()
    elif hasattr(page, "driver") and hasattr(page.driver, "get_cookies"):
        raw = page.driver.get_cookies()
    else:
        return {}

    if isinstance(raw, dict):
        raw = [{"name": k, "value": v} for k, v in raw.items() if v]

    result: dict[str, str] = {}
    for c in (raw or []):
        if not isinstance(c, dict):
            continue
        name = c.get("name")
        value = c.get("value")
        if name and value:
            result[str(name)] = str(value)
    return result


def _has_complete_cookies(cookies: dict[str, str]) -> bool:
    return bool(
        cookies.get("_t")
        and cookies.get("_forum_session")
        and cookies.get("cf_clearance")
    )


def _save_cookies(cookies: dict[str, str]) -> bool:
    """Write cookies through the unified path (CookieManager)."""
    try:
        from refresh_api_cookies import save_api_cookies
        return save_api_cookies(cookies)
    except ImportError:
        _log("ERROR: Cannot import save_api_cookies from refresh_api_cookies")
        return False


def warmup(
    url: str = LOGIN_URL,
    profile_dir: Optional[Path] = None,
    max_wait_seconds: float = 120.0,
    proxy: str = "",
) -> int:
    """Run the warmup flow. Returns 0 on success, 1 on failure."""
    from browser_factory import create_browser_page

    profile = Path(profile_dir or DEFAULT_PROFILE_DIR)
    if not profile.exists():
        _log(f"Profile directory does not exist: {profile}")
        _log("Run the GUI or open_login_browser first to create the profile")
        return 1

    if not _acquire_profile_lock():
        _log("Another process (GUI, refresh, or warmup) is using the profile. Exiting.")
        return 1

    try:
        _clean_stale_singleton_locks(profile)

        _log(f"Opening headed browser with profile: {profile}")
        driver = create_browser_page(
            headless=False,
            proxy=proxy or None,
            user_data_dir=str(profile),
            window_size="1920,1080",
        )

        try:
            _log(f"Navigating to {url} ...")
            driver.get(url)

            # --- Phase 1: wait for user to solve Turnstile ---
            deadline = time.time() + max_wait_seconds
            challenge_seen = False

            while time.time() < deadline:
                cookies = _page_cookies(driver)

                if _has_complete_cookies(cookies):
                    remaining = int(deadline - time.time())
                    _log(f"Complete cookie set detected (cf_clearance present, {remaining}s remaining)")
                    if _save_cookies(cookies):
                        _log("Cookies saved successfully via CookieManager")
                        return 0
                    else:
                        _log("WARNING: Cookie save failed. Will retry.")

                if _page_has_challenge(driver):
                    if not challenge_seen:
                        challenge_seen = True
                        _log("Cloudflare challenge detected - please solve it in the browser window")
                    remaining = int(deadline - time.time())
                    _log(f"Waiting for challenge to clear... ({remaining}s remaining)")
                elif not challenge_seen:
                    if not _has_complete_cookies(cookies):
                        missing = []
                        if not cookies.get("cf_clearance"):
                            missing.append("cf_clearance")
                        if not cookies.get("_t"):
                            missing.append("_t")
                        if not cookies.get("_forum_session"):
                            missing.append("_forum_session")
                        _log(f"Missing cookies: {', '.join(missing)}. You may need to log in manually.")

                time.sleep(POLL_INTERVAL)

            # Timed out
            cookies = _page_cookies(driver)
            if _has_complete_cookies(cookies):
                if _save_cookies(cookies):
                    _log("Cookies saved on final attempt")
                    return 0

            _log("Timed out waiting for complete cookie set")
            _log("Next step: python browser_warmup.py --wait 180  (to give more time)")
            return 1

        finally:
            try:
                driver.quit()
            except Exception:
                pass
    finally:
        _release_profile_lock()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Manually warm up the browser profile by completing Cloudflare challenge"
    )
    parser.add_argument("--url", default=LOGIN_URL, help="Target URL (default: linux.do)")
    parser.add_argument(
        "--profile",
        default=str(DEFAULT_PROFILE_DIR),
        help="Chrome profile directory",
    )
    parser.add_argument(
        "--wait", type=float, default=120.0,
        help="Max seconds to wait for manual challenge resolution (default: 120)",
    )
    parser.add_argument("--proxy", default="", help="Proxy address (optional)")
    args = parser.parse_args()

    sys.exit(warmup(
        url=args.url,
        profile_dir=Path(args.profile),
        max_wait_seconds=args.wait,
        proxy=args.proxy,
    ))


if __name__ == "__main__":
    main()
