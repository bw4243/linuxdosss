#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Linux.do 论坛刷帖助手 - 无头版（v9.0 恢复执行版）

本版本重点：
1. 保留 SeleniumBase UC + Challenge 门控
2. 恢复主循环：板块遍历 -> 获取帖子 -> 随机抽样 -> 浏览帖子
3. 恢复自动登录：账号密码表单登录
4. 恢复 CLI / 环境变量入口：-u/-p/--topics/--like-rate
5. 增强帖子策略：优先按回复排序、过滤最近活跃帖子、去重访问
"""

import argparse
import os
import random
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List
from urllib.parse import urljoin, urlparse

import yaml

from browser_factory import create_browser_page
from seleniumbase_uc import profile_has_browser_state


def load_dotenv(env_path: str = ".env") -> None:
    """从本地 .env 加载环境变量，不覆盖已存在的系统环境变量。"""
    env_file = Path(env_path)
    if not env_file.exists():
        return

    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def parse_args():
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(
        description="Linux.do 无头刷帖助手 (强化挑战门控版)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python linux_do_headless.py -u 用户名 -p 密码
  python linux_do_headless.py -u 用户名 -p 密码 --topics 20 --like-rate 15
  python linux_do_headless.py --no-headless --manual-login
  python linux_do_headless.py --auto-login --proxy 127.0.0.1:7897

环境变量:
  LINUXDO_USERNAME
  LINUXDO_PASSWORD
  LINUXDO_PROXY
        """,
    )
    parser.add_argument("-u", "--username", help="Linux.do 用户名")
    parser.add_argument("-p", "--password", help="Linux.do 密码")
    parser.add_argument("--topics", type=int, default=None, help="目标浏览帖子数，默认读取 config.yaml 或使用 30")
    parser.add_argument("--like-rate", type=float, default=None, help="点赞概率，支持 0-100 或 0-1，默认读取 config.yaml 或使用 30%%")
    parser.add_argument("--recent-days", type=int, default=None, help="仅浏览最近活跃 N 天的帖子，默认读取 config.yaml 或使用 30")
    parser.add_argument("--no-headless", action="store_true", help="使用可见浏览器模式 (推荐先用此模式养号/过验证)")
    parser.add_argument("--headless", action="store_true", help="强制使用无头模式 (与 --no-headless 互斥)")
    parser.add_argument("--debug", action="store_true", default=False, help="启用详细调试模式")
    parser.add_argument("--proxy", help="代理地址，例如 127.0.0.1:7897")
    parser.add_argument("--manual-login", action="store_true", help="强制手动登录模式")
    parser.add_argument("--auto-login", action="store_true", help="强制自动登录模式（覆盖 config.yaml 的 manual_login）")
    return parser.parse_args()


