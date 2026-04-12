# -*- coding: utf-8 -*-
"""
================================================================================
Linux.do 论坛自动浏览脚本 (无头版 / Headless)
================================================================================

适用场景：
    - GitHub Actions 定时任务
    - 服务器后台运行
    - 无 GUI 环境

功能：
    - 自动登录（用户名 + 密码）
    - 自动浏览多个板块
    - 随机点赞帖子
    - 防风控机制（随机间隔）
    - 支持代理

================================================================================
使用方法
================================================================================

方式一：命令行参数
    python linux_do_headless.py --username 你的用户名 --password 你的密码

方式二：环境变量（推荐用于 GitHub Actions）
    export LINUXDO_USERNAME="你的用户名"
    export LINUXDO_PASSWORD="你的密码"
    python linux_do_headless.py

可选参数：
    --proxy         代理地址，如 127.0.0.1:7897
    --topics        浏览帖子数量，默认 30
    --like-rate     点赞概率，0-100，默认 30
    --headless      是否无头模式，默认 true
    --debug         调试模式，显示更多日志

示例：
    # 基本使用
    python linux_do_headless.py -u myuser -p mypass

    # 指定浏览数量和点赞率
    python linux_do_headless.py -u myuser -p mypass --topics 50 --like-rate 20

    # 使用代理
    python linux_do_headless.py -u myuser -p mypass --proxy 127.0.0.1:7897

================================================================================
GitHub Actions 配置
================================================================================

1. Fork 本仓库到你的账号，并设为私有

2. 添加 Secrets（Settings -> Secrets and variables -> Actions）：
   - LINUXDO_USERNAME: 你的 Linux.do 用户名
   - LINUXDO_PASSWORD: 你的 Linux.do 密码

3. 启用 Actions（Actions -> I understand my workflows, go ahead and enable them）

4. 定时任务会自动运行，也可以手动触发（Actions -> Run workflow）

================================================================================
注意事项
================================================================================

1. 请合理设置运行频率，避免对服务器造成压力
2. 建议每天运行 1-2 次，每次浏览 30-50 个帖子
3. GitHub Actions 私有仓库每月有 2000 分钟免费额度
4. 单次运行时间建议控制在 30 分钟以内

================================================================================
"""

import os
import sys
import random
import time
import argparse
from datetime import datetime
from pathlib import Path

# 检查依赖
try:
    from seleniumbase_uc import create_uc_page, profile_has_browser_state
except ImportError:
    print("错误: 请先安装 seleniumbase")
    print("运行: pip install seleniumbase")
    sys.exit(1)


# ============================================================================
# 配置
# ============================================================================

# 板块配置（可根据需要调整 enabled 字段）
CATEGORIES = [
    {"name": "开发调优", "url": "/c/develop/4", "enabled": True},
    {"name": "国产替代", "url": "/c/domestic/98", "enabled": True},
    {"name": "资源荟萃", "url": "/c/resource/14", "enabled": True},
    {"name": "网盘资源", "url": "/c/resource/cloud-asset/94", "enabled": True},
    {"name": "文档共建", "url": "/c/wiki/42", "enabled": True},
    {"name": "积分乐园", "url": "/c/credit/106", "enabled": False},  # 默认禁用
    {"name": "非我莫属", "url": "/c/job/27", "enabled": True},
    {"name": "读书成诗", "url": "/c/reading/32", "enabled": True},
    {"name": "扬帆起航", "url": "/c/startup/46", "enabled": False},  # 默认禁用
    {"name": "前沿快讯", "url": "/c/news/34", "enabled": True},
    {"name": "网络记忆", "url": "/c/feeds/92", "enabled": True},
    {"name": "福利羊毛", "url": "/c/welfare/36", "enabled": True},
    {"name": "搞七捻三", "url": "/c/gossip/11", "enabled": True},
    {"name": "社区孵化", "url": "/c/incubator/102", "enabled": False},  # 默认禁用
    {"name": "虫洞广场", "url": "/c/square/110", "enabled": True},
    {"name": "运营反馈", "url": "/c/feedback/2", "enabled": False},  # 默认禁用
]

# 默认配置
DEFAULT_CONFIG = {
    "base_url": "https://linux.do",
    "connect_url": "https://connect.linux.do",
    "like_rate": 0.0,  # 默认关闭自动点赞
    "recent_days": 30,  # 仅选择最近活跃 N 天的帖子
    "precheck_limit": 8,  # 抽样前最多预检查的候选帖子数
    "scroll_min": 3,  # 最小滚动次数
    "scroll_max": 8,  # 最大滚动次数
    "wait_min": 1,  # 最小等待时间（秒）
    "wait_max": 3,  # 最大等待时间（秒）
}


# ============================================================================
# 日志工具
# ============================================================================


class Logger:
    """简单的日志工具"""

    def __init__(self, debug=False):
        self.debug_mode = debug

    def _timestamp(self):
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def info(self, msg):
        print(f"[{self._timestamp()}] [INFO] {msg}")

    def success(self, msg):
        print(f"[{self._timestamp()}] [OK] {msg}")

    def warning(self, msg):
        print(f"[{self._timestamp()}] [WARN] {msg}")

    def error(self, msg):
        print(f"[{self._timestamp()}] [ERROR] {msg}")

    def debug(self, msg):
        if self.debug_mode:
            print(f"[{self._timestamp()}] [DEBUG] {msg}")


