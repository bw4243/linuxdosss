#!/usr/bin/env python3
"""刷新 API 客户端的 cookies.json。

使用与 GUI 相同的 Chrome profile（已有登录态）访问论坛，
获取有效的 cf_clearance + session cookie，写入 API 客户端路径。

用法：
    python3 refresh_api_cookies.py          # 使用默认 profile
    python3 refresh_api_cookies.py --once   # 刷新一次后退出
    python3 refresh_api_cookies.py --loop   # 每 2 小时自动刷新

Web Admin 启动前运行一次即可让 watch scan 正常工作。
"""

import json
import os
import shutil
import subprocess
import sys
import time
import logging
from pathlib import Path

from ai_comment_core.anti_cf_session import (
    DEFAULT_CDP_ENDPOINT,
    browser_websocket_url,
    load_cookies_from_cdp,
    normalise_cdp_endpoint,
)
from profile_lock import acquire_profile_lock

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger(__name__)

# 项目根目录
ROOT = Path(__file__).resolve().parent

# API 客户端 cookie 路径
API_COOKIE_PATH = Path(
    os.environ.get("USER_DATA_DIR_PATH", str(ROOT / "dev_data" / "user_data"))
) / "cookies.json"

# GUI 使用的 Chrome profile 目录
DEFAULT_PROFILE_DIR = ROOT / "browser_data" / "uc_profile"
LOGIN_URL = "https://linux.do"


def _page_has_challenge(page) -> bool:
    """Return challenge status through the shared browser protocol when possible."""
    if hasattr(page, "has_human_verification"):
        try:
            return bool(page.has_human_verification(strict=True))
        except TypeError:
            return bool(page.has_human_verification())

    try:
        from ai_comment_core.cloudflare import CloudflareDetector
        return CloudflareDetector().has_challenge(page, strict=True)
    except Exception:
        return False


def _handle_page_challenge(page) -> bool:
    """Try to clear an active challenge using the current browser backend."""
    if hasattr(page, "try_handle_bot_challenge"):
        try:
            page.try_handle_bot_challenge(wait_time=4.0, strict=True)
        except TypeError:
            try:
                page.try_handle_bot_challenge(wait_time=4.0)
            except TypeError:
                page.try_handle_bot_challenge()
        except Exception:
            return False
        return not _page_has_challenge(page)

    try:
        from seleniumbase_uc import ChallengeHandler
        return bool(ChallengeHandler().handle(page, wait_time=4.0, strict=True))
    except Exception:
        return False


def _page_cookies(page) -> list[dict]:
    """Read cookies from either the browser protocol or a raw Selenium driver."""
    if hasattr(page, "cookies"):
        raw_cookies = page.cookies()
    elif hasattr(page, "get_cookies"):
        raw_cookies = page.get_cookies()
    elif hasattr(page, "driver") and hasattr(page.driver, "get_cookies"):
        raw_cookies = page.driver.get_cookies()
    else:
        raise AttributeError("browser page does not expose cookies() or get_cookies()")

    if isinstance(raw_cookies, dict):
        return [
            {"name": str(name), "value": str(value)}
            for name, value in raw_cookies.items()
            if value is not None and value != ""
        ]
    if isinstance(raw_cookies, list):
        return raw_cookies
    return []


def _flat_cookie_dict(browser_cookies: list[dict]) -> dict[str, str]:
    cookie_dict: dict[str, str] = {}
    for cookie in browser_cookies:
        if not isinstance(cookie, dict):
            continue
        name = cookie.get("name")
        value = cookie.get("value")
        if name and value:
            cookie_dict[str(name)] = str(value)
    return cookie_dict


def _has_complete_api_cookie_set(cookies: dict[str, str]) -> bool:
    return bool(
        cookies.get("_t")
        and cookies.get("_forum_session")
        and cookies.get("cf_clearance")
    )


def _check_api_cookie_path_consistency() -> Path | None:
    """Verify API_COOKIE_PATH matches CookieManager's path.  Return the
    validated path on success, or log an error and return None when they
    diverge; callers MUST NOT write cookies when this returns None."""
    try:
        from ai_comment_core.cookie_manager import CookieManager

        manager = CookieManager()
    except Exception as exc:
        log.warning("Cannot import CookieManager to verify cookie path: %s", exc)
        return API_COOKIE_PATH

    mgr_path = manager.cookie_file.resolve()
    api_path = API_COOKIE_PATH.resolve()
    if mgr_path != api_path:
        log.error(
            "API_COOKIE_PATH (%s) does not match CookieManager.cookie_file (%s). "
            "Cookies will NOT be written. Set USER_DATA_DIR_PATH to align both paths.",
            api_path,
            mgr_path,
        )
        return None
    return api_path