class LinuxDoHeadless:
    def __init__(self, args=None):
        if args is None:
            args = parse_args()

        load_dotenv()

        self.log = self._setup_logger()
        self.config = self._load_config()
        self.stats = self._init_stats()
        self.page = None
        self.args = args

        self.debug_dir = Path("downloaded_files")
        self.cookies_path = Path("browser_data") / "cookies.json"
        self.start_time = None
        self.visited_topic_urls = set()

        config_headless = bool(self.config.get("headless", True))
        self.headless = config_headless
        if getattr(args, "no_headless", False):
            self.headless = False
        if getattr(args, "headless", False):
            self.headless = True

        self.username = self._sanitize_credential(
            getattr(args, "username", None)
            or os.environ.get("LINUXDO_USERNAME")
            or self.config.get("username")
        )
        self.password = self._sanitize_credential(
            getattr(args, "password", None)
            or os.environ.get("LINUXDO_PASSWORD")
            or self.config.get("password")
        )

        explicit_credential_input = bool(
            getattr(args, "username", None)
            or getattr(args, "password", None)
            or os.environ.get("LINUXDO_USERNAME")
            or os.environ.get("LINUXDO_PASSWORD")
        )
        config_manual = bool(self.config.get("manual_login", False))
        if getattr(args, "auto_login", False):
            self.manual_login = False
        elif getattr(args, "manual_login", False):
            self.manual_login = True
        elif explicit_credential_input:
            self.manual_login = False
        else:
            self.manual_login = config_manual

        self.proxy = getattr(args, "proxy", None) or os.environ.get("LINUXDO_PROXY") or self.config.get("proxy")
        self.debug = getattr(args, "debug", False)
        self.target_topics = self._resolve_int_setting(getattr(args, "topics", None), self.config.get("target_topics", 30), minimum=1)
        self.recent_days = self._resolve_int_setting(getattr(args, "recent_days", None), self.config.get("recent_days", 30), minimum=1)
        self.max_topics_per_category = self._resolve_int_setting(None, self.config.get("max_topics_per_category", 5), minimum=1)
        self.precheck_limit = self._resolve_int_setting(None, self.config.get("precheck_limit", 8), minimum=1)
        self.like_rate = self._resolve_like_rate(getattr(args, "like_rate", None), self.config.get("like_rate", 30))

        if self.debug:
            self.log.debug("调试模式已启用")
        self.log.info(f"启动模式: {'可见' if not self.headless else '无头'}")
        self.log.info(
            f"运行参数: target_topics={self.target_topics}, like_rate={self.like_rate:.0%}, "
            f"recent_days={self.recent_days}, max_topics_per_category={self.max_topics_per_category}"
        )

    @staticmethod
    def _sanitize_credential(value):
        if not value:
            return None
        if str(value).strip() in {"your_username", "your_password", "null", "None"}:
            return None
        return str(value).strip()

    @staticmethod
    def _resolve_int_setting(cli_value, config_value, minimum=0):
        value = cli_value if cli_value is not None else config_value
        try:
            value = int(value)
        except (TypeError, ValueError):
            value = minimum
        return max(value, minimum)

    @staticmethod
    def _resolve_like_rate(cli_value, config_value) -> float:
        value = cli_value if cli_value is not None else config_value
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = 30.0
        if value > 1:
            value = value / 100.0
        return max(0.0, min(1.0, value))

    def _load_config(self) -> Dict:
        config_path = Path("config.yaml")
        if not config_path.exists():
            return {}
        try:
            return yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        except Exception as e:
            self.log.warning(f"读取 config.yaml 失败，已使用默认配置: {e}")
            return {}

    def _setup_logger(self):
        class Logger:
            def __init__(self):
                self.levels = {"info": "INFO", "warning": "WARN", "error": "ERROR", "debug": "DEBUG", "success": "SUCCESS"}

            def _log(self, level: str, message: str):
                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                print(f"[{ts}] [{self.levels.get(level, 'INFO')}] {message}")

            def info(self, msg):
                self._log("info", msg)

            def warning(self, msg):
                self._log("warning", msg)

            def error(self, msg):
                self._log("error", msg)

            def debug(self, msg):
                self._log("debug", msg)

            def success(self, msg):
                self._log("success", msg)

        return Logger()

    def _init_stats(self) -> Dict:
        return {
            "browsed": 0,
            "likes_attempted": 0,
            "likes_success": 0,
            "likes_failed": 0,
            "challenge_blocked": 0,
            "scrolls": 0,
            "topics_prechecked": 0,
        }

    def _random_delay(self, min_sec: float = 1.5, max_sec: float = 3.0, reason: str = ""):
        delay = random.uniform(min_sec, max_sec)
        if reason:
            self.log.debug(f"等待 {delay:.1f}s ({reason})")
        time.sleep(delay)

    def _dump_debug_artifacts(self, tag: str):
        if not self.page:
            return
        try:
            self.debug_dir.mkdir(parents=True, exist_ok=True)
            safe_tag = "".join(ch if ch.isalnum() or ch in "-_ ." else "_" for ch in tag).replace(" ", "_")
            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            html_path = self.debug_dir / f"{timestamp}-{safe_tag}.html"
            png_path = self.debug_dir / f"{timestamp}-{safe_tag}.png"
            html_path.write_text(self.page.page_source or "", encoding="utf-8")
            self.page.save_screenshot(png_path)
            self.log.debug(f"已保存调试快照: {html_path.name}, {png_path.name}")
        except Exception as e:
            self.log.debug(f"保存调试快照失败: {e}")

    def _safe_get(self, url: str, reason: str = "", retries: int = 2, wait_range: tuple = (1.5, 3.0), strict_challenge_check: bool = True) -> bool:
        """增强版安全导航：加载后必须确保不在挑战页。"""
        last_error = None
        for attempt in range(1, retries + 1):
            try:
                self.page.get(url, auto_handle_challenge=True)
                if wait_range:
                    self._random_delay(wait_range[0], wait_range[1], reason or "页面加载")

                if strict_challenge_check and self._page_has_human_verification(strict=True):
                    self.log.warning(f"{reason or url} 加载后仍处于 Turnstile 挑战页，视为失败")
                    self._dump_debug_artifacts(f"challenge-after-{reason.replace(' ', '-')}")
                    self.stats["challenge_blocked"] += 1
                    if attempt < retries:
                        self._random_delay(3.0, 6.0, "挑战页重试等待")
                        continue
                    return False
                return True
            except Exception as e:
                last_error = e
                text = str(e)
                timeout_like = "Timed out receiving message from renderer" in text or "timeout" in text.lower()
                if timeout_like:
                    self.log.warning(f"{reason or url} 加载超时（第 {attempt}/{retries} 次），尝试停止页面继续")
                    self.page.stop_loading()
                    if wait_range:
                        self._random_delay(0.8, 1.5, "超时后恢复")
                    if self.page.url and self.page.url.startswith(("http://", "https://")):
                        if strict_challenge_check and self._page_has_human_verification(strict=True):
                            self.log.warning("超时恢复后仍处于挑战页")
                            self.stats["challenge_blocked"] += 1
                            return False
                        return True
                else:
                    self.log.warning(f"{reason or url} 加载失败（第 {attempt}/{retries} 次）: {text}")
                if attempt < retries:
                    self._random_delay(1.0, 2.0, "重试加载")
        self.log.error(f"{reason or url} 加载失败: {last_error}")
        return False

    def _page_has_human_verification(self, strict: bool = True) -> bool:
        """使用改进后的检测器，兼容旧版接口。"""
        if not self.page or not hasattr(self.page, "has_human_verification"):
            try:
                text = self.page.run_js("return document.body.innerText || ''") if self.page else ""
                return any(k in text for k in ("人机验证", "验证", "请稍候"))
            except Exception:
                return False
        return self.page.has_human_verification(strict=strict)

    def _ensure_clean_page(self, reason: str = "操作") -> bool:
        if self._page_has_human_verification(strict=True):
            self.log.warning(f"{reason} 前检测到挑战页，跳过本次操作")
            self.stats["challenge_blocked"] += 1
            self._dump_debug_artifacts(f"blocked-before-{reason}")
            return False
        return True

    def _handle_verification_gate(self, stage: str) -> bool:
        if not self._page_has_human_verification(strict=True):
            return True

        if self.headless:
            self.log.error(f"{stage} 遇到人机验证，无头模式无法继续")
            self.log.error("请改用 --no-headless 先人工过一次验证并沉淀登录态")
            self._dump_debug_artifacts(f"{stage}-verification")
            return False

        self.log.warning(f"{stage} 检测到人机验证，先尝试由 SeleniumBase UC 自动处理...")
        self.page.try_handle_bot_challenge(wait_time=5.0, strict=True)
        self._random_delay(3, 5, "等待自动处理验证")

        if not self._page_has_human_verification(strict=True):
            self.log.success("UC 模式已自动通过当前验证页")
            return True

        self.log.warning("自动处理未完全通过，请在浏览器中手动完成后按回车继续...")
        self._dump_debug_artifacts(f"{stage}-verification")
        if not self._wait_for_manual_confirmation(""):
            return False
        if self._page_has_human_verification(strict=True):
            self.log.error("人机验证仍未完成，流程已取消")
            return False
        return True

    def _wait_for_manual_confirmation(self, prompt: str = "") -> bool:
        self.log.info("请在浏览器中手动完成验证后，按回车继续...")
        if not sys.stdin or not sys.stdin.isatty():
            self.log.error("当前终端不是交互式环境，无法等待手动输入")
            return False
        try:
            input(prompt)
            return True
        except Exception:
            self.log.error("无法接收手动输入")
            return False

    def _wait_for_login_form(self, timeout: int = 20) -> bool:
        end_time = time.time() + timeout
        while time.time() < end_time:
            username_input = self.page.ele("#login-account-name", timeout=1)
            password_input = self.page.ele("#login-account-password", timeout=1)
            login_btn = self.page.ele("#login-button", timeout=1)
            if username_input and password_input and login_btn:
                return True

            if self._page_has_human_verification(strict=True):
                self.log.debug("登录页检测到验证组件，继续等待页面稳定")

            time.sleep(1)

        self.log.error("登录页未能加载出完整表单")
        return False

    def _normalize_topic_url(self, url: str) -> str:
        base_url = self.config.get("base_url", "https://linux.do")
        if not url:
            return ""
        return urljoin(base_url + "/", url)

    def _profile_has_browser_state(self) -> bool:
        return profile_has_browser_state()

    def _get_cookie_domain(self) -> str:
        base_url = self.config.get("base_url", "https://linux.do")
        parsed = urlparse(base_url)
        return parsed.netloc or "linux.do"

    def _reuse_cookie_session(self) -> bool:
        """优先复用 cookies.json 中的登录态。"""
        if not self.cookies_path.exists():
            self.log.info("未发现 cookies.json")
            return False

        self.log.info(f"检测到 Cookie 文件，尝试优先复用: {self.cookies_path}")
        try:
            import json as _json
            _cp = self.cookies_path if isinstance(self.cookies_path, Path) else Path(self.cookies_path)
            if _cp.exists():
                _raw = _json.loads(_cp.read_text(encoding="utf-8"))
                _domain = self._get_cookie_domain()
                if isinstance(_raw, dict):
                    _cookies = [
                        {"name": n, "value": v, "domain": _domain, "path": "/"}
                        for n, v in _raw.items()
                        if v is not None and v != ""
                    ]
                elif isinstance(_raw, list):
                    _cookies = _raw
                else:
                    _cookies = []
                _blocked = {"email", "destination_url", "sso_destination_url"}
                _cookies = [c for c in _cookies if c.get("name") not in _blocked]
                if _cookies:
                    self.page.get(f"https://{_domain}")
                    time.sleep(2)
                    self.page.add_cookies(_cookies)
                    self.page.get(f"https://{_domain}")
                    time.sleep(3)
                    loaded = True
                else:
                    loaded = False
            else:
                loaded = False
            if not loaded:
                self.log.warning("Cookie 注入失败")
                return False

            if self._check_login(navigate=False):
                self.log.success("已通过 cookies.json 复用登录态")
                return True

            if self._page_has_human_verification(strict=True):
                self.log.warning("Cookie 复用后仍遇到验证页")
            else:
                self.log.warning("Cookie 已注入，但未检测到登录态")
            return False
        except Exception as e:
            self.log.warning(f"Cookie 复用失败: {e}")
            return False

    def _reuse_existing_session(self) -> bool:
        """复用浏览器 profile 登录态。"""
        if not self._profile_has_browser_state():
            self.log.info("未发现已有浏览器状态")
            return False

        self.log.info("检测到已有浏览器状态，尝试复用...")
        candidates = [
            (self.config.get("base_url", "https://linux.do"), "首页登录态检查"),
            (f"{self.config.get('base_url', 'https://linux.do')}/latest", "最新页登录态检查"),
        ]

        for url, reason in candidates:
            if not self._safe_get(url, reason=reason, retries=2, strict_challenge_check=True):
                continue
            if self._check_login(navigate=False):
                self.log.success(f"已复用现有登录态（来源: {reason}）")
                return True
            if self._page_has_human_verification(strict=True):
                self.log.warning(f"{reason} 遇到验证页，尝试下一个探测点")

        self.log.warning("复用登录态失败")
        return False

    def _auto_login_with_credentials(self) -> bool:
        if not self.username or not self.password:
            self.log.error("未提供有效用户名/密码，无法自动登录")
            return False

        login_url = f"{self.config.get('base_url', 'https://linux.do')}/login"
        if not self._safe_get(login_url, reason="登录页加载", retries=2, strict_challenge_check=False):
            self._dump_debug_artifacts("login-page-load-failed")
            return False

        if not self._handle_verification_gate("登录页预检查"):
            return False

        if not self._wait_for_login_form():
            self._dump_debug_artifacts("login-form-not-ready")
            return False

        try:
            self.log.debug("输入用户名...")
            username_input = self.page.ele("#login-account-name", timeout=5)
            password_input = self.page.ele("#login-account-password", timeout=5)
            login_btn = self.page.ele("#login-button", timeout=5)
            if not username_input or not password_input or not login_btn:
                self.log.error("未找到登录表单关键元素")
                return False

            username_input.clear()
            username_input.input(self.username)
            self._random_delay(0.4, 0.8, "输入用户名后")

            password_input.clear()
            password_input.input(self.password)
            self._random_delay(0.4, 0.8, "输入密码后")

            login_btn.click()
            self._random_delay(3, 5, "等待登录")

            if not self._handle_verification_gate("提交登录后"):
                return False

            if self._check_login(navigate=True):
                self.log.success("自动登录成功")
                return True

            self.log.error("自动登录失败，请检查账号密码或人机验证状态")
            self._dump_debug_artifacts("auto-login-failed")
            return False
        except Exception as e:
            self.log.error(f"自动登录过程出错: {e}")
            self._dump_debug_artifacts("auto-login-exception")
            return False

    def _check_login(self, navigate: bool = False) -> bool:
        """检查当前是否已登录。"""
        try:
            user_ele = self.page.ele("#current-user", timeout=3)
            if user_ele:
                return True

            if not navigate or self._page_has_human_verification(strict=True):
                return False

            if not self._safe_get(self.config.get("base_url", "https://linux.do"), reason="首页二次确认", retries=1, strict_challenge_check=True):
                return False

            user_ele = self.page.ele("#current-user", timeout=5)
            return bool(user_ele)
        except Exception:
            return False

    def _try_sort_topics_by_replies(self) -> bool:
        try:
            clicked = bool(
                self.page.run_js(
                    """
                    const replyButton = document.querySelector('th[data-sort-order="posts"] button');
                    if (replyButton) {
                        replyButton.click();
                        return true;
                    }
                    return false;
                    """
                )
            )
            if clicked:
                self.log.debug("已点击“回复”排序按钮")
                self._random_delay(1.0, 1.8, "等待回复排序完成")
            return clicked
        except Exception as e:
            self.log.debug(f"点击回复排序按钮失败: {e}")
            return False

    def get_topics(self, category: Dict) -> List[Dict]:
        """获取板块帖子列表（强化挑战门控 + 最近活跃过滤 + 回复排序）。"""
        url = self.config.get("base_url", "https://linux.do") + category.get("url", "")
        self.log.info(f"进入板块: {category.get('name', '未知')}")

        try:
            if not self._safe_get(url, reason="板块加载", retries=2, strict_challenge_check=True):
                self.stats["challenge_blocked"] += 1
                return []

            self._random_delay(1.5, 3.0, "板块稳定")
            self._try_sort_topics_by_replies()

            topics = self.page.run_js(
                f"""
                function getTopics(maxRecentDays) {{
                    const now = Date.now();
                    const maxAgeMs = maxRecentDays > 0 ? maxRecentDays * 24 * 60 * 60 * 1000 : 0;
                    const rows = document.querySelectorAll('tr.topic-list-item');
                    const result = [];

                    for (const row of rows) {{
                        if (row.classList.contains('pinned')) continue;

                        const link = row.querySelector('a.title.raw-link.raw-topic-link, a.title');
                        if (!link) continue;

                        const href = link.getAttribute('href') || link.href || '';
                        const title = (link.textContent || '').trim();
                        if (!href || !title) continue;

                        const topicId = row.getAttribute('data-topic-id') || '';
                        const postsCell = row.querySelector('td.posts-map, td.num.posts-map, td.posts');
                        const postsText = postsCell ? (postsCell.textContent || '') : '';
                        const postMatches = postsText.replace(/,/g, '').match(/\\d+/g);
                        const replies = postMatches && postMatches.length ? parseInt(postMatches[postMatches.length - 1], 10) || 0 : 0;

                        const timeEl = row.querySelector('td.activity time[datetime], a.last-posted-at time[datetime], time[datetime], .relative-date[data-time]');
                        let ts = 0;
                        if (timeEl) {{
                            const raw = timeEl.getAttribute('datetime') || timeEl.getAttribute('data-time');
                            if (raw) {{
                                const parsed = Date.parse(raw);
                                if (!Number.isNaN(parsed)) {{
                                    ts = parsed;
                                }}
                            }}
                        }}

                        if (maxAgeMs && ts && (now - ts > maxAgeMs)) {{
                            continue;
                        }}

                        result.push({{
                            id: topicId || href.split('/').pop(),
                            title: title.substring(0, 80),
                            url: href,
                            replies: replies,
                            last_activity_ts: ts,
                        }});
                    }}

                    result.sort((a, b) => {{
                        if (b.replies !== a.replies) return b.replies - a.replies;
                        return (b.last_activity_ts || 0) - (a.last_activity_ts || 0);
                    }});
                    return result;
                }}
                return getTopics({self.recent_days});
                """
            )

            self.stats["topics_prechecked"] += len(topics or [])
            self.log.debug(f"获取到 {len(topics or [])} 个帖子")
            return topics or []
        except Exception as e:
            self.log.error(f"获取板块失败: {e}")
            self._dump_debug_artifacts("get-topics-error")
            return []

    def _select_topics_for_category(self, topics: List[Dict], remaining: int) -> List[Dict]:
        if not topics or remaining <= 0:
            return []

        fresh_topics = []
        for topic in topics:
            normalized_url = self._normalize_topic_url(topic.get("url", ""))
            if normalized_url and normalized_url not in self.visited_topic_urls:
                fresh_topics.append(topic)

        if not fresh_topics:
            return []

        limit = min(self.max_topics_per_category, remaining, len(fresh_topics))
        candidate_pool = fresh_topics[: min(len(fresh_topics), max(limit, self.precheck_limit))]
        if len(candidate_pool) <= limit:
            return candidate_pool
        return random.sample(candidate_pool, limit)

    def browse_topic(self, topic: Dict) -> bool:
        if not self._ensure_clean_page("浏览帖子"):
            return False

        url = self._normalize_topic_url(topic.get("url", ""))
        title = topic.get("title", "未知标题")
        if not url:
            self.log.warning(f"跳过无效帖子链接: {title}")
            return False

        if not self._safe_get(url, reason="帖子加载", retries=2, strict_challenge_check=True):
            self.stats["challenge_blocked"] += 1
            return False

        self.stats["browsed"] += 1
        self.log.info(f"浏览: {title}")

        scroll_count = random.randint(3, 6)
        for i in range(scroll_count):
            distance = random.randint(320, 860)
            self.page.run_js(f"window.scrollBy(0, {distance});")
            self.stats["scrolls"] += 1
            self._random_delay(1.0, 2.2, f"滚动 {i + 1}/{scroll_count}")

            try:
                at_bottom = bool(self.page.run_js("return (window.innerHeight + window.scrollY) >= document.body.offsetHeight - 120;"))
                if at_bottom:
                    self.log.debug("已到达页面底部")
                    break
            except Exception:
                pass

        self._random_delay(0.8, 1.6, "阅读停留")

        if random.random() < self.like_rate and self._ensure_clean_page("点赞"):
            self._try_like(topic)

        return True

    def _try_like(self, topic: Dict) -> bool:
        self.stats["likes_attempted"] += 1

        if not self._ensure_clean_page("点赞"):
            self.stats["likes_failed"] += 1
            return False

        try:
            state = self.page.run_js(
                """
                const btn = document.querySelector('button.btn-toggle-reaction-like, button[aria-label*="赞"], button[data-testid*="like"]');
                if (!btn) { return { status: 'missing' }; }

                const classes = btn.className || '';
                const pressed = btn.getAttribute('aria-pressed');
                if (pressed === 'true' || classes.includes('has-like') || classes.includes('my-likes')) {
                    return { status: 'already-liked' };
                }

                btn.click();
                return { status: 'clicked' };
                """
            ) or {}

            status = state.get("status", "unknown")
            if status == "missing":
                self.stats["likes_failed"] += 1
                self.log.debug(f"未找到点赞按钮: {topic.get('title', '未知标题')}")
                return False

            if status == "already-liked":
                self.log.debug(f"帖子已点赞，跳过: {topic.get('title', '未知标题')}")
                return False

            self._random_delay(1.0, 2.0, "点赞后")
            confirmed = bool(
                self.page.run_js(
                    """
                    const btn = document.querySelector('button.btn-toggle-reaction-like, button[aria-label*="赞"], button[data-testid*="like"]');
                    if (!btn) return false;
                    const classes = btn.className || '';
                    const pressed = btn.getAttribute('aria-pressed');
                    return pressed === 'true' || classes.includes('has-like') || classes.includes('my-likes');
                    """
                )
            )

            if confirmed:
                self.stats["likes_success"] += 1
                self.log.debug(f"点赞成功: {topic.get('title', '未知标题')}")
                return True

            self.stats["likes_failed"] += 1
            self.log.debug(f"点赞后未确认成功: {topic.get('title', '未知标题')}")
            return False
        except Exception as e:
            self.stats["likes_failed"] += 1
            self.log.debug(f"点赞异常: {e}")
            return False

    def start_browser(self, headless: bool = None, proxy: str = None) -> bool:
        self.log.info("启动浏览器...")
        try:
            self.headless = bool(headless)
            self.page = create_browser_page(
                headless=headless,
                proxy=proxy or self.proxy,
                challenge_config={
                    "challenge_wait_time": self.config.get("challenge_wait_time", 4.0),
                    "challenge_max_retries": self.config.get("challenge_max_retries", 3),
                },
            )
            if headless:
                self.log.warning("当前使用无头模式，稳定性较低，建议先用可见模式养号")
            self.log.success("浏览器启动成功")
            return True
        except Exception as e:
            self.log.error(f"浏览器启动失败: {e}")
            return False

    def login(self) -> bool:
        self.log.info("开始登录...")
        try:
            if self._reuse_cookie_session():
                return True

            if self._reuse_existing_session():
                return True

            if self.manual_login:
                self.log.warning("当前为手动登录模式，请在浏览器中完成登录和验证")
                if not self._wait_for_manual_confirmation("登录完成后按回车继续"):
                    return False
                return self._check_login(navigate=True)

            return self._auto_login_with_credentials()
        except Exception as e:
            self.log.error(f"登录失败: {e}")
            self._dump_debug_artifacts("login-exception")
            return False

    def start(self) -> bool:
        self.log.info("=== Linux.do 无头刷帖助手 (强化挑战门控版) 启动 ===")
        self.start_time = time.time()

        try:
            if not self.start_browser(headless=self.headless, proxy=self.proxy):
                return False

            if not self.login():
                self.log.error("登录失败，退出")
                return False

            categories = self.config.get("categories") or [{"name": "最新", "url": "/latest"}]
            self.log.info(f"开始主循环，共 {len(categories)} 个板块候选")

            round_index = 0
            while self.stats["browsed"] < self.target_topics:
                round_index += 1
                round_progress = False
                category_order = categories[:]
                random.shuffle(category_order)
                self.log.info(f"开始第 {round_index} 轮浏览，剩余目标: {self.target_topics - self.stats['browsed']}")

                for category in category_order:
                    if self.stats["browsed"] >= self.target_topics:
                        break

                    remaining = self.target_topics - self.stats["browsed"]
                    topics = self.get_topics(category)
                    selected_topics = self._select_topics_for_category(topics, remaining)
                    if not selected_topics:
                        self.log.debug(f"板块 {category.get('name', '未知')} 没有可用新帖子")
                        continue

                    self.log.info(f"板块 {category.get('name', '未知')} 选中 {len(selected_topics)} 个帖子准备浏览")
                    for topic in selected_topics:
                        normalized_url = self._normalize_topic_url(topic.get("url", ""))
                        if normalized_url:
                            self.visited_topic_urls.add(normalized_url)

                        success = self.browse_topic(topic)
                        round_progress = round_progress or success

                        if self.stats["browsed"] >= self.target_topics:
                            break

                        self._random_delay(1.2, 2.5, "切换帖子")

                if not round_progress:
                    self.log.warning("本轮没有成功浏览任何新帖子，为避免空转提前结束")
                    break

            self._print_final_stats()
            return self.stats["browsed"] > 0 or self.target_topics == 0
        finally:
            if self.page:
                try:
                    self.page.quit()
                except Exception:
                    pass

    def _print_final_stats(self):
        elapsed_seconds = 0
        if self.start_time is not None:
            elapsed_seconds = max(0, int(time.time() - self.start_time))
        minutes, seconds = divmod(elapsed_seconds, 60)
        hours, minutes = divmod(minutes, 60)

        if hours:
            elapsed_text = f"{hours}小时{minutes}分{seconds}秒"
        else:
            elapsed_text = f"{minutes}分{seconds}秒"

        self.log.info("=" * 70)
        self.log.info("任务完成统计")
        self.log.info(f"用时: {elapsed_text}")
        self.log.info(f"目标浏览: {self.target_topics}")
        self.log.info(f"实际浏览: {self.stats['browsed']}")
        self.log.info(f"挑战阻断: {self.stats['challenge_blocked']} 次")
        self.log.info(f"点赞: 尝试={self.stats['likes_attempted']}, 成功={self.stats['likes_success']}, 失败={self.stats['likes_failed']}")
        self.log.info(f"滚动次数: {self.stats['scrolls']}")
        self.log.info(f"预检查主题: {self.stats['topics_prechecked']}")
        self.log.info("=" * 70)
        self.log.info("建议：如果 challenge_blocked 占比过高，建议重新 bootstrap profile 或更换代理")


def main():
    args = parse_args()
    bot = LinuxDoHeadless(args)
    success = bot.start()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