def load_dotenv(env_path=".env"):
    """从本地 .env 加载环境变量，不覆盖已存在的系统环境变量"""
    if not os.path.exists(env_path):
        return

    env_vars = {}
    with open(env_path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue

            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key:
                env_vars[key] = value

    for key, value in env_vars.items():
        os.environ.setdefault(key, value)


def parse_bool_env(value):
    """解析布尔环境变量"""
    if value is None or value == "":
        return None

    value = value.strip().lower()
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off"):
        return False
    raise ValueError(f"无效的布尔值: {value}")


def parse_int_env(name, default):
    """解析整型环境变量"""
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError as e:
        raise ValueError(f"环境变量 {name} 必须是整数") from e


# ============================================================================
# 核心类
# ============================================================================


class LinuxDoBot:
    """Linux.do 自动浏览机器人（无头版）"""

    def __init__(self, username, password, config=None, logger=None):
        """
        初始化机器人

        Args:
            username: Linux.do 用户名
            password: Linux.do 密码
            config: 配置字典，可选
            logger: 日志工具，可选
        """
        self.username = username
        self.password = password
        self.config = {**DEFAULT_CONFIG, **(config or {})}
        self.log = logger or Logger()
        self.page = None
        self.headless = True
        self.manual_login = False
        self.like_disabled = False
        self.stats = {
            "topics": 0,  # 浏览帖子数
            "likes": 0,  # 点赞数
            "floors": 0,  # 爬楼数
            "like_attempts": 0,  # 尝试点赞次数
            "like_skipped_probability": 0,  # 随机未触发点赞
            "like_skipped_disabled": 0,  # 会话已禁用点赞
            "like_button_missing": 0,  # 未找到可用点赞按钮
            "like_already_liked": 0,  # 帖子已点赞
            "like_rejected": 0,  # 站点拒绝点赞
            "like_not_confirmed": 0,  # 点击后未确认成功
            "like_errors": 0,  # 点赞异常
        }
        self.debug_dir = Path(__file__).resolve().parent / "downloaded_files"

    def _random_delay(self, min_sec=None, max_sec=None, reason=""):
        """随机延迟（防风控）"""
        min_sec = min_sec or self.config["wait_min"]
        max_sec = max_sec or self.config["wait_max"]
        delay = random.uniform(min_sec, max_sec)
        if reason:
            self.log.debug(f"等待 {delay:.1f}s ({reason})")
        time.sleep(delay)

    def _wait_for_manual_confirmation(self, prompt):
        """仅在交互式终端中等待用户确认，避免 CI / 非交互环境直接报 EOF。"""
        if not sys.stdin or not sys.stdin.isatty():
            self.log.error("当前终端不是交互式环境，无法等待手动输入")
            self.log.error("如需人工过验证，请在本地终端直接运行脚本后完成验证并重试")
            return False
        try:
            input(prompt)
            return True
        except EOFError:
            self.log.error("当前终端无法接收手动输入（EOF）")
            self.log.error("如需人工过验证，请在本地终端直接运行脚本后完成验证并重试")
            return False

    def _profile_has_browser_state(self):
        return profile_has_browser_state()

    def _dump_debug_artifacts(self, tag):
        if not self.page:
            return
        try:
            self.debug_dir.mkdir(parents=True, exist_ok=True)
            safe_tag = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in tag)
            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            html_path = self.debug_dir / f"{timestamp}-{safe_tag}.html"
            png_path = self.debug_dir / f"{timestamp}-{safe_tag}.png"
            html_path.write_text(self.page.page_source or "", encoding="utf-8")
            self.page.save_screenshot(png_path)
            self.log.debug(f"已保存调试快照: {html_path.name}, {png_path.name}")
        except Exception as e:
            self.log.debug(f"保存调试快照失败: {e}")

    def _safe_get(self, url, reason="", retries=2, wait_range=(1.5, 3.0)):
        last_error = None
        for attempt in range(1, retries + 1):
            try:
                self.page.get(url)
                if wait_range:
                    self._random_delay(wait_range[0], wait_range[1], reason or "页面加载")
                return True
            except Exception as e:
                last_error = e
                text = str(e)
                timeout_like = (
                    "Timed out receiving message from renderer" in text
                    or "timeout" in text.lower()
                )
                if timeout_like:
                    self.log.warning(
                        f"{reason or url} 加载超时（第 {attempt}/{retries} 次），尝试停止页面继续"
                    )
                    self.page.stop_loading()
                    if wait_range:
                        self._random_delay(0.8, 1.5, "超时后恢复")
                    if self.page.url and self.page.url.startswith(("http://", "https://")):
                        return True
                else:
                    self.log.warning(
                        f"{reason or url} 加载失败（第 {attempt}/{retries} 次）: {text}"
                    )
                if attempt < retries:
                    self._random_delay(1.0, 2.0, "重试加载")
        self.log.error(f"{reason or url} 加载失败: {last_error}")
        return False

    def _reuse_existing_session(self):
        """优先复用已有浏览器登录态，避免一上来进入登录页。"""
        has_state = self._profile_has_browser_state()
        self.log.info(f"检测浏览器用户目录: {'发现已有状态' if has_state else '未发现明显状态'}")

        candidates = [
            (self.config["base_url"], "首页登录态检查"),
            (f"{self.config['base_url']}/latest", "最新页登录态检查"),
        ]
        for url, reason in candidates:
            if not self._safe_get(url, reason=reason, retries=2):
                continue
            if self._check_login(navigate=False):
                self.log.success(f"已复用现有登录态（来源: {reason}）")
                return True
            if self._page_has_human_verification():
                self.log.warning(f"{reason} 遇到验证页，暂不进入登录流程，等待下一个探测点")

        connect_url = self.config.get("connect_url")
        if connect_url and self._safe_get(connect_url, reason="connect 页面登录态检查", retries=1):
            if self._check_login(navigate=False):
                self.log.success("已通过 connect 页面复用现有登录态")
                return True

        return False

    def _handle_verification_gate(self, stage):
        if not self._page_has_human_verification():
            return True

        if self.headless:
            self.log.error(f"{stage} 遇到人机验证，无头模式无法继续")
            self.log.error("请改用 --no-headless 先人工过一次验证并沉淀登录态")
            self._dump_debug_artifacts(f"{stage}-verification")
            return False

        self.log.warning(f"{stage} 检测到人机验证，先尝试由 SeleniumBase UC 自动处理...")
        self.page.try_handle_bot_challenge(wait_time=5.0)
        self._random_delay(3, 5, "等待自动处理验证")
        if not self._page_has_human_verification():
            self.log.success("UC 模式已自动通过当前验证页")
            return True

        self.log.warning("自动处理未完全通过，请在浏览器中手动完成后按回车继续...")
        self._dump_debug_artifacts(f"{stage}-verification")
        if not self._wait_for_manual_confirmation(""):
            return False
        if self._page_has_human_verification():
            self.log.error("人机验证仍未完成，登录已取消")
            return False
        return True

    def start_browser(self, headless=True, proxy=None):
        """
        启动浏览器

        Args:
            headless: 是否无头模式
            proxy: 代理地址，如 "127.0.0.1:7897"

        Returns:
            bool: 是否成功
        """
        self.log.info("启动浏览器...")

        try:
            self.headless = headless
            self.page = create_uc_page(headless=headless, proxy=proxy)
            if headless:
                self.log.warning("当前使用 SeleniumBase UC + headless，稳定性会低于可见模式")
            else:
                self.log.info("当前使用 SeleniumBase UC 可见模式（推荐，更稳）")
            if proxy:
                self.log.info(f"代理已设置: {proxy}")
            self.log.success("浏览器启动成功")
            return True

        except Exception as e:
            self.log.error(f"浏览器启动失败: {e}")
            return False

    def login(self):
        """
        登录 Linux.do

        Returns:
            bool: 是否成功
        """
        self.log.info("开始登录...")

        try:
            if self._reuse_existing_session():
                return True

            if not self.username or not self.password:
                self.log.error("未复用到有效登录态，且缺少用户名/密码，无法继续自动登录")
                return False

            # 访问登录页面
            login_url = f"{self.config['base_url']}/login"
            if not self._safe_get(login_url, reason="登录页加载", retries=2):
                self._dump_debug_artifacts("login-page-load-failed")
                return False

            if self.manual_login:
                if self.headless:
                    self.log.error("手动登录模式不能在无头模式下使用")
                    return False
                self.log.warning("当前为手动登录模式，请在浏览器中自行输入账号、密码并完成人机验证")
                self.log.warning("登录完成后回到终端按回车继续...")
                if not self._wait_for_manual_confirmation(""):
                    return False
                if self._reuse_existing_session():
                    self.log.success("登录成功")
                    return True
                self.log.error("未检测到登录成功，请确认已在浏览器中完成登录")
                self._dump_debug_artifacts("manual-login-not-detected")
                return False

            if not self._wait_for_login_form():
                self._dump_debug_artifacts("login-form-not-ready")
                return False

            if not self._handle_verification_gate("登录页预检查"):
                return False

            # 输入用户名
            self.log.debug("输入用户名...")
            username_input = self.page.ele("#login-account-name", timeout=10)
            if not username_input:
                self.log.error("未找到用户名输入框")
                return False
            username_input.clear()
            username_input.input(self.username)
            self._random_delay(0.5, 1, "输入用户名后")

            # 输入密码
            self.log.debug("输入密码...")
            password_input = self.page.ele("#login-account-password", timeout=5)
            if not password_input:
                self.log.error("未找到密码输入框")
                return False
            password_input.clear()
            password_input.input(self.password)
            self._random_delay(0.5, 1, "输入密码后")

            # 点击登录按钮
            self.log.debug("点击登录按钮...")
            login_btn = self.page.ele("#login-button", timeout=5)
            if not login_btn:
                self.log.error("未找到登录按钮")
                return False
            login_btn.click()

            # 等待登录完成
            self._random_delay(3, 5, "等待登录")

            if not self._handle_verification_gate("提交登录后"):
                return False

            # 验证登录状态
            if self._reuse_existing_session():
                self.log.success("登录成功")
                return True
            else:
                if self._page_has_human_verification():
                    self.log.error("登录失败：人机验证未通过或未完成")
                elif "请稍候" in self._safe_page_title():
                    self.log.error("登录失败：页面停留在挑战页，当前会话可能被风控拦截")
                else:
                    self.log.error("登录失败，请检查用户名和密码")
                self._dump_debug_artifacts("login-failed")
                return False

        except Exception as e:
            self.log.error(f"登录过程出错: {e}")
            self._dump_debug_artifacts("login-exception")
            return False

    def _wait_for_login_form(self, timeout=20):
        """等待登录表单加载完成，并识别常见的挑战页/拦截页"""
        end_time = time.time() + timeout
        last_title = ""
        last_url = ""

        while time.time() < end_time:
            try:
                last_title = self.page.title
                last_url = self.page.url
            except Exception:
                last_title = ""
                last_url = ""

            username_input = self.page.ele("#login-account-name", timeout=1)
            password_input = self.page.ele("#login-account-password", timeout=1)
            login_btn = self.page.ele("#login-button", timeout=1)

            if username_input and password_input and login_btn:
                return True

            if "请稍候" in last_title:
                self.log.warning("登录页停留在“请稍候...”挑战页，无头模式可能被站点拦截")
            elif self._page_has_human_verification():
                self.log.debug("登录页已出现验证组件，继续等待表单/验证状态稳定")

            time.sleep(1)

        if "请稍候" in last_title:
            self.log.error("登录页未出现表单，当前无头模式可能被站点风控拦截")
            self.log.error("建议改用 --no-headless，先在可见浏览器中完成登录测试")
        else:
            self.log.error(f"登录页未加载完成，当前页面: {last_url or '未知'}")
        return False

    def _safe_page_title(self):
        try:
            return self.page.title or ""
        except Exception:
            return ""

    def _page_has_human_verification(self):
        """检测登录页上的人机验证提示"""
        try:
            text = self.page.run_js("return document.body.innerText || ''")
        except Exception:
            return False
        return "人机验证" in text or "验证" in text

    def _check_login(self, navigate=False):
        """检查是否已登录"""
        try:
            # 先检查当前页，避免把验证码页或错误提示页直接刷新掉
            user_ele = self.page.ele("#current-user", timeout=3)
            if user_ele:
                return True

            if not navigate or self._page_has_human_verification():
                return False

            # 必要时再跳转首页确认
            if not self._safe_get(self.config["base_url"], reason="首页二次确认", retries=1):
                return False
            user_ele = self.page.ele("#current-user", timeout=5)
            return bool(user_ele)
        except:
            return False

    def get_topics(self, category):
        """
        获取板块帖子列表

        Args:
            category: 板块配置字典

        Returns:
            list: 帖子列表
        """
        url = self.config["base_url"] + category["url"]
        self.log.info(f"进入板块: {category['name']}")

        try:
            self.page.get(url)
            self._random_delay(2, 4, "板块加载")

            # 使用 JS 获取帖子列表
            topics = self.page.run_js("""
            function getTopics(maxRecentDays) {
                const now = Date.now();
                const maxAgeMs = maxRecentDays * 24 * 60 * 60 * 1000;

                function parseTimestamp(row) {
                    const selectors = [
                        'td.activity time[datetime]',
                        'td.activity .relative-date[data-time]',
                        'a.last-posted-at time[datetime]',
                        'time[datetime]',
                        '.relative-date[data-time]'
                    ];

                    for (const sel of selectors) {
                        const ele = row.querySelector(sel);
                        if (!ele) continue;

                        const datetime = ele.getAttribute('datetime');
                        if (datetime) {
                            const ts = Date.parse(datetime);
                            if (!Number.isNaN(ts)) return ts;
                        }

                        const dataTime = ele.getAttribute('data-time');
                        if (dataTime) {
                            let ts = parseInt(dataTime, 10);
                            if (!Number.isNaN(ts)) {
                                if (ts < 1000000000000) ts *= 1000;
                                return ts;
                            }
                        }

                        const title = ele.getAttribute('title');
                        if (title) {
                            const ts = Date.parse(title);
                            if (!Number.isNaN(ts)) return ts;
                        }
                    }
                    return null;
                }

                function hasStatus(row, keywords, iconSelectors) {
                    const text = (row.innerText || '').toLowerCase();
                    if (keywords.some(k => text.includes(k))) return true;
                    return iconSelectors.some(sel => row.querySelector(sel));
                }

                const rows = document.querySelectorAll('tr.topic-list-item');
                const topics = [];
                rows.forEach(row => {
                    const link = row.querySelector('a.title.raw-link.raw-topic-link');
                    if (link) {
                        const href = link.getAttribute('href');
                        const title = link.textContent.trim();
                        const lastActivityTs = parseTimestamp(row);
                        const isPinned = row.classList.contains('pinned');
                        const isClosed = row.classList.contains('closed') || hasStatus(
                            row,
                            ['closed', '已关闭'],
                            ['.topic-statuses .d-icon-lock', '.topic-statuses .fa-lock', '.topic-statuses .emoji-lock']
                        );
                        const isArchived = row.classList.contains('archived') || hasStatus(
                            row,
                            ['archived', '已归档'],
                            ['.topic-statuses .d-icon-archive', '.topic-statuses .fa-archive', '.topic-statuses .emoji-archive']
                        );
                        const isRecent = !!lastActivityTs && (now - lastActivityTs <= maxAgeMs);

                        if (href && title && !isPinned && !isClosed && !isArchived && isRecent) {
                            topics.push({
                                url: href,
                                title: title.substring(0, 50),
                                last_activity_ts: lastActivityTs,
                                last_activity_days: Math.max(0, Math.floor((now - lastActivityTs) / (24 * 60 * 60 * 1000)))
                            });
                        }
                    }
                });
                topics.sort((a, b) => b.last_activity_ts - a.last_activity_ts);
                return topics;
            }
            return getTopics(%d);
            """ % int(self.config["recent_days"]))

            self.log.debug(
                f"筛出 {len(topics or [])} 个最近 {self.config['recent_days']} 天活跃的帖子"
            )
            return topics or []

        except Exception as e:
            self.log.error(f"获取帖子列表失败: {e}")
            return []

    def _normalize_topic_url(self, url):
        if url.startswith("/"):
            return self.config["base_url"] + url
        return url

    def _precheck_topic(self, topic):
        """抽样前预检查帖子是否疑似可互动"""
        url = self._normalize_topic_url(topic["url"])
        try:
            self.page.get(url)
            self._random_delay(1.5, 2.5, "预检查帖子")
            status = self.page.run_js("""
            function inspectTopic() {
                const bodyText = (document.body.innerText || '').toLowerCase();
                const likeBtn = document.querySelector('button.btn-toggle-reaction-like');
                const wrapper = likeBtn ? likeBtn.closest('.discourse-reactions-reaction-button') : null;
                const isClosed = !!(
                    document.querySelector('.topic-statuses .d-icon-lock, .topic-statuses .fa-lock, .topic-status-info .d-icon-lock')
                ) || bodyText.includes('closed') || bodyText.includes('已关闭');
                const isArchived = !!(
                    document.querySelector('.topic-statuses .d-icon-archive, .topic-statuses .fa-archive, .topic-status-info .d-icon-archive')
                ) || bodyText.includes('archived') || bodyText.includes('已归档');
                const disabled = !likeBtn || likeBtn.disabled ||
                    likeBtn.getAttribute('disabled') !== null ||
                    likeBtn.getAttribute('aria-disabled') === 'true' ||
                    likeBtn.classList.contains('disabled') ||
                    (wrapper && wrapper.classList.contains('disabled'));
                const hasRefusedHint = bodyText.includes('不能对此帖子作出反应') ||
                    bodyText.includes('无法改变帖子') ||
                    bodyText.includes(\"can't react\") ||
                    bodyText.includes('cannot react');

                return {
                    is_closed: isClosed,
                    is_archived: isArchived,
                    has_like_button: !!likeBtn,
                    can_like: !!likeBtn && !disabled && !hasRefusedHint
                };
            }
            return inspectTopic();
            """)

            passed = bool(status) and not status.get("is_closed") and not status.get("is_archived") and status.get("has_like_button") and status.get("can_like")
            if not passed:
                self.log.debug(f"预检查跳过帖子: {topic['title']}")
            return passed
        except Exception as e:
            self.log.debug(f"预检查帖子失败: {topic['title']} -> {e}")
            return False

    def _select_topics_for_category(self, topics):
        """按最近活跃优先，并在抽样前做可互动预检查"""
        if not topics:
            return []

        limit = min(len(topics), int(self.config["precheck_limit"]))
        candidate_pool = topics[:limit]
        self.log.debug(f"准备预检查最近活跃的 {len(candidate_pool)} 个候选帖子")

        passed_topics = []
        for topic in candidate_pool:
            if self._precheck_topic(topic):
                passed_topics.append(topic)

        if not passed_topics:
            self.log.warning("当前板块没有通过预检查的可互动帖子")
            return []

        count = min(random.randint(2, 5), len(passed_topics))
        selected = random.sample(passed_topics, count)
        selected.sort(key=lambda item: item.get("last_activity_ts", 0), reverse=True)
        self.log.debug(f"预检查通过 {len(passed_topics)} 个帖子，本轮抽取 {len(selected)} 个")
        return selected

    def browse_topic(self, topic):
        """
        浏览单个帖子

        Args:
            topic: 帖子信息字典

        Returns:
            bool: 是否成功
        """
        url = topic["url"]
        if url.startswith("/"):
            url = self.config["base_url"] + url

        title = (
            topic["title"][:30] + "..." if len(topic["title"]) > 30 else topic["title"]
        )
        self.log.info(f"浏览: {title}")

        try:
            self.page.get(url)
            self._random_delay(2, 3, "帖子加载")

            # 滚动阅读
            scroll_count = random.randint(
                self.config["scroll_min"], self.config["scroll_max"]
            )

            for i in range(scroll_count):
                # 随机滚动距离
                distance = random.randint(300, 800)
                self.page.run_js(f"window.scrollBy(0, {distance})")
                self._random_delay(1, 2.5, f"滚动 {i + 1}/{scroll_count}")

                # 检查是否到底部
                at_bottom = self.page.run_js("""
                return (window.innerHeight + window.scrollY) >= document.body.offsetHeight - 100;
                """)
                if at_bottom:
                    self.log.debug("已到达页面底部")
                    break

            self.stats["topics"] += 1
            self.stats["floors"] += scroll_count

            # 随机点赞
            like_roll = random.random()
            if like_roll < self.config["like_rate"]:
                self.stats["like_attempts"] += 1
                self._do_like()
            else:
                self.stats["like_skipped_probability"] += 1
                self.log.debug(
                    f"本帖跳过点赞：随机值 {like_roll:.3f} >= 阈值 {self.config['like_rate']:.3f}"
                )

            return True

        except Exception as e:
            self.log.error(f"浏览帖子失败: {e}")
            return False

    def _do_like(self):
        """点赞主帖"""
        try:
            if self.like_disabled or self.config.get("like_rate", 0) <= 0:
                self.stats["like_skipped_disabled"] += 1
                self.log.debug("跳过点赞：当前会话已禁用点赞或点赞率为 0")
                return False

            result = self.page.run_js("""
            function getLikeButtonState(btn) {
                if (!btn) {
                    return {
                        exists: false,
                        liked: false,
                        disabled: false,
                        count: null,
                        text: '',
                        aria_pressed: null,
                        wrapper_class: '',
                        button_class: ''
                    };
                }
                const wrapper = btn.closest('.discourse-reactions-reaction-button');
                const countSelectors = [
                    '.reactions-counter',
                    '.like-count',
                    '.count',
                    '.d-button-label'
                ];
                let count = null;
                for (const sel of countSelectors) {
                    const ele = wrapper ? wrapper.querySelector(sel) : btn.querySelector(sel);
                    if (!ele) continue;
                    const text = (ele.innerText || ele.textContent || '').trim();
                    const matched = text.match(/\\d+/);
                    if (matched) {
                        count = parseInt(matched[0], 10);
                        break;
                    }
                }
                const liked = btn.classList.contains('has-like') ||
                    btn.classList.contains('my-likes') ||
                    btn.getAttribute('aria-pressed') === 'true' ||
                    (wrapper && (
                        wrapper.classList.contains('has-used') ||
                        wrapper.classList.contains('reacted') ||
                        wrapper.classList.contains('my-likes')
                    ));
                const disabled = btn.disabled ||
                    btn.getAttribute('disabled') !== null ||
                    btn.getAttribute('aria-disabled') === 'true' ||
                    btn.classList.contains('disabled') ||
                    (wrapper && wrapper.classList.contains('disabled'));
                return {
                    exists: true,
                    liked,
                    disabled,
                    count,
                    text: (btn.innerText || btn.textContent || '').trim(),
                    aria_pressed: btn.getAttribute('aria-pressed'),
                    wrapper_class: wrapper ? wrapper.className : '',
                    button_class: btn.className || ''
                };
            }

            function locatePrimaryLikeButton() {
                const selectors = [
                    '#post_1 button.btn-toggle-reaction-like',
                    'article#post_1 button.btn-toggle-reaction-like',
                    '.topic-post:first-of-type button.btn-toggle-reaction-like',
                    'button.btn-toggle-reaction-like'
                ];
                for (const sel of selectors) {
                    const btn = document.querySelector(sel);
                    if (btn) return btn;
                }
                return null;
            }

            function clickLike() {
                const btn = locatePrimaryLikeButton();
                if (!btn) {
                    return {clicked: false, reason: 'button-missing', before: getLikeButtonState(null)};
                }
                const before = getLikeButtonState(btn);
                if (before.liked) {
                    return {clicked: false, reason: 'already-liked', before};
                }
                if (before.disabled) {
                    return {clicked: false, reason: 'button-disabled', before};
                }
                btn.click();
                return {clicked: true, reason: '', before};
            }

            return clickLike();
            """)

            if not result or not result.get("clicked"):
                reason = (result or {}).get("reason", "unknown")
                if reason in ("button-missing", "button-disabled"):
                    self.stats["like_button_missing"] += 1
                    self.log.debug(f"跳过点赞：未找到可用点赞按钮（原因: {reason}）")
                elif reason == "already-liked":
                    self.stats["like_already_liked"] += 1
                    self.log.debug("跳过点赞：当前帖子已点赞")
                else:
                    self.stats["like_not_confirmed"] += 1
                    self.log.debug(f"跳过点赞：未执行点击（原因: {reason}）")
                return False

            self._random_delay(0.8, 1.5, "点赞后")
            before_state = (result or {}).get("before") or {}
            like_state = None
            for _ in range(6):
                like_state = self.page.run_js("""
                function getLikeButtonState(btn) {
                    if (!btn) {
                        return {
                            exists: false,
                            liked: false,
                            disabled: false,
                            count: null,
                            text: '',
                            aria_pressed: null,
                            wrapper_class: '',
                            button_class: ''
                        };
                    }
                    const wrapper = btn.closest('.discourse-reactions-reaction-button');
                    const countSelectors = [
                        '.reactions-counter',
                        '.like-count',
                        '.count',
                        '.d-button-label'
                    ];
                    let count = null;
                    for (const sel of countSelectors) {
                        const ele = wrapper ? wrapper.querySelector(sel) : btn.querySelector(sel);
                        if (!ele) continue;
                        const text = (ele.innerText || ele.textContent || '').trim();
                        const matched = text.match(/\\d+/);
                        if (matched) {
                            count = parseInt(matched[0], 10);
                            break;
                        }
                    }
                    const liked = btn.classList.contains('has-like') ||
                        btn.classList.contains('my-likes') ||
                        btn.getAttribute('aria-pressed') === 'true' ||
                        (wrapper && (
                            wrapper.classList.contains('has-used') ||
                            wrapper.classList.contains('reacted') ||
                            wrapper.classList.contains('my-likes')
                        ));
                    const disabled = btn.disabled ||
                        btn.getAttribute('disabled') !== null ||
                        btn.getAttribute('aria-disabled') === 'true' ||
                        btn.classList.contains('disabled') ||
                        (wrapper && wrapper.classList.contains('disabled'));
                    return {
                        exists: true,
                        liked,
                        disabled,
                        count,
                        text: (btn.innerText || btn.textContent || '').trim(),
                        aria_pressed: btn.getAttribute('aria-pressed'),
                        wrapper_class: wrapper ? wrapper.className : '',
                        button_class: btn.className || ''
                    };
                }

                function locatePrimaryLikeButton() {
                    const selectors = [
                        '#post_1 button.btn-toggle-reaction-like',
                        'article#post_1 button.btn-toggle-reaction-like',
                        '.topic-post:first-of-type button.btn-toggle-reaction-like',
                        'button.btn-toggle-reaction-like'
                    ];
                    for (const sel of selectors) {
                        const btn = document.querySelector(sel);
                        if (btn) return btn;
                    }
                    return null;
                }

                function collectMessages() {
                    const selectors = [
                        '.alert',
                        '.popup-alert',
                        '.fk-d-toast',
                        '.bootbox-body',
                        '[role="alert"]',
                        '.d-modal__body'
                    ];
                    const messages = [];
                    for (const sel of selectors) {
                        document.querySelectorAll(sel).forEach(ele => {
                            const text = (ele.innerText || ele.textContent || '').trim();
                            if (text && text.length <= 200) {
                                messages.push(text);
                            }
                        });
                    }
                    return messages;
                }

                const btn = locatePrimaryLikeButton();
                return {
                    ...getLikeButtonState(btn),
                    messages: collectMessages()
                };
                """)

                messages = like_state.get("messages") or []
                message = " | ".join(messages)
                before_count = before_state.get("count")
                after_count = like_state.get("count")
                count_increased = (
                    isinstance(before_count, int)
                    and isinstance(after_count, int)
                    and after_count > before_count
                )
                state_changed = (
                    before_state.get("aria_pressed") != like_state.get("aria_pressed")
                    or before_state.get("wrapper_class") != like_state.get("wrapper_class")
                    or before_state.get("button_class") != like_state.get("button_class")
                )
                if like_state.get("liked") or count_increased or state_changed:
                    self.stats["likes"] += 1
                    detail = []
                    if like_state.get("liked"):
                        detail.append("liked-flag")
                    if count_increased:
                        detail.append(f"count {before_count}->{after_count}")
                    if state_changed:
                        detail.append("dom-state-changed")
                    self.log.success(f"点赞成功（确认依据: {', '.join(detail)}）")
                    return True

                if any(
                    key in message.lower()
                    for key in ["can't react", "cannot react", "can't change post"]
                ) or "无法改变帖子" in message or "不能对此帖子作出反应" in message:
                    break

                time.sleep(0.8)

            message = " | ".join((like_state or {}).get("messages") or [])
            lowered = message.lower()
            if (
                "无法改变帖子" in message
                or "不能对此帖子作出反应" in message
                or "can't change post" in lowered
                or "cannot react" in lowered
                or "can't react" in lowered
            ):
                self.like_disabled = True
                self.stats["like_rejected"] += 1
                self._dismiss_feedback_popup()
                self.log.warning(f"点赞失败：{message}")
                self.log.warning("检测到站点拒绝点赞，当前会话后续将自动跳过点赞")
            else:
                self.stats["like_not_confirmed"] += 1
                debug_bits = []
                if before_state:
                    debug_bits.append(
                        "前状态="
                        f"liked:{before_state.get('liked')} count:{before_state.get('count')} "
                        f"aria:{before_state.get('aria_pressed')}"
                    )
                if like_state:
                    debug_bits.append(
                        "后状态="
                        f"liked:{like_state.get('liked')} count:{like_state.get('count')} "
                        f"aria:{like_state.get('aria_pressed')}"
                    )
                self.log.debug(
                    "点赞未确认成功："
                    + (message or "无明确提示")
                    + (f"；{'；'.join(debug_bits)}" if debug_bits else "")
                )
            return False

        except Exception as e:
            self.stats["like_errors"] += 1
            self.log.debug(f"点赞失败: {e}")
            return False

    def _dismiss_feedback_popup(self):
        """尝试关闭站点提示弹窗，避免遮挡后续操作"""
        try:
            self.page.run_js("""
            function dismissPopup() {
                const closeSelectors = [
                    '.popup-alert .close',
                    '.popup-alert button',
                    '.fk-d-toast button',
                    '.bootbox-close-button',
                    '.bootbox .btn',
                    '[aria-label="Close"]'
                ];
                for (const sel of closeSelectors) {
                    const btn = document.querySelector(sel);
                    if (btn) {
                        btn.click();
                        return true;
                    }
                }

                const popupSelectors = [
                    '.popup-alert',
                    '.fk-d-toast',
                    '.bootbox',
                    '[role="alert"]'
                ];
                let removed = false;
                for (const sel of popupSelectors) {
                    document.querySelectorAll(sel).forEach(ele => {
                        ele.remove();
                        removed = true;
                    });
                }
                return removed;
            }
            return dismissPopup();
            """)
        except Exception:
            pass

    def run(self, target_topics=30, headless=True, proxy=None):
        """
        运行自动浏览任务

        Args:
            target_topics: 目标浏览帖子数
            headless: 是否无头模式
            proxy: 代理地址

        Returns:
            dict: 统计结果
        """
        self.log.info("=" * 60)
        self.log.info("Linux.do 自动浏览任务开始")
        self.log.info(f"目标: 浏览 {target_topics} 个帖子")
        self.log.info("=" * 60)

        start_time = time.time()
        should_close_browser = True

        try:
            # 启动浏览器
            if not self.start_browser(headless=headless, proxy=proxy):
                return self.stats

            # 登录
            if not self.login():
                if not headless:
                    should_close_browser = False
                    self.log.warning("登录失败，浏览器窗口已保留，便于你继续检查页面状态")
                return self.stats

            # 获取启用的板块
            enabled_categories = [c for c in CATEGORIES if c.get("enabled", True)]
            random.shuffle(enabled_categories)

            self.log.info(f"将浏览 {len(enabled_categories)} 个板块")

            # 开始浏览
            while self.stats["topics"] < target_topics:
                for category in enabled_categories:
                    if self.stats["topics"] >= target_topics:
                        break

                    # 获取帖子列表
                    topics = self.get_topics(category)
                    if not topics:
                        continue

                    # 最近活跃优先，并在抽样前预检查可互动性
                    selected = self._select_topics_for_category(topics)
                    if not selected:
                        continue

                    for topic in selected:
                        if self.stats["topics"] >= target_topics:
                            break

                        self.browse_topic(topic)
                        self._random_delay(reason="切换帖子")

                # 如果一轮结束还没达到目标，重新打乱板块顺序
                random.shuffle(enabled_categories)

        except KeyboardInterrupt:
            self.log.warning("用户中断")

        except Exception as e:
            self.log.error(f"运行出错: {e}")

        finally:
            # 关闭浏览器
            if self.page and should_close_browser:
                try:
                    self.page.quit()
                except:
                    pass

        # 统计结果
        elapsed = time.time() - start_time
        elapsed_min = int(elapsed / 60)
        elapsed_sec = int(elapsed % 60)

        self.log.info("=" * 60)
        self.log.info("任务完成")
        self.log.info(f"用时: {elapsed_min}分{elapsed_sec}秒")
        self.log.info(f"浏览帖子: {self.stats['topics']}")
        self.log.info(f"点赞数: {self.stats['likes']}")
        self.log.info(
            "点赞明细: "
            f"尝试={self.stats['like_attempts']}, "
            f"随机跳过={self.stats['like_skipped_probability']}, "
            f"会话禁用={self.stats['like_skipped_disabled']}, "
            f"按钮不可用={self.stats['like_button_missing']}, "
            f"已点赞={self.stats['like_already_liked']}, "
            f"站点拒绝={self.stats['like_rejected']}, "
            f"未确认成功={self.stats['like_not_confirmed']}, "
            f"异常={self.stats['like_errors']}"
        )
        self.log.info(f"滚动次数: {self.stats['floors']}")
        self.log.info("=" * 60)

        return self.stats


