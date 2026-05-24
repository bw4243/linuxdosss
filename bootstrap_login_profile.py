# -*- coding: utf-8 -*-
"""
初始化 Linux.do 登录态脚本 (Cookie版强化)

用途：
1. 启动可见浏览器
2. 人工完成登录和 Turnstile
3. 保存 Cookie 到 cookies.json (主脚本优先使用)
4. 同时保留 profile 供兼容

推荐使用 --reset 第一次运行。
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from browser_factory import create_browser_page
from browser_paths import DEFAULT_PROFILE_DIR
from seleniumbase_uc import profile_has_browser_state


def load_dotenv(env_path=".env"):
    if not os.path.exists(env_path):
        return

    with open(env_path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class Logger:
    def _ts(self):
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def info(self, msg):
        print(f"[{self._ts()}] [INFO] {msg}")

    def ok(self, msg):
        print(f"[{self._ts()}] [OK] {msg}")

    def warn(self, msg):
        print(f"[{self._ts()}] [WARN] {msg}")

    def err(self, msg):
        print(f"[{self._ts()}] [ERROR] {msg}")


def parse_args():
    parser = argparse.ArgumentParser(
        description="初始化 Linux.do 登录态 (Cookie + Profile 双保险)"
    )
    parser.add_argument(
        "--proxy",
        default=os.environ.get("LINUXDO_PROXY") or None,
        help="代理地址，例如 127.0.0.1:7897",
    )
    parser.add_argument(
        "--user-data-dir",
        default=os.environ.get("LINUXDO_USER_DATA_DIR") or str(DEFAULT_PROFILE_DIR),
        help="浏览器用户数据目录",
    )
    parser.add_argument(
        "--login-url",
        default="https://linux.do/login",
        help="登录页地址",
    )
    parser.add_argument(
        "--check-url",
        default="https://linux.do",
        help="检查登录状态地址",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=600,
        help="等待人工登录超时时间（秒）",
    )
    parser.add_argument(
        "--keep-open",
        action="store_true",
        help="成功后保持浏览器打开",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="强制重置旧 profile 和 Cookie，重新干净登录",
    )
    return parser.parse_args()


def is_logged_in(page):
    return bool(page.ele("#current-user", timeout=2))


def dump_debug_artifacts(page, tag, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    html_path = out_dir / f"{timestamp}-{tag}.html"
    png_path = out_dir / f"{timestamp}-{tag}.png"
    html_path.write_text(page.page_source or "", encoding="utf-8")
    page.save_screenshot(png_path)
    return html_path, png_path


def wait_for_manual_login(page, check_url, timeout, log):
    log.info("请在浏览器中手动完成登录与人机验证，脚本将自动轮询登录状态...")
    deadline = time.time() + timeout
    last_notice_at = 0

    while time.time() < deadline:
        try:
            if is_logged_in(page):
                return True

            now = time.time()
            if now - last_notice_at >= 15:
                log.info("仍在等待人工完成验证/登录...")
                last_notice_at = now

            time.sleep(2)

            if not page.url.startswith(check_url):
                try:
                    page.get(check_url)
                except Exception:
                    page.stop_loading()
        except KeyboardInterrupt:
            raise
        except Exception:
            time.sleep(2)

    return False


def main():
    load_dotenv()
    args = parse_args()
    log = Logger()

    # Auto-migrate legacy cookies if using CloakBrowser
    from browser_factory import BACKEND
    if BACKEND == "cloakbrowser":
        from legacy_state_migrator import migrate_legacy_cookies
        from browser_paths import COOKIES_JSON, BROWSER_DATA_DIR
        migrate_legacy_cookies(COOKIES_JSON, BROWSER_DATA_DIR)

    if not sys.stdin or not sys.stdin.isatty():
        log.err("初始化登录态脚本必须在本地交互式终端中运行")
        sys.exit(1)

    user_data_dir = Path(args.user_data_dir).resolve()
    debug_dir = Path(__file__).resolve().parent / "downloaded_files"

    log.info(f"用户数据目录: {user_data_dir}")

    if args.reset:
        log.info("--reset 模式：清理旧状态...")
        from seleniumbase_uc import _cleanup_profile_locks
        _cleanup_profile_locks(user_data_dir)
        cookies_path = Path("browser_data") / "cookies.json"
        if cookies_path.exists():
            cookies_path.unlink()
            log.ok("已删除旧 cookies.json")
        log.ok("Profile 和 Cookie 已重置")

    log.info(
        f"本地状态目录: {'已存在' if profile_has_browser_state(user_data_dir) else '尚未发现'}"
    )
    if args.proxy:
        log.info(f"代理: {args.proxy}")

    page = None
    try:
        page = create_browser_page(
            headless=False,
            proxy=args.proxy,
            user_data_dir=str(user_data_dir),
            window_size="1360,960",
            logger=log,
        )
        log.ok("浏览器启动成功")

        page.get(args.check_url)
        time.sleep(2)
        if is_logged_in(page):
            log.ok("已检测到有效登录态，无需再次初始化")
            if args.keep_open:
                log.info("浏览器保持打开，按 Ctrl+C 结束")
                while True:
                    time.sleep(1)
            sys.exit(0)

        log.info("当前未登录，打开登录页...")
        page.get(args.login_url)
        time.sleep(2)

        if wait_for_manual_login(page, args.check_url, args.timeout, log):
            log.ok("登录成功，正在保存 Cookie...")
            cookies_path = Path("browser_data/cookies.json")
            cookies_path.parent.mkdir(parents=True, exist_ok=True)
            cookies_path.write_text(json.dumps(page.cookies(), indent=2, ensure_ascii=False))
            log.ok("Cookie 保存成功！主脚本将优先使用 Cookie 登录（更稳定）")
            log.ok(f"Profile 目录: {user_data_dir}")
            if args.keep_open:
                log.info("浏览器保持打开，按 Ctrl+C 结束")
                while True:
                    time.sleep(1)
            sys.exit(0)

        html_path, png_path = dump_debug_artifacts(page, "bootstrap-login-timeout", debug_dir)
        log.err("等待人工登录超时")
        log.warn(f"调试快照已保存: {html_path.name}, {png_path.name}")
        sys.exit(1)

    except KeyboardInterrupt:
        log.warn("用户中断初始化流程")
        sys.exit(1)
    except Exception as e:
        log.err(f"初始化失败: {e}")
        if page:
            try:
                html_path, png_path = dump_debug_artifacts(page, "bootstrap-exception", debug_dir)
                log.warn(f"调试快照: {html_path.name}")
            except Exception:
                pass
        sys.exit(1)
    finally:
        if page and not args.keep_open:
            try:
                page.quit()
            except Exception:
                pass


if __name__ == "__main__":
    main()