def save_api_cookies(cookies: dict[str, str]) -> bool:
    """Write the complete cookie set through CookieManager so that
    ``cf_clearance`` meta (issued_at) stays in sync with ``cookies.json``.

    Returns True on success.
    """
    target = _check_api_cookie_path_consistency()
    if target is None:
        return False
    if not _has_complete_api_cookie_set(cookies):
        log.error(
            "Refusing to write incomplete cookie set "
            "(cf_clearance=%s, _t=%s, _forum_session=%s)",
            "YES" if cookies.get("cf_clearance") else "NO",
            "YES" if cookies.get("_t") else "NO",
            "YES" if cookies.get("_forum_session") else "NO",
        )
        return False
    try:
        from ai_comment_core.cookie_manager import CookieManager

        CookieManager().save_cookies(cookies)
    except Exception as exc:
        log.error("CookieManager.save_cookies failed: %s", exc)
        return False
    log.info(
        "Wrote %d cookies to %s (cf_clearance=%s, _t=%s)",
        len(cookies),
        target,
        "YES" if cookies.get("cf_clearance") else "NO",
        "YES" if cookies.get("_t") else "NO",
    )
    return True


def get_profile_dir() -> Path:
    """获取 Chrome profile 目录，优先读环境变量。"""
    env_dir = os.environ.get("LINUXDO_USER_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    # 尝试从 GUI settings 读取
    gui_settings_path = ROOT / "user_data" / "gui_settings.json"
    if gui_settings_path.exists():
        try:
            with open(gui_settings_path, "r", encoding="utf-8") as f:
                settings = json.load(f)
            profile = settings.get("browse", {}).get("profile_dir", "")
            if profile and profile.strip():
                return Path(profile.strip())
        except Exception:
            pass
    return DEFAULT_PROFILE_DIR


def refresh_cookies(profile_dir: Path, proxy: str = "", *, headless: bool = False) -> bool:
    """用 Chrome 访问论坛，提取 cookie 写入 API 路径。默认 headed 以减少 headless 指纹带来的重复 challenge。"""
    try:
        from browser_factory import create_browser_page
    except ImportError:
        log.error("seleniumbase_uc 不可用，请确认 seleniumbase 已安装")
        return False

    if not profile_dir.exists():
        log.error(f"Chrome profile 目录不存在: {profile_dir}")
        log.error("请先通过 GUI 登录一次论坛以创建 profile")
        return False

    log.info(f"使用 Chrome profile: {profile_dir}")
    log.info("启动 %s 浏览器...", "headless" if headless else "headed")

    profile_lock = acquire_profile_lock()
    if profile_lock is None:
        log.error("Chrome profile is already in use by another maintenance process")
        return False

    driver = None
    try:
        driver = create_browser_page(
            headless=headless,
            proxy=proxy or None,
            user_data_dir=str(profile_dir),
            window_size="1920,1080",
        )

        # 访问论坛首页
        log.info("访问 https://linux.do ...")
        driver.get("https://linux.do")
        time.sleep(5)

        # 检查是否需要处理 CF challenge
        if _page_has_challenge(driver):
            log.warning("检测到 Cloudflare 挑战，尝试处理...")
            if _handle_page_challenge(driver):
                log.info("挑战处理成功")
                time.sleep(3)
            else:
                log.error("无法自动处理 Cloudflare 挑战，请手动通过 GUI 登录")
                return False

        # 提取 cookie
        browser_cookies = _page_cookies(driver)
        if not browser_cookies:
            log.error("未获取到任何 cookie")
            return False

        cookie_dict = _flat_cookie_dict(browser_cookies)

        if not _has_complete_api_cookie_set(cookie_dict):
            log.error(
                "未获取到完整 cookie 集合 "
                f"(cf_clearance={'YES' if cookie_dict.get('cf_clearance') else 'NO'},"
                f" _t={'YES' if cookie_dict.get('_t') else 'NO'},"
                f" _forum_session={'YES' if cookie_dict.get('_forum_session') else 'NO'})"
            )
            return False

        return save_api_cookies(cookie_dict)

    except Exception as e:
        log.error(f"刷新失败: {e}")
        return False
    finally:
        profile_lock.release()
        if driver:
            try:
                driver.quit()
            except Exception:
                pass


def _normalise_cdp_endpoint(endpoint: str) -> str:
    return normalise_cdp_endpoint(endpoint)


def _browser_websocket_url(endpoint: str) -> str:
    return browser_websocket_url(endpoint)


def _load_cookies_from_cdp(endpoint: str, domain: str = "linux.do") -> dict[str, str]:
    """Read Linux.do cookies from a running Chrome DevTools endpoint."""
    return load_cookies_from_cdp(endpoint, domain=domain)


def sync_cookies_from_cdp() -> bool:
    """Import cookies from an already-open Chrome with remote debugging enabled."""
    endpoint = os.environ.get("CDP_ENDPOINT") or DEFAULT_CDP_ENDPOINT
    try:
        cookies = _load_cookies_from_cdp(endpoint)
    except Exception as exc:
        log.debug(f"CDP cookie sync unavailable: {exc}")
        return False
    if not (cookies.get("_t") and cookies.get("_forum_session") and cookies.get("cf_clearance")):
        log.debug("CDP cookie sync did not find a complete Linux.do session")
        return False

    return save_api_cookies(cookies)


def open_login_browser(profile_dir: Path) -> bool:
    """Open the project Chrome profile for manual Linux.do login."""
    browser = (
        os.environ.get("LINUXDO_LOGIN_BROWSER")
        or shutil.which("google-chrome")
        or shutil.which("chromium")
        or shutil.which("chromium-browser")
    )
    if not browser:
        log.error("未找到 Chrome/Chromium，无法自动打开登录浏览器")
        return False

    port = os.environ.get("CHROME_REMOTE_DEBUGGING_PORT", "9222")
    command = [
        browser,
        f"--user-data-dir={profile_dir}",
        "--profile-directory=Default",
        f"--remote-debugging-port={port}",
        "--remote-allow-origins=*",
        LOGIN_URL,
    ]
    try:
        subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        log.error(f"打开登录浏览器失败: {exc}")
        return False

    log.info(f"已打开登录浏览器: {profile_dir}")
    return True


def wait_for_manual_cookie_sync(timeout: int, interval: int = 2) -> bool:
    """Wait for the opened login browser to expose complete cookies over CDP."""
    deadline = time.time() + max(0, timeout)
    while time.time() <= deadline:
        if sync_cookies_from_cdp():
            return True
        time.sleep(interval)
    return False


def main():
    import argparse
    parser = argparse.ArgumentParser(description="刷新 API 客户端 cookie")
    parser.add_argument("--once", action="store_true", help="刷新一次后退出（默认行为）")
    parser.add_argument("--loop", action="store_true", help="持续运行，每 2 小时刷新一次")
    parser.add_argument("--open-browser-on-failure", action="store_true",
                        help="刷新失败时自动打开项目 Chrome profile 供手动登录")
    parser.add_argument("--manual-timeout", type=int, default=0,
                        help="打开登录浏览器后等待人工完成登录/Cloudflare 并自动同步的秒数，0 表示不等待")
    parser.add_argument("--interval", type=int, default=7200, help="循环间隔秒数（默认 7200 = 2小时）")
    parser.add_argument("--proxy", type=str, default="", help="代理地址（留空则不使用）")
    parser.add_argument("--profile", type=str, default="", help="Chrome profile 目录路径")
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Use headless mode. Not recommended when refreshing cf_clearance.",
    )
    args = parser.parse_args()

    if args.once and args.loop:
        parser.error("--once 不能和 --loop 同时使用")

    profile_dir = Path(args.profile) if args.profile else get_profile_dir()

    if args.loop:
        log.info(f"循环模式启动，间隔 {args.interval} 秒")
        while True:
            if not sync_cookies_from_cdp():
                refresh_cookies(profile_dir, proxy=args.proxy, headless=args.headless)
            log.info(f"下次刷新: {args.interval} 秒后")
            time.sleep(args.interval)
    else:
        success = sync_cookies_from_cdp() or refresh_cookies(profile_dir, proxy=args.proxy, headless=args.headless)
        if success:
            sys.exit(0)
        if args.open_browser_on_failure and open_login_browser(profile_dir):
            if args.manual_timeout > 0:
                log.info(f"等待人工完成登录/Cloudflare，最长 {args.manual_timeout} 秒...")
                if wait_for_manual_cookie_sync(args.manual_timeout):
                    log.info("已检测到完整 cookie，刷新完成")
                    sys.exit(0)
            print("浏览器已打开，请完成登录/Cloudflare 后再次刷新 Cookie")
            sys.exit(2)
        sys.exit(1)


if __name__ == "__main__":
    main()