# ============================================================================
# 命令行入口
# ============================================================================


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="Linux.do 论坛自动浏览脚本（无头版）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python linux_do_headless.py -u myuser -p mypass
  python linux_do_headless.py -u myuser -p mypass --topics 50
  python linux_do_headless.py -u myuser -p mypass --proxy 127.0.0.1:7897
  python linux_do_headless.py  # 自动读取当前目录 .env

环境变量:
  LINUXDO_USERNAME  用户名
  LINUXDO_PASSWORD  密码
  LINUXDO_PROXY     代理地址（可选）
  LINUXDO_TOPICS    浏览帖子数（可选）
  LINUXDO_LIKE_RATE 点赞概率 0-100（可选）
  LINUXDO_RECENT_DAYS 仅选择最近活跃 N 天的帖子（可选）
  LINUXDO_HEADLESS  是否无头模式 true/false（可选）
  LINUXDO_DEBUG     是否开启调试日志 true/false（可选）
  LINUXDO_MANUAL_LOGIN 是否手动登录 true/false（可选）
        """,
    )

    parser.add_argument(
        "-u", "--username", help="Linux.do 用户名（或设置环境变量 LINUXDO_USERNAME）"
    )
    parser.add_argument(
        "-p", "--password", help="Linux.do 密码（或设置环境变量 LINUXDO_PASSWORD）"
    )
    parser.add_argument("--proxy", help="代理地址，如 127.0.0.1:7897")
    parser.add_argument("--topics", type=int, help="浏览帖子数量，默认 30")
    parser.add_argument(
        "--like-rate", type=int, help="点赞概率（0-100），默认 30"
    )
    parser.add_argument(
        "--recent-days", type=int, help="仅选择最近活跃 N 天的帖子，默认 30"
    )
    parser.add_argument(
        "--no-headless", action="store_true", help="禁用无头模式（显示浏览器窗口）"
    )
    parser.add_argument("--debug", action="store_true", help="调试模式")
    parser.add_argument(
        "--manual-login",
        action="store_true",
        help="手动在浏览器中完成登录和人机验证（默认在可见模式启用）",
    )

    return parser.parse_args()


def main():
    """主函数"""
    load_dotenv()
    args = parse_args()

    # 获取用户名和密码（优先命令行参数，其次环境变量）
    username = args.username or os.environ.get("LINUXDO_USERNAME")
    password = args.password or os.environ.get("LINUXDO_PASSWORD")
    proxy = args.proxy or os.environ.get("LINUXDO_PROXY")
    try:
        topics = (
            args.topics
            if args.topics is not None
            else parse_int_env("LINUXDO_TOPICS", 30)
        )
        like_rate = (
            args.like_rate
            if args.like_rate is not None
            else parse_int_env("LINUXDO_LIKE_RATE", 30)
        )
        recent_days = (
            args.recent_days
            if args.recent_days is not None
            else parse_int_env("LINUXDO_RECENT_DAYS", 30)
        )
        env_headless = parse_bool_env(os.environ.get("LINUXDO_HEADLESS"))
        headless = (
            not args.no_headless
            if env_headless is None or args.no_headless
            else env_headless
        )
        debug = args.debug or parse_bool_env(os.environ.get("LINUXDO_DEBUG")) is True
        env_manual_login = parse_bool_env(os.environ.get("LINUXDO_MANUAL_LOGIN"))
        manual_login = (
            args.manual_login
            or (env_manual_login is True)
        )
    except ValueError as e:
        print(f"错误: {e}")
        sys.exit(1)

    # 验证必要参数
    has_profile_state = profile_has_browser_state()
    if not manual_login and not has_profile_state and (not username or not password):
        print("错误: 请提供用户名和密码")
        print()
        print("方式一: 命令行参数")
        print("  python linux_do_headless.py -u 用户名 -p 密码")
        print()
        print("方式二: 当前目录 .env")
        print("  LINUXDO_USERNAME='用户名'")
        print("  LINUXDO_PASSWORD='密码'")
        print("  python linux_do_headless.py")
        sys.exit(1)

    # 创建日志工具
    logger = Logger(debug=debug)
    logger.info(
        f"运行配置: 点赞率={like_rate}%, 最近活跃={recent_days}天, 无头模式={'开启' if headless else '关闭'}, 手动登录={'开启' if manual_login else '关闭'}, 本地状态目录={'已发现' if has_profile_state else '未发现'}"
    )

    # 配置
    config = {
        "like_rate": like_rate / 100,  # 转换为小数
        "recent_days": recent_days,
    }

    # 创建机器人并运行
    bot = LinuxDoBot(username=username, password=password, config=config, logger=logger)
    bot.manual_login = manual_login

    stats = bot.run(target_topics=topics, headless=headless, proxy=proxy)

    # 返回状态码
    sys.exit(0 if stats["topics"] > 0 else 1)


if __name__ == "__main__":
    main()
