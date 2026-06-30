#!/usr/bin/env python3
"""刷新 API 客户端的 cookies.json。

使用与 GUI 相同的 Chrome profile（已有登录态）headless 访问论坛，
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
from urllib.error import URLError
from urllib.request import urlopen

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
DEFAULT_CDP_ENDPOINT = "http://127.0.0.1:9222"
LOGIN_URL = "https://linux.do"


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


def refresh_cookies(profile_dir: Path, proxy: str = "") -> bool:
    """用 headless Chrome 访问论坛，提取 cookie 写入 API 路径。"""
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
    log.info("启动 headless 浏览器...")

    driver = None
    try:
        driver = create_browser_page(
            headless=True,
            proxy=proxy or None,
            user_data_dir=str(profile_dir),
            window_size="1200,900",
        )

        # 访问论坛首页
        log.info("访问 https://linux.do ...")
        driver.get("https://linux.do")
        time.sleep(5)

        # 检查是否需要处理 CF challenge
        from ai_comment_core.cloudflare import CloudflareDetector
        detector = CloudflareDetector()
        if detector.has_challenge(driver):
            log.warning("检测到 Cloudflare 挑战，尝试处理...")
            from seleniumbase_uc import ChallengeHandler
            handler = ChallengeHandler()
            if handler.handle(driver):
                log.info("挑战处理成功")
                time.sleep(3)
            else:
                log.error("无法自动处理 Cloudflare 挑战，请手动通过 GUI 登录")
                return False

        # 提取 cookie
        browser_cookies = driver.get_cookies()
        if not browser_cookies:
            log.error("未获取到任何 cookie")
            return False

        cookie_dict = {}
        for c in browser_cookies:
            name = c.get("name")
            value = c.get("value")
            if name and value:
                cookie_dict[name] = value

        if not cookie_dict.get("cf_clearance"):
            log.warning("未获取到 cf_clearance cookie — Cloudflare 可能仍在拦截")

        if not cookie_dict.get("_t"):
            log.warning("未获取到 _t cookie — 论坛登录态可能已失效")

        # 写入 API 客户端路径
        API_COOKIE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(API_COOKIE_PATH, "w", encoding="utf-8") as f:
            json.dump(cookie_dict, f, ensure_ascii=False, indent=2)

        log.info(
            f"已写入 {len(cookie_dict)} 个 cookie 到 {API_COOKIE_PATH}"
            f" (cf_clearance={'YES' if cookie_dict.get('cf_clearance') else 'NO'},"
            f" _t={'YES' if cookie_dict.get('_t') else 'NO'})"
        )
        return True

    except Exception as e:
        log.error(f"刷新失败: {e}")
        return False
    finally:
        if driver:
            try:
                driver.quit()
            except Exception:
                pass


def _normalise_cdp_endpoint(endpoint: str) -> str:
    endpoint = endpoint.strip().rstrip("/")
    if not endpoint:
        return DEFAULT_CDP_ENDPOINT
    if endpoint.startswith("ws://") or endpoint.startswith("wss://"):
        return endpoint
    if not endpoint.startswith("http://") and not endpoint.startswith("https://"):
        return f"http://{endpoint}"
    return endpoint


def _browser_websocket_url(endpoint: str) -> str:
    endpoint = _normalise_cdp_endpoint(endpoint)
    if endpoint.startswith("ws://") or endpoint.startswith("wss://"):
        return endpoint
    with urlopen(f"{endpoint}/json/version", timeout=2) as response:
        payload = json.loads(response.read().decode("utf-8"))
    websocket_url = payload.get("webSocketDebuggerUrl")
    if not websocket_url:
        raise RuntimeError("CDP endpoint did not expose webSocketDebuggerUrl")
    return str(websocket_url)


def _load_cookies_from_cdp(endpoint: str, domain: str = "linux.do") -> dict[str, str]:
    """Read Linux.do cookies from a running Chrome DevTools endpoint."""
    try:
        import websocket
    except ImportError as exc:
        raise RuntimeError("websocket-client is required for CDP cookie sync") from exc

    ws = websocket.create_connection(
        _browser_websocket_url(endpoint),
        timeout=5,
        suppress_origin=True,
    )
    try:
        ws.send(json.dumps({"id": 1, "method": "Storage.getCookies"}))
        while True:
            message = json.loads(ws.recv())
            if message.get("id") != 1:
                continue
            if "error" in message:
                raise RuntimeError(f"CDP Storage.getCookies failed: {message['error']}")
            rows = message.get("result", {}).get("cookies", [])
            cookies: dict[str, str] = {}
            for row in rows:
                if not isinstance(row, dict):
                    continue
                host = str(row.get("domain") or "")
                name = str(row.get("name") or "")
                value = row.get("value")
                if not name or value is None:
                    continue
                if host == domain or host.endswith(f".{domain}"):
                    cookies[name] = str(value)
            return cookies
    finally:
        ws.close()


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

    API_COOKIE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(API_COOKIE_PATH, "w", encoding="utf-8") as f:
        json.dump(cookies, f, ensure_ascii=False, indent=2)
    log.info(f"已通过 CDP 同步 {len(cookies)} 个 cookie 到 {API_COOKIE_PATH}")
    return True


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


def main():
    import argparse
    parser = argparse.ArgumentParser(description="刷新 API 客户端 cookie")
    parser.add_argument("--once", action="store_true", help="刷新一次后退出（默认行为）")
    parser.add_argument("--loop", action="store_true", help="持续运行，每 2 小时刷新一次")
    parser.add_argument("--open-browser-on-failure", action="store_true",
                        help="刷新失败时自动打开项目 Chrome profile 供手动登录")
    parser.add_argument("--interval", type=int, default=7200, help="循环间隔秒数（默认 7200 = 2小时）")
    parser.add_argument("--proxy", type=str, default="", help="代理地址（留空则不使用）")
    parser.add_argument("--profile", type=str, default="", help="Chrome profile 目录路径")
    args = parser.parse_args()

    if args.once and args.loop:
        parser.error("--once 不能和 --loop 同时使用")

    profile_dir = Path(args.profile) if args.profile else get_profile_dir()

    if args.loop:
        log.info(f"循环模式启动，间隔 {args.interval} 秒")
        while True:
            if not sync_cookies_from_cdp():
                refresh_cookies(profile_dir, proxy=args.proxy)
            log.info(f"下次刷新: {args.interval} 秒后")
            time.sleep(args.interval)
    else:
        success = sync_cookies_from_cdp() or refresh_cookies(profile_dir, proxy=args.proxy)
        if success:
            sys.exit(0)
        if args.open_browser_on_failure and open_login_browser(profile_dir):
            print("浏览器已打开，请完成登录/Cloudflare 后再次刷新 Cookie")
            sys.exit(2)
        sys.exit(1)


if __name__ == "__main__":
    main()
