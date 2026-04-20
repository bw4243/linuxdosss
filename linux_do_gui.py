# -*- coding: utf-8 -*-
"""
Linux.do 论坛刷帖助手 v8.4
功能：
1. 自动获取用户等级和升级进度
2. 多板块浏览
3. 随机点赞帖子和回复
4. AI 自动评论
5. 统计报告
6. 防风控机制（随机间隔）
7. 升级进度实时追踪
8. 系统托盘支持
9. 快速浏览模式（增加浏览话题数）
10. 真实进度变化统计
"""

import sys, os, random, time, json, threading, asyncio, re
import queue
import urllib.request
import urllib.error
from datetime import datetime, date
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*args, **kwargs):
        return False

# Reuse LinuxDo AI reply config when GUI is launched from the repository root.
ROOT_DIR = Path(__file__).resolve().parent
ROOT_ENV_PATH = ROOT_DIR / ".env"
LINUXDO_ENV_PATH = ROOT_DIR / "LinuxDo" / ".env"
if ROOT_ENV_PATH.exists():
    load_dotenv(ROOT_ENV_PATH, override=False)
if LINUXDO_ENV_PATH.exists():
    load_dotenv(LINUXDO_ENV_PATH, override=False)


def _env_flag(name, default=False):
    """读取布尔环境变量。"""
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _current_ai_reply_mode():
    """Return the authoritative AI reply mode ('off'/'dry_run'/'live').

    Single source of truth = ``settings.ai_reply.mode`` (resolver already
    folds the legacy ``AI_REPLY_ENABLED`` / ``AI_REPLY_PREVIEW_ONLY`` env
    vars). Falls back to ``off`` when the LinuxDo package isn't importable
    — in that mode ``AIReplyManager`` is also ``None`` so the AI reply
    code paths are unreachable anyway.
    """
    if _get_linuxdo_settings is None:
        return "off"
    try:
        return _get_linuxdo_settings().ai_reply.mode
    except Exception:
        return "off"

# Merged auto-comment: safe import of full AI reply logic from prior project (LinuxDo/ai_reply_manager)
try:
    from LinuxDo.linuxdo.ai_reply_manager import AIReplyManager
    from LinuxDo.linuxdo.api_scraper import TopicContent, Reply
    from LinuxDo.linuxdo.config import cfg as AI_CFG
    from LinuxDo.linuxdo.settings import get_settings as _get_linuxdo_settings
    from LinuxDo.linuxdo.ai_reply_storage import (
        list_drafts as _list_drafts,
    )
except ImportError:
    AIReplyManager = None  # Fallback for GUI-only mode when LinuxDo/ package is absent
    TopicContent = None
    Reply = None
    AI_CFG = None
    _get_linuxdo_settings = None
    _list_drafts = None

# Linux 输入法兼容性修复（必须在导入 tkinter 之前设置）
import platform

if platform.system() == "Linux":
    # 尝试检测并设置输入法环境变量
    if "GTK_IM_MODULE" not in os.environ:
        # 检测 fcitx
        if os.path.exists("/usr/bin/fcitx") or os.path.exists("/usr/bin/fcitx5"):
            os.environ["GTK_IM_MODULE"] = "fcitx"
            os.environ["QT_IM_MODULE"] = "fcitx"
            os.environ["XMODIFIERS"] = "@im=fcitx"
        # 检测 ibus
        elif os.path.exists("/usr/bin/ibus"):
            os.environ["GTK_IM_MODULE"] = "ibus"
            os.environ["QT_IM_MODULE"] = "ibus"
            os.environ["XMODIFIERS"] = "@im=ibus"

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox

# 版本信息
VERSION = "8.4.1"
GITHUB_REPO = "icysaintdx/linuxdosss"

# 跨平台字体配置
import platform

if platform.system() == "Darwin":  # macOS
    FONT_FAMILY = "PingFang SC"
    FONT_MONO = "Menlo"
elif platform.system() == "Linux":
    FONT_FAMILY = "Noto Sans CJK SC"
    FONT_MONO = "Monospace"
else:  # Windows
    FONT_FAMILY = "Microsoft YaHei UI"
    FONT_MONO = "Consolas"

# 托盘支持（macOS 上禁用，因为可能导致 UI 问题）
TRAY_SUPPORT = False
if platform.system() != "Darwin":  # 非 macOS
    try:
        import pystray
        from PIL import Image, ImageDraw

        TRAY_SUPPORT = True
    except ImportError:
        TRAY_SUPPORT = False
else:
    # macOS 上尝试导入 PIL（用于其他功能），但禁用托盘
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        pass

try:
    from seleniumbase_uc import (
        DEFAULT_PROFILE_DIR,
        create_uc_page,
        load_cookies,
        profile_has_browser_state,
    )
except:
    print("pip install seleniumbase")
    sys.exit(1)


def get_icon_path():
    """获取图标路径"""
    if getattr(sys, "frozen", False):
        # 打包后的路径
        base_path = sys._MEIPASS
    else:
        # 开发环境路径
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, "icon.ico")


def create_tray_image(color="#0f3460"):
    """创建托盘图标图像"""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 背景圆形
    padding = 4
    draw.ellipse([padding, padding, size - padding, size - padding], fill=color)

    # 内圈
    inner_padding = 12
    draw.ellipse(
        [inner_padding, inner_padding, size - inner_padding, size - inner_padding],
        fill="#1a1a2e",
    )

    # 中心点
    center = size // 2
    dot_size = 8
    draw.ellipse(
        [center - dot_size, center - dot_size, center + dot_size, center + dot_size],
        fill="#00d9ff",
    )

    return img


# 板块配置
CATS = [
    {"n": "开发调优", "u": "/c/develop/4", "e": True},
    {"n": "国产替代", "u": "/c/domestic/98", "e": True},
    {"n": "资源荟萃", "u": "/c/resource/14", "e": True},
    {"n": "网盘资源", "u": "/c/resource/cloud-asset/94", "e": True},
    {"n": "文档共建", "u": "/c/wiki/42", "e": True},
    {"n": "积分乐园", "u": "/c/credit/106", "e": False},
    {"n": "非我莫属", "u": "/c/job/27", "e": True},
    {"n": "读书成诗", "u": "/c/reading/32", "e": True},
    {"n": "扬帆起航", "u": "/c/startup/46", "e": False},
    {"n": "前沿快讯", "u": "/c/news/34", "e": True},
    {"n": "网络记忆", "u": "/c/feeds/92", "e": True},
    {"n": "福利羊毛", "u": "/c/welfare/36", "e": True},
    {"n": "搞七捻三", "u": "/c/gossip/11", "e": True},
    {"n": "社区孵化", "u": "/c/incubator/102", "e": False},
    {"n": "虫洞广场", "u": "/c/square/110", "e": True},
    {"n": "运营反馈", "u": "/c/feedback/2", "e": False},
]

CFG = {
    "proxy": "127.0.0.1:7897",
    "base": "https://linux.do",
    "connect": "https://connect.linux.do",
    "like_rate": 0.0,  # Restored safety default (v8.4+): OFF by default per risk warning
    "reply_rate": 0.0,  # Restored safety default: auto-comment OFF by default + risk popup
    "like_reply_rate": 0.15,
    "use_ai_reply": False,  # Merged from prior project: enable AI review mode (LinuxDo/ai_reply_manager)
    "ai_reply_max_per_run": 5,
    "scroll_time": 3,
    "wait_min": 1,
    "wait_max": 3,
    "recent_days": 30,
    "max_topics_per_category": 5,
    "precheck_limit": 8,
    "tpl": [
        # 感谢类
        "感谢分享！学习了",
        "感谢楼主的分享",
        "感谢分享，很有帮助",
        "感谢大佬的分享",
        "感谢楼主无私分享",
        "感谢分享，收藏学习",
        "感谢楼主，学到了",
        "感谢分享，受益匪浅",
        # 学习类
        "学习了，谢谢楼主！",
        "学到了新知识，感谢",
        "涨知识了，谢谢分享",
        "学习学习，感谢大佬",
        "又学到了，感谢楼主",
        "学习一下，感谢分享",
        "认真学习中，感谢",
        "好好学习天天向上",
        # 支持类
        "支持一下，感谢分享",
        "支持楼主，继续加油",
        "必须支持，感谢分享",
        "大力支持，感谢楼主",
        "支持支持，学习了",
        "强烈支持，感谢分享",
        # 收藏类
        "好文章，收藏了",
        "收藏了，感谢分享",
        "先收藏，慢慢学习",
        "收藏学习，感谢楼主",
        "马克一下，感谢分享",
        "mark一下，以后学习",
        "先马后看，感谢分享",
        # 赞美类
        "不错不错，学习了",
        "写得很好，感谢分享",
        "内容很棒，感谢楼主",
        "干货满满，感谢分享",
        "质量很高，感谢楼主",
        "很有价值，感谢分享",
        "非常实用，感谢楼主",
        "很有帮助，感谢分享",
        # 前排类
        "前排围观，感谢分享",
        "前排学习，感谢楼主",
        "前排支持，感谢分享",
        "前排关注，学习了",
        "前排占座，感谢分享",
        # 佬类
        "谢谢佬，学习了",
        "感谢佬的分享",
        "佬太强了，学习了",
        "跟着佬学习一下",
        "佬就是佬，感谢分享",
        "大佬牛逼，学习了",
        "膜拜大佬，感谢分享",
        # 其他
        "路过学习，感谢分享",
        "围观学习，感谢楼主",
        "来学习一下，感谢",
        "看看学习，感谢分享",
        "顶一下，感谢分享",
        "顶顶顶，感谢楼主",
        "帮顶一下，感谢分享",
        "好帖必顶，感谢楼主",
        "精华帖子，感谢分享",
        "优质内容，感谢楼主",
        "实用干货，感谢分享",
        "很有意思，感谢楼主",
        "长见识了，感谢分享",
        "开眼界了，感谢楼主",
        "受教了，感谢分享",
        "茅塞顿开，感谢楼主",
    ],
}


class Bot:
    def __init__(
        s,
        cfg,
        cats,
        lg,
        update_info=None,
        update_progress=None,
        update_countdown=None,
        mode="endless",
        target_value=0,
        enable_like=True,
        enable_reply=True,
        enable_wait=True,
        browse_mode="deep",
    ):
        s.cfg = cfg
        s.cats = cats
        s.lg = lg
        s.update_info = update_info
        s.update_progress = update_progress  # 新增：更新进度回调
        s.update_countdown = update_countdown  # 新增：更新倒计时回调
        s.mode = mode  # 运行模式：endless(无尽), topics(帖子数), time(时间限制)
        s.target_value = target_value  # 目标值：帖子数或分钟数
        s.enable_like = enable_like  # 是否启用自动点赞
        s.enable_reply = enable_reply  # 是否启用 AI 自动回复
        s.enable_wait = enable_wait  # 是否启用等待时间
        s.browse_mode = browse_mode  # 浏览模式：deep(深度爬楼), quick(快速浏览3-5层)
        s.pg = None
        s.run = False
        s.stats = {"topic": 0, "like": 0, "reply": 0, "like_reply": 0, "floors": 0}
        s.user_info = None
        s.level_requirements = []  # 保存升级要求
        s.initial_level_info = None  # 保存初始等级信息用于对比
        s.start_time = None  # 记录开始时间
        s.cookies_path = os.path.join(os.getcwd(), "browser_data", "cookies.json")
        _gui_udir = _get_linuxdo_settings().gui.user_data_dir if _get_linuxdo_settings else ""
        s.profile_dir = _gui_udir or str(DEFAULT_PROFILE_DIR)
        s.visited_topic_urls = set()
        s.ai_reply_manager = None
        s._ai_loop = None  # 常驻事件循环，避免每次 asyncio.run 重建/销毁连接池

    def _random_delay(s, min_sec=0.5, max_sec=2.0, reason=""):
        """防风控：随机延迟"""
        delay = random.uniform(min_sec, max_sec)
        if reason:
            s.lg(f"[防风控] {reason}，等待 {delay:.1f}s")
        time.sleep(delay)

    def _normalize_topic_url(s, url):
        if not url:
            return ""
        if url.startswith("http://") or url.startswith("https://"):
            return url
        return s.cfg["base"].rstrip("/") + "/" + url.lstrip("/")

    def _page_has_human_verification(s, strict=True):
        if not s.pg or not hasattr(s.pg, "has_human_verification"):
            try:
                text = s.pg.run_js("return document.body.innerText || ''") if s.pg else ""
                return any(k in text for k in ("人机验证", "验证", "请稍候"))
            except Exception:
                return False
        return s.pg.has_human_verification(strict=strict)

    def _safe_get(s, url, reason="", retries=2, wait_range=(1.5, 3.0), strict_challenge_check=True):
        last_error = None
        for attempt in range(1, retries + 1):
            try:
                s.pg.get(url, auto_handle_challenge=True)
                if wait_range:
                    s._random_delay(wait_range[0], wait_range[1], reason or "页面加载")

                if strict_challenge_check and s._page_has_human_verification(strict=True):
                    s.lg(f"{reason or url} 加载后仍处于挑战页，准备重试")
                    if attempt < retries:
                        s._random_delay(2.0, 4.0, "挑战页重试等待")
                        continue
                    return False
                return True
            except Exception as e:
                last_error = e
                if attempt < retries:
                    s.lg(f"{reason or url} 加载失败，重试中: {e}")
                    s._random_delay(1.0, 2.0, "重试加载")
        s.lg(f"{reason or url} 加载失败: {last_error}")
        return False

    def _reuse_cookie_session(s):
        if not os.path.exists(s.cookies_path):
            return False

        s.lg(f"检测到 Cookie 文件，尝试优先复用: {s.cookies_path}")
        try:
            loaded = load_cookies(
                s.pg.driver,
                Path(s.cookies_path),
                domain=urlparse(s.cfg["base"]).netloc or "linux.do",
            )
            if not loaded:
                return False
            user_ele = s.pg.ele("#current-user", timeout=3)
            if user_ele:
                s.lg("已通过 cookies.json 复用登录态")
                return True
        except Exception as e:
            s.lg(f"Cookie 复用失败: {e}")
        return False

    def _reuse_existing_session(s):
        if not profile_has_browser_state(s.profile_dir):
            return False

        s.lg("检测到已有浏览器状态，尝试复用...")
        candidates = [
            (s.cfg["base"], "首页登录态检查"),
            (s.cfg["base"].rstrip("/") + "/latest", "最新页登录态检查"),
        ]
        for url, reason in candidates:
            if not s._safe_get(url, reason=reason, retries=2, strict_challenge_check=True):
                continue
            user_ele = s.pg.ele("#current-user", timeout=3)
            if user_ele:
                s.lg(f"已复用现有登录态（来源: {reason}）")
                return True
        return False

    def start(s):
        # 确保先关闭旧的浏览器实例
        if s.pg:
            s.lg("关闭旧的浏览器实例...")
            try:
                s.pg.quit()
                time.sleep(1)  # 等待浏览器完全关闭
            except:
                pass
            s.pg = None

        s.lg("启动浏览器...")

        # 重试机制（处理 404 错误）
        max_retries = 3
        for attempt in range(max_retries):
            try:
                # 设置浏览器窗口大小为屏幕高度
                import tkinter as tk

                root = tk.Tk()
                screen_height = root.winfo_screenheight()
                root.destroy()

                # 设置窗口大小：宽度1200，高度为屏幕高度
                s.lg(f"设置浏览器窗口大小: 1200x{screen_height}")

                s.pg = create_uc_page(
                    headless=False,
                    proxy=s.cfg["proxy"],
                    user_data_dir=s.profile_dir,
                    window_size=f"1200,{screen_height}",
                )
                s.lg("浏览器就绪")
                return True

            except Exception as e:
                error_msg = str(e)
                if "404" in error_msg and attempt < max_retries - 1:
                    s.lg(f"启动失败（尝试 {attempt + 1}/{max_retries}），重试中...")
                    time.sleep(2)
                    continue
                else:
                    s.lg(f"启动失败: {error_msg}")
                    return False

        return False

    def stop(s):
        s.run = False

    def close(s):
        # P1-A: 先停 worker 再关 manager，避免 worker 还在 asyncio 调用中就被释放
        s.run = False
        if s.ai_reply_manager:
            try:
                s.ai_reply_manager.close()
            except Exception as e:
                s.lg(f"关闭 AI 回复管理器时出错: {e}")
            s.ai_reply_manager = None
        if s._ai_loop is not None:
            try:
                s._ai_loop.close()
            except Exception as e:
                s.lg(f"关闭 AI 事件循环时出错: {e}")
            s._ai_loop = None
        if s.pg:
            try:
                s.pg.quit()
                time.sleep(0.5)  # 等待浏览器关闭
            except Exception as e:
                s.lg(f"关闭浏览器时出错: {e}")
            s.pg = None  # 清空引用

    def check_login(s, wait_for_login=True, max_wait=600, check_interval=15):
        """
        检查登录状态
        wait_for_login: 是否等待用户登录
        max_wait: 最大等待时间（秒）
        check_interval: 检查间隔（秒）
        """
        s.lg("检查登录...")
        if s._reuse_cookie_session():
            return True

        if s._reuse_existing_session():
            return True

        if not s._safe_get(s.cfg["base"], reason="首页登录态检查", retries=2, strict_challenge_check=False):
            return False

        start_time = time.time()
        check_count = 0
        first_check = True

        while s.run:
            check_count += 1
            try:
                # 不刷新页面，直接检查当前页面的登录状态
                user_ele = s.pg.ele("#current-user", timeout=3)
                if user_ele:
                    try:
                        img = s.pg.ele("#current-user img", timeout=2)
                        s.user_info = {"username": img.attr("title") if img else "用户"}
                    except:
                        s.user_info = {"username": "用户"}
                    s.lg("已登录: " + s.user_info["username"])
                    return True
            except Exception as e:
                pass  # 未找到登录元素，继续等待

            # 未登录
            if not wait_for_login:
                s.lg("未登录，请先登录")
                return False

            # 检查是否超时
            elapsed = time.time() - start_time
            remaining = max_wait - elapsed

            if remaining <= 0:
                s.lg("等待登录超时，请重新启动")
                return False

            if first_check:
                s.lg("未检测到登录，请在浏览器中完成登录")
                s.lg("提示：登录成功后会自动检测，无需其他操作")
                s.lg(f"检查间隔：{check_interval}秒，最长等待：{int(remaining)}秒")
                if s._page_has_human_verification(strict=True):
                    s.lg("当前页面检测到验证组件，请先在浏览器中完成人机验证")
                first_check = False
            else:
                s.lg(f"第{check_count}次检查，未检测到登录，剩余等待{int(remaining)}秒")

            # 等待一段时间后重新检查（不刷新页面，避免打断用户输入）
            time.sleep(check_interval)

        return False

    def get_level_info(s, is_final=False):
        """获取等级信息"""
        s.lg("获取等级信息...")
        try:
            # 如果是最终获取，先强制刷新页面确保数据最新
            if is_final:
                s.lg("强制刷新页面获取最新数据...")
                s.pg.get(s.cfg["connect"])
                time.sleep(2)
                # 刷新页面
                s.pg.run_js("location.reload(true)")
                time.sleep(4)
            else:
                s.pg.get(s.cfg["connect"])
                time.sleep(4)

            info = s.pg.run_js("""
            function getLevelInfo() {
                const result = {
                    username: '',
                    level: '',
                    nextLevel: '',
                    requirements: []
                };
                
                // 获取用户名和等级
                const h1 = document.querySelector('h1');
                if (h1) {
                    const text = h1.textContent;
                    const match = text.match(/\\((.+?)\\)\\s*(\\d+)级用户/);
                    if (match) {
                        result.username = match[1];
                        result.level = match[2];
                    }
                }
                
                // 获取下一级要求
                const h2s = document.querySelectorAll('h2');
                h2s.forEach(h2 => {
                    const text = h2.textContent;
                    if (text.includes('信任级别')) {
                        const match = text.match(/信任级别\\s*(\\d+)/);
                        if (match) {
                            result.nextLevel = match[1];
                        }
                    }
                });
                
                // 获取升级要求表格
                const tables = document.querySelectorAll('table');
                tables.forEach(table => {
                    const rows = table.querySelectorAll('tr');
                    rows.forEach(row => {
                        const cells = row.querySelectorAll('td');
                        if (cells.length >= 3) {
                            const name = cells[0].textContent.trim();
                            const current = cells[1].textContent.trim();
                            const required = cells[2].textContent.trim();
                            if (name && current && required && name !== '要求') {
                                result.requirements.push({
                                    name: name,
                                    current: current,
                                    required: required
                                });
                            }
                        }
                    });
                });
                
                return result;
            }
            return getLevelInfo();
            """)

            if info:
                s.user_info = info
                s.lg("用户: " + info.get("username", "未知"))
                s.lg("当前等级: " + info.get("level", "未知") + "级")
                if info.get("nextLevel"):
                    s.lg("下一级: " + info.get("nextLevel") + "级")
                if info.get("requirements"):
                    s.lg("升级要求:")
                    for req in info["requirements"][:8]:
                        s.lg(
                            "  "
                            + req["name"]
                            + ": "
                            + req["current"]
                            + "/"
                            + req["required"]
                        )

                # 更新GUI显示
                if s.update_info:
                    s.update_info(info, is_final)

                # 保存升级要求用于进度追踪
                s.level_requirements = info.get("requirements", [])

                # 首次获取时保存初始等级信息
                if not is_final and s.initial_level_info is None:
                    s.initial_level_info = info.copy()

                return info
        except Exception as e:
            s.lg("获取等级失败: " + str(e))
        return None

    def get_topics(s, cat):
        """使用JS获取帖子列表（按回复数排序）"""
        url = s.cfg["base"] + cat["u"]
        s.lg("进入板块: " + cat["n"])
        if not s._safe_get(url, reason="板块加载", retries=2, strict_challenge_check=True):
            s.lg("板块加载失败或被验证页阻断")
            return []

        # 点击"回复"按钮进行排序
        s.lg("点击'回复'按钮进行排序...")
        clicked = s.pg.run_js("""
        function clickRepliesSort() {
            // 查找回复排序按钮
            const replyButton = document.querySelector('th[data-sort-order="posts"] button');
            if (replyButton) {
                replyButton.click();
                return true;
            }
            return false;
        }
        return clickRepliesSort();
        """)

        if clicked:
            s.lg("已点击回复排序按钮")
            time.sleep(2)  # 等待排序完成
        else:
            s.lg("未找到回复排序按钮，使用默认排序")

        # 使用JS获取帖子 - 基于实际HTML结构
        recent_days = int(s.cfg.get("recent_days", 30))
        topics = s.pg.run_js("""
        function getTopics(maxRecentDays) {
            const now = Date.now();
            const maxAgeMs = maxRecentDays > 0 ? maxRecentDays * 24 * 60 * 60 * 1000 : 0;
            const rows = document.querySelectorAll('tr.topic-list-item');
            const topics = [];
            rows.forEach(row => {
                const link = row.querySelector('a.title.raw-link.raw-topic-link, a.title');
                if (link) {
                    const href = link.getAttribute('href');
                    const title = link.textContent.trim();
                    const topicId = row.getAttribute('data-topic-id');
                    const timeEl = row.querySelector('td.activity time[datetime], a.last-posted-at time[datetime], time[datetime], .relative-date[data-time]');
                    let ts = 0;
                    if (timeEl) {
                        const raw = timeEl.getAttribute('datetime') || timeEl.getAttribute('data-time');
                        if (raw) {
                            const parsed = Date.parse(raw);
                            if (!Number.isNaN(parsed)) {
                                ts = parsed;
                            }
                        }
                    }
                    // 跳过置顶帖
                    if (href && title && !row.classList.contains('pinned')) {
                        if (maxAgeMs && ts && (now - ts > maxAgeMs)) {
                            return;
                        }
                        topics.push({
                            url: href,
                            title: title.substring(0, 50),
                            id: topicId,
                            last_activity_ts: ts
                        });
                    }
                }
            });
            return topics;
        }
        return getTopics(__RECENT_DAYS__);
        """.replace("__RECENT_DAYS__", str(recent_days)))

        return topics or []

    def get_floor_info(s):
        """获取楼层信息（当前楼层/总楼层）

        支持两种显示格式：
        1. 宽窗口：.timeline-replies 显示 "1/169"
        2. 窄窗口：#topic-progress .nums 显示 <span>69</span><span>/</span><span>74</span>
        """
        floor_info = s.pg.run_js("""
        function getFloorInfo() {
            // 方法1：尝试从 .timeline-replies 获取（宽窗口）
            const timelineElement = document.querySelector('.timeline-replies');
            if (timelineElement) {
                const text = timelineElement.textContent.trim();
                const match = text.match(/(\\d+)\\s*\\/\\s*(\\d+)/);
                if (match) {
                    return {
                        current: parseInt(match[1]),
                        total: parseInt(match[2]),
                        source: 'timeline-replies'
                    };
                }
            }
            
            // 方法2：尝试从 #topic-progress .nums 获取（窄窗口）
            const progressElement = document.querySelector('#topic-progress .nums');
            if (progressElement) {
                const spans = progressElement.querySelectorAll('span');
                if (spans.length >= 3) {
                    const current = parseInt(spans[0].textContent);
                    const total = parseInt(spans[2].textContent);
                    if (!isNaN(current) && !isNaN(total)) {
                        return {
                            current: current,
                            total: total,
                            source: 'topic-progress'
                        };
                    }
                }
            }
            
            return null;
        }
        return getFloorInfo();
        """)

        return floor_info

    def scroll_page(s, duration=None, quick_mode=False):
        """爬楼模式 - 使用楼层计数器跟踪进度

        quick_mode: 快速浏览模式，只爬3-5层就返回
        返回值: 实际爬过的楼层数（结束楼层 - 开始楼层）
        """
        # 如果是快速浏览模式或者Bot设置为quick模式
        if quick_mode or s.browse_mode == "quick":
            return s._scroll_page_quick()

        # 获取初始楼层信息
        floor_info = s.get_floor_info()
        if not floor_info:
            s.lg("⚠ 无法获取楼层信息，使用传统滚动模式")
            # 降级到传统滚动模式
            s._scroll_page_legacy(duration)
            return 0

        total_floors = floor_info["total"]
        start_floor = floor_info["current"]  # 记录开始楼层
        s.lg(
            f"帖子总楼层数: {total_floors}，开始楼层: {start_floor} (来源: {floor_info.get('source', 'unknown')})"
        )

        if total_floors < 10:
            s.lg(f"楼层数太少（{total_floors}），使用快速浏览")
            s._scroll_page_legacy(duration)
            return max(0, total_floors - start_floor)

        scroll_count = 0
        current_floor = start_floor
        last_floor = start_floor
        stuck_count = 0  # 楼层卡住计数

        # 开始爬楼
        while current_floor < total_floors and s.run:
            # 检查是否达到目标（深度爬楼模式下实时检查）
            if s._check_target_reached():
                s.lg(f"已达到目标，停止爬楼")
                s.run = False
                break

            # 等待阅读（2-4秒）
            wait_time = random.uniform(2, 4)
            time.sleep(wait_time)

            # 滚动页面（600-1200px）
            scroll_distance = random.randint(600, 1200)
            s.pg.run_js(f"window.scrollBy(0, {scroll_distance})")
            scroll_count += 1

            # 等待页面更新
            time.sleep(0.5)

            # 获取当前楼层
            floor_info = s.get_floor_info()
            if floor_info:
                current_floor = floor_info["current"]

                if current_floor > last_floor:
                    # 计算本次爬过的楼层数并累加到统计
                    floors_climbed = current_floor - last_floor
                    s.stats["floors"] += floors_climbed

                    s.lg(
                        f"爬楼 #{scroll_count} → 当前: {current_floor}/{total_floors} 楼 (本帖已爬 {current_floor - start_floor} 层)"
                    )
                    last_floor = current_floor
                    stuck_count = 0

                    # 实时更新进度和倒计时
                    if s.update_progress:
                        s.update_progress(s.stats)
                    s._update_countdown_display()
                else:
                    stuck_count += 1

                    # 如果楼层长时间不变，尝试更大的滚动
                    if stuck_count >= 3:
                        s.lg("楼层卡住，加大滚动距离")
                        s.pg.run_js(f"window.scrollBy(0, 1500)")
                        time.sleep(1)
                        stuck_count = 0

            # 安全检查：避免无限循环
            if scroll_count >= 200:
                s.lg("达到最大滚动次数，停止爬楼")
                break

        # 计算实际爬过的楼层数
        floors_climbed_total = current_floor - start_floor
        s.lg(
            f"爬楼完成: 滚动 {scroll_count} 次，从 {start_floor} 爬到 {current_floor}，共爬 {floors_climbed_total} 层"
        )
        return floors_climbed_total

    def _scroll_page_quick(s):
        """快速浏览模式 - 只爬3-5层就返回，用于增加浏览话题数量
        返回值: 实际爬过的楼层数（结束楼层 - 开始楼层）
        """
        floor_info = s.get_floor_info()
        if not floor_info:
            s.lg("⚠ 无法获取楼层信息，快速滚动3次")
            # 快速滚动3次，假设爬了3层
            for i in range(3):
                if not s.run:
                    break
                time.sleep(random.uniform(1, 2))
                s.pg.run_js(f"window.scrollBy(0, {random.randint(400, 800)})")
            s.stats["floors"] += 3
            if s.update_progress:
                s.update_progress(s.stats)
            s._update_countdown_display()
            return 3

        total_floors = floor_info["total"]
        start_floor = floor_info["current"]  # 记录开始楼层
        target_climb = random.randint(3, 5)  # 目标爬3-5层

        s.lg(
            f"[快速浏览] 开始楼层: {start_floor}，目标爬: {target_climb} 层 (总楼层: {total_floors})"
        )

        scroll_count = 0
        current_floor = start_floor
        last_floor = start_floor

        while (
            (current_floor - start_floor) < target_climb
            and current_floor < total_floors
            and s.run
        ):
            # 快速等待（1-2秒）
            time.sleep(random.uniform(1, 2))

            # 滚动页面
            scroll_distance = random.randint(400, 800)
            s.pg.run_js(f"window.scrollBy(0, {scroll_distance})")
            scroll_count += 1

            time.sleep(0.3)

            # 获取当前楼层
            floor_info = s.get_floor_info()
            if floor_info:
                current_floor = floor_info["current"]
                if current_floor > last_floor:
                    # 计算本次爬过的楼层数并累加
                    floors_climbed = current_floor - last_floor
                    s.stats["floors"] += floors_climbed
                    last_floor = current_floor

                    # 实时更新进度和倒计时
                    if s.update_progress:
                        s.update_progress(s.stats)
                    s._update_countdown_display()

            # 安全检查
            if scroll_count >= 10:
                break

        floors_climbed_total = current_floor - start_floor
        s.lg(
            f"[快速浏览] 完成: 从 {start_floor} 爬到 {current_floor}，共爬 {floors_climbed_total} 层"
        )
        return floors_climbed_total

    def _scroll_page_legacy(s, duration=None):
        """传统滚动模式 - 用于无法获取楼层信息的情况"""
        if duration is None:
            duration = random.uniform(8, 15)

        s.lg(f"传统滚动模式 {duration:.1f}s...")
        start = time.time()
        while time.time() - start < duration and s.run:
            dist = random.randint(150, 400)
            s.pg.run_js(f"window.scrollBy(0, {dist})")
            time.sleep(random.uniform(1.0, 3.0))

            at_bottom = s.pg.run_js("""
            return (window.innerHeight + window.scrollY) >= document.body.offsetHeight - 100;
            """)
            if at_bottom:
                s._random_delay(1, 3, "阅读完毕")
                break
        return 0

    def do_like(s, index=0):
        """点赞"""
        try:
            result = s.pg.run_js(f"""
            function clickLike(idx) {{
                const buttons = document.querySelectorAll('button.btn-toggle-reaction-like');
                if (buttons.length > idx) {{
                    const btn = buttons[idx];
                    if (!btn.classList.contains('has-like') && !btn.classList.contains('my-likes')) {{
                        btn.scrollIntoView({{behavior: 'smooth', block: 'center'}});
                        setTimeout(() => btn.click(), 300);
                        return true;
                    }}
                }}
                return false;
            }}
            return clickLike({index});
            """)

            if result:
                s._random_delay(0.8, 1.5, "点赞后")
                if index == 0:
                    s.stats["like"] += 1
                    s.lg("点赞主帖成功")
                else:
                    s.stats["like_reply"] += 1
                    s.lg(f"点赞回复 #{index} 成功")
                # 更新进度
                if s.update_progress:
                    s.update_progress(s.stats)
                return True
        except Exception as e:
            s.lg("点赞失败: " + str(e))
        return False

    def do_reply(s, content):
        """回帖。AI 模式下 content 由上层生成，必须非空；不再回退到模板。"""
        try:
            if not content:
                s.lg("回复内容为空，已跳过提交")
                return False

            s.lg("准备回复: " + content)

            # 点击回复按钮
            clicked = s.pg.run_js("""
            function clickReply() {
                const btn = document.querySelector('.topic-footer-main-buttons button.create');
                if (btn) {
                    btn.click();
                    return true;
                }
                return false;
            }
            return clickReply();
            """)

            if not clicked:
                s.lg("未找到回复按钮")
                return False

            s._random_delay(1.5, 3, "等待编辑器")

            # 输入内容 - 使用安全的方式传递内容
            payload = json.dumps(content, ensure_ascii=False)
            s.pg.run_js(f"""
            (function() {{
                const textarea = document.querySelector('#reply-control textarea, .d-editor-input');
                if (textarea) {{
                    textarea.focus();
                    textarea.value = {payload};
                    textarea.dispatchEvent(new Event('input', {{bubbles: true}}));
                }}
            }})();
            """)

            s._random_delay(0.8, 1.5, "输入内容后")

            # 提交
            submitted = s.pg.run_js("""
            function submit() {
                const btn = document.querySelector('#reply-control button.create');
                if (btn && !btn.disabled) {
                    btn.click();
                    return true;
                }
                return false;
            }
            return submit();
            """)

            if submitted:
                s._random_delay(2, 4, "回复提交后")
                s.stats["reply"] += 1
                s.lg("回复成功")
                # 更新进度
                if s.update_progress:
                    s.update_progress(s.stats)
                return True
            else:
                s.lg("提交失败")

        except Exception as e:
            s.lg("回复失败: " + str(e))
        return False

    def _extract_topic_id(s, topic):
        """从 topic 数据或当前 URL 中提取 topic_id。"""
        try:
            topic_id = int(topic.get("id") or 0)
            if topic_id > 0:
                return topic_id
        except Exception:
            pass

        current_url = ""
        try:
            current_url = s.pg.url or ""
        except Exception:
            current_url = ""

        match = re.search(r"/t/[^/]+/(\d+)", current_url)
        if match:
            try:
                return int(match.group(1))
            except Exception:
                return 0
        return 0

    def _ensure_ai_reply_manager(s):
        """懒加载 AI 回复管理器。GUI 只复用检测/生成逻辑，不使用 CLI 发布器。"""
        if s.ai_reply_manager:
            return True

        if AIReplyManager is None or TopicContent is None or Reply is None or AI_CFG is None:
            s.lg("AI 回复模块不可用，无法生成智能评论")
            return False

        if not getattr(AI_CFG, "google_api_key", ""):
            s.lg("未配置 GOOGLE_API_KEY，无法启用 AI 自动回复")
            return False

        prompt_template = getattr(AI_CFG, "ai_reply_prompt_template", "")
        required_placeholders = ("title", "content", "style_analysis", "max_length")
        missing = [p for p in required_placeholders if "{" + p + "}" not in prompt_template]
        if missing:
            s.lg(f"AI_REPLY_PROMPT_TEMPLATE 缺少占位符 {missing}，无法启用 AI 自动回复")
            return False
        # Dry-run: 用空值 .format() 一次，提前拦截未转义 {...}（如 JSON 示例写成 {"k":"v"}）导致的 KeyError
        try:
            prompt_template.format(**{p: "" for p in required_placeholders})
        except (KeyError, IndexError, ValueError) as e:
            s.lg(
                f"AI_REPLY_PROMPT_TEMPLATE 存在未转义的 {{...}}（{type(e).__name__}: {e}），"
                "请把字面量花括号写成 {{...}}，无法启用 AI 自动回复"
            )
            return False

        try:
            s.ai_reply_manager = AIReplyManager()
            # 为 AI 调用建立常驻事件循环：避免每次 asyncio.run 销毁 loop 时一并销毁 session/连接池
            if s._ai_loop is None or s._ai_loop.is_closed():
                s._ai_loop = asyncio.new_event_loop()
            s.lg(
                "AI 自动回复已启用: "
                f"每轮最多 {s.ai_reply_manager.max_replies_per_run} 次，"
                f"间隔 {s.ai_reply_manager.reply_interval_minutes} 分钟"
            )
            return True
        except Exception as e:
            s.lg(f"初始化 AI 回复失败: {e}")
            s.ai_reply_manager = None
            return False

    def _run_ai_coro(s, coro, timeout=30):
        """在常驻 loop 上运行协程，统一加超时，避免 Gemini 挂起阻塞 worker 线程。"""
        if s._ai_loop is None or s._ai_loop.is_closed():
            s._ai_loop = asyncio.new_event_loop()
        return s._ai_loop.run_until_complete(asyncio.wait_for(coro, timeout=timeout))

    def _collect_current_topic_content(s, topic):
        """从当前 GUI 页面提取帖子正文和已有回复，构造成 LinuxDo AI 管线所需结构。"""
        if TopicContent is None or Reply is None:
            return None

        payload = s.pg.run_js(
            """
        (function() {
            function getText(node) {
                return node ? (node.innerText || node.textContent || "").trim() : "";
            }

            const postNodes = Array.from(document.querySelectorAll("article.topic-post"));
            const titleNode =
                document.querySelector("#topic-title .fancy-title") ||
                document.querySelector(".fancy-title") ||
                document.querySelector("h1");

            let topicId = 0;
            const bodyTopicId = document.body ? document.body.getAttribute("data-topic-id") : "";
            const titleTopicId = titleNode ? titleNode.getAttribute("data-topic-id") : "";
            const urlMatch = location.pathname.match(/\\/t\\/[^/]+\\/(\\d+)/);

            if (bodyTopicId) {
                topicId = parseInt(bodyTopicId, 10) || 0;
            } else if (titleTopicId) {
                topicId = parseInt(titleTopicId, 10) || 0;
            } else if (urlMatch) {
                topicId = parseInt(urlMatch[1], 10) || 0;
            }

            const posts = postNodes.map((node, index) => {
                const cooked = node.querySelector(".cooked");
                const usernameNode =
                    node.querySelector(".topic-meta-data .names .username") ||
                    node.querySelector(".names .username");
                const timeNode = node.querySelector("time[datetime]");
                const userIdRaw = node.getAttribute("data-user-id") || "";

                return {
                    index,
                    user_id: parseInt(userIdRaw, 10) || 0,
                    username: getText(usernameNode).replace(/^@/, ""),
                    content: getText(cooked),
                    created_at: timeNode ? (timeNode.getAttribute("datetime") || "") : ""
                };
            }).filter(post => post.content);

            return {
                topic_id: topicId,
                title: getText(titleNode),
                posts
            };
        })();
        """
        )

        if not payload:
            s.lg("无法从当前页面提取帖子内容")
            return None

        # P1-A: payload 类型守卫，防止 CF 挑战/异常返回时 AttributeError
        if not isinstance(payload, dict):
            s.lg(f"提取帖子内容失败：JS 返回非对象（{type(payload).__name__}）")
            return None

        posts = payload.get("posts") or []
        if not posts:
            s.lg("当前页面未找到可分析的帖子内容")
            return None

        topic_id = int(payload.get("topic_id") or 0) or s._extract_topic_id(topic)
        title = (payload.get("title") or topic.get("title") or "").strip()
        main_post = posts[0]
        main_author_id = int(main_post.get("user_id") or 0)
        replies = [
            Reply(
                user_id=int(item.get("user_id") or 0),
                username=(item.get("username") or "").strip(),
                content=(item.get("content") or "").strip(),
                created_at=(item.get("created_at") or "").strip(),
            )
            for item in posts[1:]
            if (item.get("content") or "").strip()
        ]

        topic_content = TopicContent(
            topic_id=topic_id,
            title=title,
            content=(main_post.get("content") or "").strip(),
            replies=replies,
            reply_count=len(replies),
        )
        return topic_content, main_author_id

    def _generate_ai_reply_content(s, topic):
        """使用 LinuxDo AI 回复链路生成评论内容，但保留 GUI 的页面发布方式。

        统一走 AIReplyManager.generate_reply_for_content() 公共 facade：
        限流/抽奖检测/作者过滤/内容校验/计数/时间戳全部由 manager 内部处理，
        GUI 不再访问私有成员，避免后续 drift。
        """
        if not s._ensure_ai_reply_manager():
            return None

        manager = s.ai_reply_manager
        topic_id = s._extract_topic_id(topic)

        collected = s._collect_current_topic_content(topic)
        if not collected:
            return None
        topic_content, main_author_id = collected

        if not topic_content.topic_id:
            topic_content.topic_id = topic_id

        # main_author_id 取自 posts[0].user_id（已在 _collect 中从同一轮 JS 取得），
        # 避免二次 run_js 与 DOM 变动风险
        main_author_id = int(main_author_id or 0)

        try:
            skipped, reason, reply_text = s._run_ai_coro(
                manager.generate_reply_for_content(topic_content, main_author_id=main_author_id),
                timeout=30,
            )
        except asyncio.TimeoutError:
            s.lg("AI 生成评论超时（>30s），已跳过")
            return None
        except Exception as e:
            s.lg(f"AI 生成评论失败: {e}")
            return None

        if skipped:
            s.lg(f"跳过 AI 评论: {reason}")
            return None

        s.lg(f"AI 生成评论: {reply_text[:80]}")
        return reply_text

    def browse_topic(s, topic):
        """浏览帖子"""
        url = (
            s.cfg["base"] + topic["url"]
            if topic["url"].startswith("/")
            else topic["url"]
        )
        title = topic["title"]

        s.lg("浏览: " + title)
        try:
            if not s._safe_get(url, reason="帖子加载", retries=2, strict_challenge_check=True):
                s.lg("帖子加载失败或被验证页阻断")
                return False
            s.stats["topic"] += 1

            # 更新进度
            if s.update_progress:
                s.update_progress(s.stats)

            # 更新倒计时
            s._update_countdown_display()

            # 爬楼阅读（scroll_page内部会实时更新stats["floors"]和进度）
            s.scroll_page()

            s._random_delay(1, 2, "阅读后")

            # 获取点赞按钮数量
            btn_count = (
                s.pg.run_js("""
            return document.querySelectorAll('button.btn-toggle-reaction-like').length;
            """)
                or 0
            )

            s.lg(f"找到 {btn_count} 个点赞按钮")

            # 随机点赞主帖（检查开关）
            if s.enable_like and btn_count > 0 and random.random() < s.cfg["like_rate"]:
                s.do_like(0)
                if s.enable_wait:
                    s._random_delay(s.cfg["wait_min"], s.cfg["wait_max"], "点赞后休息")

            # 随机点赞回复（检查开关）
            if s.enable_like and btn_count > 1:
                for i in range(1, min(btn_count, 5)):
                    if random.random() < s.cfg["like_reply_rate"]:
                        s.do_like(i)
                        if s.enable_wait:
                            s._random_delay(
                                s.cfg["wait_min"], s.cfg["wait_max"], "点赞回复后"
                            )

            # AI 回帖（复用 GUI 页面提交流程，不再使用随机模板）
            if s.enable_reply and random.random() < s.cfg["reply_rate"]:
                mode = _current_ai_reply_mode()
                if mode == "off":
                    s.lg("AI 回帖已关闭（settings.ai_reply.mode=off）")
                else:
                    if s.enable_wait:
                        s._random_delay(s.cfg["wait_min"], s.cfg["wait_max"], "准备回帖")
                    reply_content = s._generate_ai_reply_content(topic)
                    if reply_content:
                        # 记账已在 generate_reply_for_content 内部完成（
                        # 限流计数 + last reply timestamp）。发布与否
                        # 只看 settings.ai_reply.mode，不再引用老的
                        # AI_REPLY_PREVIEW_ONLY，避免语义分裂。
                        #
                        # D0c 注意：dry_run 分支不持久化草稿。GUI 浏览路径
                        # 拿不到 posts.id（它没走 scraper→storage 的摄入
                        # 流水线），因此无法写 ai_reply_decision='drafted'。
                        # 「AI 草稿」tab 的数据由 CLI pipeline 的
                        # _process_single_post 填入；GUI 预览是一次性日志。
                        if mode == "live":
                            s.do_reply(reply_content)
                        else:  # dry_run
                            s.lg(
                                f"[一次性预览 dry_run，未落库] AI 评论内容: {reply_content}"
                            )

            return True
        except Exception as e:
            s.lg("浏览失败: " + str(e))
            return False

    def _update_countdown_display(s):
        """更新倒计时显示"""
        if not s.update_countdown or not s.start_time:
            return

        elapsed_time = time.time() - s.start_time
        elapsed_minutes = int(elapsed_time / 60)
        elapsed_seconds = int(elapsed_time % 60)

        # 根据浏览模式计算已读数
        if s.browse_mode == "quick":
            # 快速浏览模式：只计算主题数
            total_read = s.stats.get("topic", 0)
            read_desc = f"主题{total_read}"
        else:
            # 深度爬楼模式：计算主题+楼层
            topics = s.stats.get("topic", 0)
            floors = s.stats.get("floors", 0)
            total_read = topics + floors
            read_desc = f"帖{topics}+楼{floors}"

        if s.mode == "topics":
            remaining = s.target_value - total_read
            text = f"剩余: {remaining} | 已读: {total_read} ({read_desc}) | 用时: {elapsed_minutes}:{elapsed_seconds:02d}"
        elif s.mode == "time":
            elapsed_secs = elapsed_time
            remaining_secs = s.target_value * 60 - elapsed_secs
            if remaining_secs > 0:
                remaining_mins = int(remaining_secs / 60)
                remaining_s = int(remaining_secs % 60)
                text = f"剩余: {remaining_mins}:{remaining_s:02d} | 已读: {total_read} ({read_desc})"
            else:
                text = f"已超时 | 已读: {total_read} ({read_desc})"
        else:  # endless
            text = f"用时: {elapsed_minutes}:{elapsed_seconds:02d} | 已读: {total_read} ({read_desc})"

        s.update_countdown(text)

    def _check_target_reached(s):
        """检查是否达到目标，返回True表示应该停止"""
        if s.mode == "topics":
            if s.browse_mode == "quick":
                # 快速浏览模式：只计算主题数
                return s.stats.get("topic", 0) >= s.target_value
            else:
                # 深度爬楼模式：计算主题+楼层
                total_read = s.stats.get("topic", 0) + s.stats.get("floors", 0)
                return total_read >= s.target_value
        elif s.mode == "time":
            if s.start_time:
                elapsed_minutes = (time.time() - s.start_time) / 60
                return elapsed_minutes >= s.target_value
        return False

    def browse_cat(s, cat):
        """浏览板块"""
        # 先检查是否已达到目标
        if s._check_target_reached():
            return 0

        topics = s.get_topics(cat)
        s.lg(f"找到 {len(topics)} 个帖子")

        if not topics:
            return 0

        fresh_topics = []
        for topic in topics:
            normalized_url = s._normalize_topic_url(topic.get("url", ""))
            if normalized_url and normalized_url not in s.visited_topic_urls:
                fresh_topics.append(topic)

        if not fresh_topics:
            s.lg("该板块暂无新的未访问帖子")
            return 0

        # 随机选择几个帖子
        max_per_category = max(1, int(s.cfg.get("max_topics_per_category", 5)))
        precheck_limit = max(1, int(s.cfg.get("precheck_limit", 8)))
        candidate_pool = fresh_topics[: min(len(fresh_topics), max(max_per_category, precheck_limit))]
        count = min(random.randint(1, max_per_category), len(candidate_pool))
        selected = random.sample(candidate_pool, count)

        browsed = 0
        for topic in selected:
            if not s.run:
                break

            # 检查是否已达到目标
            if s._check_target_reached():
                s.run = False
                break

            normalized_url = s._normalize_topic_url(topic.get("url", ""))
            if normalized_url:
                s.visited_topic_urls.add(normalized_url)

            if s.browse_topic(topic):
                browsed += 1

            # 再次检查是否已达到目标
            if s._check_target_reached():
                s.run = False
                break

            # 防风控：帖子之间随机等待（检查开关）
            if s.run and s.enable_wait:
                s._random_delay(s.cfg["wait_min"], s.cfg["wait_max"], "切换帖子")

        return browsed

    def run_session(s):
        s.run = True
        s.stats = {"topic": 0, "like": 0, "reply": 0, "like_reply": 0, "floors": 0}
        s.start_time = time.time()  # 记录开始时间
        s.visited_topic_urls = set()

        if not s.start():
            return

        login_success = False

        try:
            if not s.check_login(wait_for_login=True, max_wait=300, check_interval=5):
                s.lg("登录检查失败或超时，任务终止")
                return

            login_success = True

            # 获取等级信息
            s.get_level_info()

            # 获取启用的板块
            enabled = [c for c in s.cats if c.get("e", True)]
            random.shuffle(enabled)

            # 显示运行模式
            if s.mode == "topics":
                s.lg("=" * 30)
                s.lg(f"运行模式: 帖子数量限制 (目标: {s.target_value} 个帖子)")
                s.lg("=" * 30)
            elif s.mode == "time":
                s.lg("=" * 30)
                s.lg(f"运行模式: 时间限制 (目标: {s.target_value} 分钟)")
                s.lg("=" * 30)
            else:
                s.lg("=" * 30)
                s.lg("运行模式: 无尽模式 (手动停止)")
                s.lg("=" * 30)

            # 显示功能开关状态
            features = []
            if s.enable_like:
                features.append("自动点赞")
            if s.enable_reply:
                features.append("AI 自动回复")
            if s.enable_wait:
                features.append("等待延迟")
            s.lg(f"启用功能: {', '.join(features) if features else '仅浏览'}")

            s.lg(f"开始浏览 {len(enabled)} 个板块")
            s.lg("=" * 30)

            # 无尽循环板块
            while s.run:
                for cat in enabled:
                    if not s.run:
                        break

                    # 检查是否达到目标
                    if s._check_target_reached():
                        if s.browse_mode == "quick":
                            s.lg(
                                f"已达到目标主题数: {s.stats.get('topic', 0)}/{s.target_value}"
                            )
                        else:
                            total_read = s.stats.get("topic", 0) + s.stats.get(
                                "floors", 0
                            )
                            s.lg(
                                f"已达到目标已读数: {total_read}/{s.target_value} (帖子{s.stats['topic']}+爬楼{s.stats.get('floors', 0)})"
                            )
                        s.run = False
                        break

                    s.browse_cat(cat)

                    # 再次检查是否达到目标（browse_cat后可能已达到）
                    if s._check_target_reached():
                        if s.browse_mode == "quick":
                            s.lg(
                                f"已达到目标主题数: {s.stats.get('topic', 0)}/{s.target_value}"
                            )
                        else:
                            total_read = s.stats.get("topic", 0) + s.stats.get(
                                "floors", 0
                            )
                            s.lg(
                                f"已达到目标已读数: {total_read}/{s.target_value} (帖子{s.stats['topic']}+爬楼{s.stats.get('floors', 0)})"
                            )
                        s.run = False
                        break

                    # 显示进度
                    if s.browse_mode == "quick":
                        if s.mode == "topics":
                            remaining = s.target_value - s.stats.get("topic", 0)
                            s.lg(
                                f"📊 进度: {s.stats.get('topic', 0)}/{s.target_value} 主题 (剩余 {remaining})"
                            )
                    else:
                        total_read = s.stats.get("topic", 0) + s.stats.get("floors", 0)
                        if s.mode == "topics":
                            remaining = s.target_value - total_read
                            s.lg(
                                f"📊 进度: {total_read}/{s.target_value} (帖子{s.stats['topic']}+爬楼{s.stats.get('floors', 0)}) 剩余 {remaining}"
                            )

                    if s.mode == "time":
                        elapsed_minutes = (time.time() - s.start_time) / 60
                        remaining_minutes = s.target_value - elapsed_minutes
                        s.lg(
                            f"⏱ 进度: {int(elapsed_minutes)}/{s.target_value} 分钟 (剩余 {int(remaining_minutes)} 分钟)"
                        )

                    # 板块之间随机等待（检查开关）
                    if s.enable_wait and s.run:
                        s._random_delay(
                            s.cfg["wait_min"] + 1, s.cfg["wait_max"] + 2, "切换板块"
                        )

                # 如果不是无尽模式或已达到目标，退出循环
                if s.mode != "endless" or not s.run:
                    break

                # 无尽模式：重新打乱板块顺序
                if s.run:
                    random.shuffle(enabled)
                    s.lg("=" * 30)
                    s.lg("继续下一轮浏览...")
                    s.lg("=" * 30)

            # 计算耗时
            elapsed_time = time.time() - s.start_time
            elapsed_minutes = int(elapsed_time / 60)
            elapsed_seconds = int(elapsed_time % 60)

            # 计算已读总数
            total_read = s.stats.get("topic", 0) + s.stats.get("floors", 0)

            s.lg("=" * 30)
            s.lg("完成!")
            s.lg(f"浏览帖子: {s.stats['topic']}")
            s.lg(f"爬楼总数: {s.stats.get('floors', 0)} 楼")
            s.lg(f"已读总计: {total_read} (帖子+爬楼)")
            s.lg(f"点赞主帖: {s.stats['like']}")
            s.lg(f"点赞回复: {s.stats['like_reply']}")
            s.lg(f"回帖数量: {s.stats['reply']}")
            s.lg(f"耗时: {elapsed_minutes} 分 {elapsed_seconds} 秒")
            s.lg("=" * 30)

            # 重新获取等级信息以验证效果（在关闭浏览器前）
            if s.pg:
                s.lg("")
                s.lg("=" * 30)
                s.lg("重新获取等级信息验证效果...")
                final_info = s.get_level_info(is_final=True)

                # 显示真实进度变化
                if final_info and s.initial_level_info:
                    s.lg("")
                    s.lg("📊 真实进度变化（基于站点数据）:")
                    s.lg("-" * 30)
                    initial_reqs = {
                        r["name"]: r
                        for r in s.initial_level_info.get("requirements", [])
                    }
                    final_reqs = {
                        r["name"]: r for r in final_info.get("requirements", [])
                    }

                    for name, final_req in final_reqs.items():
                        if name in initial_reqs:
                            try:
                                initial_val = int(
                                    initial_reqs[name]["current"].replace(",", "")
                                )
                                final_val = int(final_req["current"].replace(",", ""))
                                change = final_val - initial_val
                                change_str = (
                                    f"+{change}" if change >= 0 else str(change)
                                )
                                s.lg(
                                    f"  {name}: {initial_val} → {final_val} ({change_str})"
                                )
                            except:
                                s.lg(
                                    f"  {name}: {initial_reqs[name]['current']} → {final_req['current']}"
                                )
                    s.lg("-" * 30)

                s.lg("=" * 30)

        finally:
            s.run = False
            # 只有登录成功后才关闭浏览器，否则保留让用户查看
            if login_success:
                s.close()


class GUI:
    def __init__(s):
        s.rt = tk.Tk()
        s.rt.title(f"Linux.do 刷帖助手 v{VERSION}")
        s.rt.geometry("700x950")
        s.rt.minsize(650, 850)  # 设置最小窗口大小
        s.rt.configure(bg="#1a1a2e")

        # 设置窗口图标
        try:
            icon_path = get_icon_path()
            if os.path.exists(icon_path):
                s.rt.iconbitmap(icon_path)
        except:
            pass

        # 不使用overrideredirect，保留系统标题栏以支持窗口拉伸
        # s.rt.overrideredirect(True)  # 移除默认标题栏

        s.cats = [c.copy() for c in CATS]
        s.cfg = CFG.copy()
        s.bot = None
        s.th = None
        s.req_labels = {}  # 升级要求标签
        s.initial_requirements = []  # 初始升级要求

        # 窗口拖动相关（保留以备后用）
        s._drag_x = 0
        s._drag_y = 0

        # 托盘相关
        s.tray_icon = None
        s.tray_thread = None
        s._running_status = "就绪"

        s._ui()

        # 窗口居中
        s._center_window()

        # 初始化托盘
        if TRAY_SUPPORT:
            s._init_tray()

        # 窗口关闭时的处理
        s.rt.protocol("WM_DELETE_WINDOW", s._on_close_window)

        # 启动后检查更新（延迟执行，避免阻塞UI）
        s.rt.after(1000, s._check_update)

    def _check_update(s):
        """检查版本更新"""

        def check():
            try:
                # 获取 GitHub Releases 最新版本
                url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
                req = urllib.request.Request(
                    url, headers={"User-Agent": "LinuxDoHelper"}
                )
                with urllib.request.urlopen(req, timeout=10) as response:
                    data = json.loads(response.read().decode("utf-8"))
                    latest_version = data.get("tag_name", "").lstrip("v")
                    release_url = data.get("html_url", "")

                    # 比较版本号
                    if (
                        latest_version
                        and s._compare_versions(latest_version, VERSION) > 0
                    ):
                        # 有新版本，在主线程显示提示
                        s.rt.after(
                            0,
                            lambda: s._show_update_dialog(latest_version, release_url),
                        )
            except Exception as e:
                # 网络错误等，静默忽略
                pass

        # 在后台线程执行检查
        threading.Thread(target=check, daemon=True).start()

    def _compare_versions(s, v1, v2):
        """比较版本号，返回 1 表示 v1 > v2，-1 表示 v1 < v2，0 表示相等"""
        try:
            parts1 = [int(x) for x in v1.split(".")]
            parts2 = [int(x) for x in v2.split(".")]

            # 补齐长度
            while len(parts1) < len(parts2):
                parts1.append(0)
            while len(parts2) < len(parts1):
                parts2.append(0)

            for p1, p2 in zip(parts1, parts2):
                if p1 > p2:
                    return 1
                elif p1 < p2:
                    return -1
            return 0
        except:
            return 0

    def _show_update_dialog(s, latest_version, release_url):
        """显示更新提示对话框"""
        result = messagebox.askyesno(
            "发现新版本",
            f"🎉 发现新版本 v{latest_version}\n\n"
            f"当前版本: v{VERSION}\n"
            f"最新版本: v{latest_version}\n\n"
            "是否打开下载页面？",
            icon="info",
        )
        if result and release_url:
            import webbrowser

            webbrowser.open(release_url)

    def _init_tray(s):
        """初始化系统托盘"""
        if not TRAY_SUPPORT:
            return

        def create_menu():
            return pystray.Menu(
                pystray.MenuItem("显示窗口", s._show_window, default=True),
                pystray.MenuItem("开始运行", s._tray_start),
                pystray.MenuItem("停止运行", s._tray_stop),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("退出", s._tray_quit),
            )

        # 创建托盘图标
        s.tray_icon = pystray.Icon(
            "LinuxDoHelper",
            create_tray_image("#0f3460"),
            "Linux.do 刷帖助手 - 就绪",
            create_menu(),
        )

        # 在后台线程运行托盘
        s.tray_thread = threading.Thread(target=s.tray_icon.run, daemon=True)
        s.tray_thread.start()

    def _update_tray_status(s, status, stats=None):
        """更新托盘状态"""
        if not TRAY_SUPPORT or not s.tray_icon:
            return

        s._running_status = status

        # 根据状态设置不同颜色
        if status == "运行中":
            color = "#00ff88"  # 绿色
        elif status == "已停止" or status == "已完成":
            color = "#ffaa00"  # 橙色
        else:
            color = "#0f3460"  # 默认蓝色

        # 更新图标
        s.tray_icon.icon = create_tray_image(color)

        # 更新提示文字
        tooltip = f"Linux.do 刷帖助手 v{VERSION} - {status}\n"

        if s.bot and s.bot.start_time:
            # 计算用时
            elapsed_time = time.time() - s.bot.start_time
            elapsed_minutes = int(elapsed_time / 60)
            elapsed_seconds = int(elapsed_time % 60)

            # 计算已读总数
            total_read = s.bot.stats.get("topic", 0) + s.bot.stats.get("floors", 0)

            # 显示模式
            if s.bot.mode == "topics":
                remaining = s.bot.target_value - total_read
                tooltip += f"模式: 已读限制 (剩余 {remaining}/{s.bot.target_value})\n"
            elif s.bot.mode == "time":
                elapsed_mins = elapsed_time / 60
                remaining_mins = s.bot.target_value - elapsed_mins
                tooltip += f"模式: 时间限制 (剩余 {int(remaining_mins)}/{s.bot.target_value}分钟)\n"
            else:
                tooltip += f"模式: 无尽模式\n"

            # 显示浏览模式
            if s.bot.browse_mode == "quick":
                tooltip += f"浏览: 快速模式\n"
            else:
                tooltip += f"浏览: 深度爬楼\n"

            tooltip += f"用时: {elapsed_minutes}:{elapsed_seconds:02d}\n"

        if stats:
            total_read = stats.get("topic", 0) + stats.get("floors", 0)
            tooltip += f"已读: {total_read} (帖{stats.get('topic', 0)}+楼{stats.get('floors', 0)}) | "
            tooltip += f"点赞: {stats.get('like', 0) + stats.get('like_reply', 0)} | "
            tooltip += f"回复: {stats.get('reply', 0)}"

        s.tray_icon.title = tooltip

    def _show_window(s, icon=None, item=None):
        """显示窗口"""
        s.rt.after(0, s._do_show_window)

    def _do_show_window(s):
        """在主线程中显示窗口"""
        s.rt.deiconify()
        s.rt.lift()
        s.rt.focus_force()

    def _tray_start(s, icon=None, item=None):
        """从托盘启动"""
        s.rt.after(0, s._start)

    def _tray_stop(s, icon=None, item=None):
        """从托盘停止"""
        s.rt.after(0, s._stop)

    def _tray_quit(s, icon=None, item=None):
        """从托盘退出"""
        if s.tray_icon:
            s.tray_icon.stop()
        s.rt.after(0, s._close)

    def _on_close_window(s):
        """窗口关闭按钮处理 - 最小化到托盘"""
        if TRAY_SUPPORT and s.tray_icon:
            s.rt.withdraw()  # 隐藏窗口
        else:
            s._close()

    def _center_window(s):
        """窗口居中显示"""
        s.rt.update_idletasks()
        w = s.rt.winfo_width()
        h = s.rt.winfo_height()
        sw = s.rt.winfo_screenwidth()
        sh = s.rt.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        s.rt.geometry(f"{w}x{h}+{x}+{y}")

    def _start_drag(s, event):
        """开始拖动窗口"""
        s._drag_x = event.x
        s._drag_y = event.y

    def _do_drag(s, event):
        """拖动窗口"""
        x = s.rt.winfo_x() + event.x - s._drag_x
        y = s.rt.winfo_y() + event.y - s._drag_y
        s.rt.geometry(f"+{x}+{y}")

    def _minimize(s):
        """最小化窗口"""
        if TRAY_SUPPORT and s.tray_icon:
            s.rt.withdraw()  # 最小化到托盘
        else:
            s.rt.iconify()

    def _on_restore(s, event):
        """恢复窗口"""
        pass  # 不再需要overrideredirect

    def _close(s):
        """关闭窗口"""
        if s.bot:
            s.bot.stop()
        if s.tray_icon:
            try:
                s.tray_icon.stop()
            except:
                pass
        # D0d: C2 草稿 tab 创建的 AIReplyManager 持有 api_client /
        # topic_content_fetcher / reply_publisher —— 必须释放，否则每次
        # 打开 GUI 都会泄漏一组后台会话。
        if getattr(s, "_preview_manager", None) is not None:
            try:
                s._preview_manager.close()
            except Exception:
                pass
            s._preview_manager = None
        s.rt.destroy()

    def _ui(s):
        # 状态变量（放在顶部，供其他地方使用）
        s.status = tk.StringVar(value="就绪")

        # 内容区域（Notebook：主面板 + AI 草稿 tab — C2）
        style = ttk.Style()
        try:
            style.theme_use("default")
        except tk.TclError:
            pass
        style.configure("TNotebook", background="#1a1a2e", borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background="#16213e",
            foreground="#eaeaea",
            padding=[12, 5],
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", "#0f3460")],
            foreground=[("selected", "#00d9ff")],
        )
        notebook = ttk.Notebook(s.rt)
        notebook.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
        s.notebook = notebook

        main_tab = tk.Frame(notebook, bg="#1a1a2e")
        notebook.add(main_tab, text="主面板")
        content = main_tab

        # 用户信息栏
        info_frame = tk.LabelFrame(
            content,
            text=" 用户信息 ",
            bg="#1a1a2e",
            fg="#00d9ff",
            font=(FONT_FAMILY, 10, "bold"),
        )
        info_frame.pack(fill=tk.X, padx=15, pady=5)

        info_inner = tk.Frame(info_frame, bg="#1a1a2e")
        info_inner.pack(fill=tk.X, padx=10, pady=5)

        s.user_label = tk.StringVar(value="用户: 未登录")
        s.level_label = tk.StringVar(value="等级: -")
        s.next_level_label = tk.StringVar(value="下一级: -")

        tk.Label(
            info_inner,
            textvariable=s.user_label,
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(FONT_FAMILY, 10),
        ).pack(side=tk.LEFT, padx=10)
        tk.Label(
            info_inner,
            textvariable=s.level_label,
            bg="#1a1a2e",
            fg="#00ff88",
            font=(FONT_FAMILY, 10, "bold"),
        ).pack(side=tk.LEFT, padx=10)
        tk.Label(
            info_inner,
            textvariable=s.next_level_label,
            bg="#1a1a2e",
            fg="#ffaa00",
            font=(FONT_FAMILY, 10),
        ).pack(side=tk.LEFT, padx=10)

        # 升级进度面板（使用固定高度的Canvas实现滚动）
        progress_frame = tk.LabelFrame(
            content,
            text=" 升级进度追踪 ",
            bg="#1a1a2e",
            fg="#00d9ff",
            font=(FONT_FAMILY, 10, "bold"),
        )
        progress_frame.pack(fill=tk.X, padx=15, pady=5)

        # 创建Canvas和滚动条
        s.progress_canvas = tk.Canvas(
            progress_frame, bg="#1a1a2e", height=200, highlightthickness=0
        )
        s.progress_scrollbar = ttk.Scrollbar(
            progress_frame, orient="vertical", command=s.progress_canvas.yview
        )
        s.progress_inner = tk.Frame(s.progress_canvas, bg="#1a1a2e")

        s.progress_inner.bind(
            "<Configure>",
            lambda e: s.progress_canvas.configure(
                scrollregion=s.progress_canvas.bbox("all")
            ),
        )

        s.progress_canvas.create_window((0, 0), window=s.progress_inner, anchor="nw")
        s.progress_canvas.configure(yscrollcommand=s.progress_scrollbar.set)

        s.progress_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        s.progress_scrollbar.pack(side=tk.RIGHT, fill=tk.Y, pady=5)

        # 运行模式选择
        mode_frame = tk.LabelFrame(
            content,
            text=" 运行模式 ",
            bg="#1a1a2e",
            fg="#00d9ff",
            font=(FONT_FAMILY, 10, "bold"),
        )
        mode_frame.pack(fill=tk.X, padx=15, pady=5)

        mode_inner = tk.Frame(mode_frame, bg="#1a1a2e")
        mode_inner.pack(fill=tk.X, padx=10, pady=8)

        s.mode_var = tk.StringVar(value="endless")

        # 无尽模式
        tk.Radiobutton(
            mode_inner,
            text="无尽模式",
            variable=s.mode_var,
            value="endless",
            bg="#1a1a2e",
            fg="#eaeaea",
            selectcolor="#16213e",
            activebackground="#1a1a2e",
            activeforeground="#00d9ff",
            font=(FONT_FAMILY, 9),
        ).pack(side=tk.LEFT, padx=10)

        # 帖子数量模式
        tk.Radiobutton(
            mode_inner,
            text="帖子数量:",
            variable=s.mode_var,
            value="topics",
            bg="#1a1a2e",
            fg="#eaeaea",
            selectcolor="#16213e",
            activebackground="#1a1a2e",
            activeforeground="#00d9ff",
            font=(FONT_FAMILY, 9),
        ).pack(side=tk.LEFT, padx=10)

        s.topics_var = tk.StringVar(value="50")
        tk.Entry(
            mode_inner,
            textvariable=s.topics_var,
            width=8,
            bg="#16213e",
            fg="#eaeaea",
            insertbackground="#eaeaea",
        ).pack(side=tk.LEFT, padx=2)
        tk.Label(
            mode_inner,
            text="个",
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(FONT_FAMILY, 9),
        ).pack(side=tk.LEFT)

        # 时间限制模式
        tk.Radiobutton(
            mode_inner,
            text="时间限制:",
            variable=s.mode_var,
            value="time",
            bg="#1a1a2e",
            fg="#eaeaea",
            selectcolor="#16213e",
            activebackground="#1a1a2e",
            activeforeground="#00d9ff",
            font=(FONT_FAMILY, 9),
        ).pack(side=tk.LEFT, padx=10)

        s.time_var = tk.StringVar(value="30")
        tk.Entry(
            mode_inner,
            textvariable=s.time_var,
            width=8,
            bg="#16213e",
            fg="#eaeaea",
            insertbackground="#eaeaea",
        ).pack(side=tk.LEFT, padx=2)
        tk.Label(
            mode_inner,
            text="分钟",
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(FONT_FAMILY, 9),
        ).pack(side=tk.LEFT)

        # 浏览模式选择（第二行）
        browse_mode_inner = tk.Frame(mode_frame, bg="#1a1a2e")
        browse_mode_inner.pack(fill=tk.X, padx=10, pady=(0, 8))

        tk.Label(
            browse_mode_inner,
            text="浏览模式:",
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(FONT_FAMILY, 9),
        ).pack(side=tk.LEFT, padx=(0, 10))

        s.browse_mode_var = tk.StringVar(value="deep")

        tk.Radiobutton(
            browse_mode_inner,
            text="深度爬楼（完整阅读）",
            variable=s.browse_mode_var,
            value="deep",
            bg="#1a1a2e",
            fg="#eaeaea",
            selectcolor="#16213e",
            activebackground="#1a1a2e",
            activeforeground="#00d9ff",
            font=(FONT_FAMILY, 9),
        ).pack(side=tk.LEFT, padx=5)

        tk.Radiobutton(
            browse_mode_inner,
            text="快速浏览（3-5层换帖）",
            variable=s.browse_mode_var,
            value="quick",
            bg="#1a1a2e",
            fg="#eaeaea",
            selectcolor="#16213e",
            activebackground="#1a1a2e",
            activeforeground="#00d9ff",
            font=(FONT_FAMILY, 9),
        ).pack(side=tk.LEFT, padx=5)

        tk.Label(
            browse_mode_inner,
            text="(快速模式增加浏览话题数)",
            bg="#1a1a2e",
            fg="#888888",
            font=(FONT_FAMILY, 8),
        ).pack(side=tk.LEFT, padx=5)

        # 控制栏
        ctrl = tk.Frame(content, bg="#1a1a2e", pady=5)
        ctrl.pack(fill=tk.X, padx=15)
        tk.Label(ctrl, text="代理:", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)
        s.proxy_var = tk.StringVar(value=s.cfg["proxy"])
        tk.Entry(
            ctrl,
            textvariable=s.proxy_var,
            width=18,
            bg="#16213e",
            fg="#eaeaea",
            insertbackground="#eaeaea",
        ).pack(side=tk.LEFT, padx=5)

        s.start_btn = tk.Button(
            ctrl,
            text="开始",
            command=s._start,
            width=10,
            bg="#0f3460",
            fg="white",
            font=(FONT_FAMILY, 10, "bold"),
        )
        s.start_btn.pack(side=tk.LEFT, padx=10)
        s.stop_btn = tk.Button(
            ctrl,
            text="停止",
            command=s._stop,
            width=8,
            bg="#e94560",
            fg="white",
            state=tk.DISABLED,
        )
        s.stop_btn.pack(side=tk.LEFT)

        # 倒计时/倒计数显示
        s.countdown_var = tk.StringVar(value="")
        s.countdown_label = tk.Label(
            ctrl,
            textvariable=s.countdown_var,
            bg="#1a1a2e",
            fg="#00d9ff",
            font=(FONT_FAMILY, 10, "bold"),
        )
        s.countdown_label.pack(side=tk.LEFT, padx=15)

        # 主区域
        main = tk.Frame(content, bg="#1a1a2e")
        main.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)

        # 左侧 - 板块选择
        left = tk.LabelFrame(
            main,
            text=" 板块选择 ",
            bg="#1a1a2e",
            fg="#00d9ff",
            font=(FONT_FAMILY, 10, "bold"),
        )
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))

        s.cat_vars = {}
        for cat in s.cats:
            var = tk.BooleanVar(value=cat.get("e", True))
            s.cat_vars[cat["n"]] = var
            cb = tk.Checkbutton(
                left,
                text=cat["n"],
                variable=var,
                bg="#1a1a2e",
                fg="#eaeaea",
                selectcolor="#0f3460",
                activebackground="#1a1a2e",
                command=lambda n=cat["n"], v=var: s._toggle_cat(n, v),
            )
            cb.pack(anchor=tk.W, pady=1)

        # 右侧
        right = tk.Frame(main, bg="#1a1a2e")
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # 日志区域
        tk.Label(
            right,
            text="运行日志",
            bg="#1a1a2e",
            fg="#00d9ff",
            font=(FONT_FAMILY, 10, "bold"),
        ).pack(anchor=tk.W)
        s.log = scrolledtext.ScrolledText(
            right,
            height=14,
            bg="#16213e",
            fg="#eaeaea",
            font=(FONT_MONO, 9),
            insertbackground="#eaeaea",
        )
        s.log.pack(fill=tk.BOTH, expand=True, pady=5)
        s.log.config(state=tk.DISABLED)

        # 参数设置
        param = tk.Frame(right, bg="#1a1a2e")
        param.pack(fill=tk.X, pady=5)

        # 第一行：点赞率和 AI 回复触发率
        param_row1 = tk.Frame(param, bg="#1a1a2e")
        param_row1.pack(fill=tk.X, pady=2)

        # 自动点赞开关（默认关闭）
        s.enable_like_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            param_row1,
            text="自动点赞",
            variable=s.enable_like_var,
            bg="#1a1a2e",
            fg="#eaeaea",
            selectcolor="#0f3460",
            activebackground="#1a1a2e",
        ).pack(side=tk.LEFT, padx=(0, 5))

        tk.Label(param_row1, text="点赞率:", bg="#1a1a2e", fg="#eaeaea").pack(
            side=tk.LEFT
        )
        s.like_var = tk.StringVar(value="30")
        tk.Entry(
            param_row1, textvariable=s.like_var, width=4, bg="#16213e", fg="#eaeaea"
        ).pack(side=tk.LEFT)
        tk.Label(param_row1, text="%", bg="#1a1a2e", fg="#eaeaea").pack(
            side=tk.LEFT, padx=(0, 15)
        )

        # AI 自动回复开关（默认关闭）
        s.enable_reply_var = tk.BooleanVar(value=False)
        s.reply_checkbox = tk.Checkbutton(
            param_row1,
            text="AI自动回复",
            variable=s.enable_reply_var,
            bg="#1a1a2e",
            fg="#eaeaea",
            selectcolor="#0f3460",
            activebackground="#1a1a2e",
            command=s._on_reply_toggle,
        )
        s.reply_checkbox.pack(side=tk.LEFT, padx=(0, 5))

        tk.Label(param_row1, text="触发率:", bg="#1a1a2e", fg="#eaeaea").pack(
            side=tk.LEFT
        )
        s.reply_var = tk.StringVar(value="5")
        tk.Entry(
            param_row1, textvariable=s.reply_var, width=4, bg="#16213e", fg="#eaeaea"
        ).pack(side=tk.LEFT)
        tk.Label(param_row1, text="%", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)

        # 第二行：等待时间
        param_row2 = tk.Frame(param, bg="#1a1a2e")
        param_row2.pack(fill=tk.X, pady=2)

        # 等待时间开关
        s.enable_wait_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            param_row2,
            text="启用等待",
            variable=s.enable_wait_var,
            bg="#1a1a2e",
            fg="#eaeaea",
            selectcolor="#0f3460",
            activebackground="#1a1a2e",
        ).pack(side=tk.LEFT, padx=(0, 5))

        tk.Label(param_row2, text="等待:", bg="#1a1a2e", fg="#eaeaea").pack(
            side=tk.LEFT
        )
        s.wait_var = tk.StringVar(value="1-3")
        tk.Entry(
            param_row2, textvariable=s.wait_var, width=6, bg="#16213e", fg="#eaeaea"
        ).pack(side=tk.LEFT)
        tk.Label(param_row2, text="秒", bg="#1a1a2e", fg="#eaeaea").pack(
            side=tk.LEFT, padx=(0, 5)
        )
        tk.Label(
            param_row2,
            text="(已有滚动延迟，可关闭)",
            bg="#1a1a2e",
            fg="#888888",
            font=(FONT_FAMILY, 8),
        ).pack(side=tk.LEFT)

        # 统计信息
        stats_frame = tk.LabelFrame(
            right,
            text=" 本次统计 ",
            bg="#1a1a2e",
            fg="#00d9ff",
            font=(FONT_FAMILY, 10, "bold"),
        )
        stats_frame.pack(fill=tk.X, pady=5)

        stats_inner = tk.Frame(stats_frame, bg="#1a1a2e")
        stats_inner.pack(fill=tk.X, padx=10, pady=5)

        s.stats_topic = tk.StringVar(value="帖子: 0")
        s.stats_floors = tk.StringVar(value="爬楼: 0")
        s.stats_total = tk.StringVar(value="已读: 0")
        s.stats_like = tk.StringVar(value="点赞: 0")
        s.stats_reply = tk.StringVar(value="回复: 0")

        tk.Label(
            stats_inner,
            textvariable=s.stats_topic,
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(FONT_FAMILY, 10),
        ).pack(side=tk.LEFT, padx=10)
        tk.Label(
            stats_inner,
            textvariable=s.stats_floors,
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(FONT_FAMILY, 10),
        ).pack(side=tk.LEFT, padx=10)
        tk.Label(
            stats_inner,
            textvariable=s.stats_total,
            bg="#1a1a2e",
            fg="#00ff88",
            font=(FONT_FAMILY, 10, "bold"),
        ).pack(side=tk.LEFT, padx=10)
        tk.Label(
            stats_inner,
            textvariable=s.stats_like,
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(FONT_FAMILY, 10),
        ).pack(side=tk.LEFT, padx=10)
        tk.Label(
            stats_inner,
            textvariable=s.stats_reply,
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(FONT_FAMILY, 10),
        ).pack(side=tk.LEFT, padx=10)

        # C2: AI 草稿预览 tab
        s._init_draft_tab()

    def _init_draft_tab(s):
        """C2: AI 草稿预览 tab — treeview + 详情 + 发布/丢弃/重新生成。

        UI 线程永远不 run_until_complete；异步动作通过 queue.Queue +
        tk.after() 在一次性 worker 线程里执行并回传结果。
        """
        s._draft_result_queue = queue.Queue()
        s._preview_manager = None
        s._draft_rows = {}  # iid -> (post_id, topic_id, title, draft, decided_at)

        draft_tab = tk.Frame(s.notebook, bg="#1a1a2e")
        s.notebook.add(draft_tab, text="AI 草稿")
        s._draft_tab = draft_tab

        # 工具栏：刷新按钮 + 状态
        toolbar = tk.Frame(draft_tab, bg="#1a1a2e")
        toolbar.pack(fill=tk.X, padx=10, pady=(10, 5))

        tk.Button(
            toolbar,
            text="刷新列表",
            command=s._draft_refresh,
            bg="#0f3460",
            fg="white",
            font=(FONT_FAMILY, 9, "bold"),
            width=10,
        ).pack(side=tk.LEFT)

        s._draft_status = tk.StringVar(value="")
        tk.Label(
            toolbar,
            textvariable=s._draft_status,
            bg="#1a1a2e",
            fg="#00d9ff",
            font=(FONT_FAMILY, 9),
        ).pack(side=tk.LEFT, padx=15)

        # 列表区域
        tree_frame = tk.LabelFrame(
            draft_tab,
            text=" 草稿列表（最近 50 条） ",
            bg="#1a1a2e",
            fg="#00d9ff",
            font=(FONT_FAMILY, 10, "bold"),
        )
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        style = ttk.Style()
        style.configure(
            "Draft.Treeview",
            background="#16213e",
            foreground="#eaeaea",
            fieldbackground="#16213e",
            rowheight=24,
        )
        style.configure(
            "Draft.Treeview.Heading",
            background="#0f3460",
            foreground="#00d9ff",
            font=(FONT_FAMILY, 9, "bold"),
        )
        style.map("Draft.Treeview", background=[("selected", "#0f3460")])

        columns = ("topic_id", "title", "decided_at")
        s._draft_tree = ttk.Treeview(
            tree_frame,
            columns=columns,
            show="headings",
            height=10,
            style="Draft.Treeview",
        )
        s._draft_tree.heading("topic_id", text="Topic")
        s._draft_tree.heading("title", text="标题")
        s._draft_tree.heading("decided_at", text="生成时间")
        s._draft_tree.column("topic_id", width=80, anchor="w", stretch=False)
        s._draft_tree.column("title", width=420, anchor="w")
        s._draft_tree.column("decided_at", width=140, anchor="w", stretch=False)

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=s._draft_tree.yview)
        s._draft_tree.configure(yscrollcommand=vsb.set)
        s._draft_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        vsb.pack(side=tk.RIGHT, fill=tk.Y, pady=5)
        s._draft_tree.bind("<<TreeviewSelect>>", s._on_draft_select)

        # 草稿正文
        detail_frame = tk.LabelFrame(
            draft_tab,
            text=" 草稿正文 ",
            bg="#1a1a2e",
            fg="#00d9ff",
            font=(FONT_FAMILY, 10, "bold"),
        )
        detail_frame.pack(fill=tk.BOTH, expand=False, padx=10, pady=5)

        s._draft_detail = scrolledtext.ScrolledText(
            detail_frame,
            height=8,
            bg="#16213e",
            fg="#eaeaea",
            font=(FONT_MONO, 10),
            insertbackground="#eaeaea",
            wrap=tk.WORD,
        )
        s._draft_detail.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        s._draft_detail.config(state=tk.DISABLED)

        # 动作按钮
        actions = tk.Frame(draft_tab, bg="#1a1a2e")
        actions.pack(fill=tk.X, padx=10, pady=(5, 10))

        s._draft_publish_btn = tk.Button(
            actions,
            text="发布",
            command=s._draft_publish,
            bg="#00a86b",
            fg="white",
            font=(FONT_FAMILY, 10, "bold"),
            width=12,
            state=tk.DISABLED,
        )
        s._draft_publish_btn.pack(side=tk.LEFT, padx=5)

        s._draft_discard_btn = tk.Button(
            actions,
            text="丢弃",
            command=s._draft_discard,
            bg="#e94560",
            fg="white",
            font=(FONT_FAMILY, 10, "bold"),
            width=12,
            state=tk.DISABLED,
        )
        s._draft_discard_btn.pack(side=tk.LEFT, padx=5)

        s._draft_regen_btn = tk.Button(
            actions,
            text="重新生成",
            command=s._draft_regenerate,
            bg="#0f3460",
            fg="white",
            font=(FONT_FAMILY, 10, "bold"),
            width=12,
            state=tk.DISABLED,
        )
        s._draft_regen_btn.pack(side=tk.LEFT, padx=5)

        # 启动结果队列轮询
        s.rt.after(200, s._drain_draft_result_queue)
        # 首次加载
        s.rt.after(100, s._draft_refresh)

    def _draft_refresh(s):
        """Reload the draft list via the ``ai_reply_storage`` facade.

        GUI 不再直接 import ``storage.fetch_drafted_posts`` —— 那样
        会把 SQLite 细节漏到 GUI 层。facade 隐藏底层后端，后续若切
        MySQL 这里无需改（D0e）。
        """
        if _list_drafts is None:
            s._draft_status.set("LinuxDo 包不可用")
            return
        try:
            rows = _list_drafts(limit=50)
        except Exception as e:
            s._draft_status.set(f"查询失败: {e}")
            return

        s._draft_tree.delete(*s._draft_tree.get_children())
        s._draft_rows = {}
        for post_id, topic_id, title, draft, decided_at in rows:
            iid = str(post_id)
            s._draft_rows[iid] = (post_id, topic_id, title, draft, decided_at)
            ts = (
                datetime.fromtimestamp(decided_at).strftime("%m-%d %H:%M")
                if decided_at
                else "-"
            )
            s._draft_tree.insert(
                "", tk.END, iid=iid,
                values=(topic_id if topic_id is not None else "-", title[:80], ts),
            )
        s._draft_status.set(f"共 {len(rows)} 条草稿")
        # 重置详情区与按钮
        s._draft_set_detail("")
        s._draft_set_actions_enabled(False)

    def _on_draft_select(s, _event=None):
        sel = s._draft_tree.selection()
        if not sel:
            s._draft_set_detail("")
            s._draft_set_actions_enabled(False)
            return
        iid = sel[0]
        row = s._draft_rows.get(iid)
        if row is None:
            return
        _, _, _, draft, _ = row
        s._draft_set_detail(draft or "")
        s._draft_set_actions_enabled(True)

    def _draft_set_detail(s, text):
        s._draft_detail.config(state=tk.NORMAL)
        s._draft_detail.delete("1.0", tk.END)
        if text:
            s._draft_detail.insert("1.0", text)
        s._draft_detail.config(state=tk.DISABLED)

    def _draft_set_actions_enabled(s, enabled):
        state = tk.NORMAL if enabled else tk.DISABLED
        s._draft_publish_btn.config(state=state)
        s._draft_discard_btn.config(state=state)
        s._draft_regen_btn.config(state=state)

    def _selected_draft_row(s):
        sel = s._draft_tree.selection()
        if not sel:
            return None
        return s._draft_rows.get(sel[0])

    def _get_preview_manager(s):
        if s._preview_manager is not None:
            return s._preview_manager
        if AIReplyManager is None:
            s._draft_status.set("AIReplyManager 不可用")
            return None
        try:
            s._preview_manager = AIReplyManager()
        except Exception as e:
            s._draft_status.set(f"初始化失败: {e}")
            return None
        return s._preview_manager

    def _draft_publish(s):
        row = s._selected_draft_row()
        if row is None:
            return
        post_id, topic_id, _title, draft, _ts = row
        if topic_id is None:
            messagebox.showerror("发布失败", "该草稿缺少 topic_id，无法发布")
            return
        mgr = s._get_preview_manager()
        if mgr is None:
            return
        s._draft_set_actions_enabled(False)
        s._draft_status.set(f"正在发布 topic {topic_id}...")
        s._run_draft_async(
            mgr.publish_draft(post_id, topic_id, draft),
            on_result=lambda r: s._on_publish_result(post_id, r),
        )

    def _draft_discard(s):
        row = s._selected_draft_row()
        if row is None:
            return
        post_id, topic_id, _title, _draft, _ts = row
        if not messagebox.askyesno("丢弃草稿", f"确定丢弃 topic {topic_id} 的草稿？"):
            return
        mgr = s._get_preview_manager()
        if mgr is None:
            return
        ok = mgr.discard_draft(post_id)
        if ok:
            s._draft_status.set(f"已丢弃 topic {topic_id}")
            s._draft_refresh()
        else:
            messagebox.showerror("丢弃失败", "数据库更新失败，详见日志")

    def _draft_regenerate(s):
        row = s._selected_draft_row()
        if row is None:
            return
        post_id, topic_id, _title, _draft, _ts = row
        if topic_id is None:
            messagebox.showerror("重新生成失败", "该草稿缺少 topic_id")
            return
        mgr = s._get_preview_manager()
        if mgr is None:
            return
        s._draft_set_actions_enabled(False)
        s._draft_status.set(f"正在重新生成 topic {topic_id}...")
        s._run_draft_async(
            mgr.regenerate_draft(post_id, topic_id),
            on_result=lambda r: s._on_regenerate_result(post_id, r),
        )

    def _run_draft_async(s, coro, on_result):
        """一次性 worker 线程里跑协程，结果入队；UI 线程从不 run_until_complete。"""
        def target():
            try:
                loop = asyncio.new_event_loop()
                try:
                    result = loop.run_until_complete(coro)
                finally:
                    loop.close()
                s._draft_result_queue.put(("ok", on_result, result))
            except Exception as e:
                s._draft_result_queue.put(("err", on_result, e))

        threading.Thread(target=target, daemon=True).start()

    def _drain_draft_result_queue(s):
        """Poll the result queue from UI thread (via tk.after)."""
        try:
            while True:
                kind, callback, payload = s._draft_result_queue.get_nowait()
                try:
                    if kind == "ok":
                        callback(payload)
                    else:
                        s._draft_status.set(f"执行异常: {payload}")
                        s._draft_set_actions_enabled(True)
                except Exception:
                    pass
        except queue.Empty:
            pass
        s.rt.after(200, s._drain_draft_result_queue)

    def _on_publish_result(s, post_id, result):
        if getattr(result, "outcome", None) == "published":
            s._draft_status.set(f"发布成功（post {post_id}）")
            s._draft_refresh()
        else:
            reason = getattr(result, "reason", "unknown")
            err = getattr(result, "error", "") or ""
            messagebox.showerror("发布失败", f"原因: {reason}\n{err}")
            s._draft_status.set(f"发布失败: {reason}")
            s._draft_set_actions_enabled(True)

    def _on_regenerate_result(s, post_id, result):
        outcome = getattr(result, "outcome", None)
        if outcome == "drafted":
            s._draft_status.set(f"已重新生成（post {post_id}）")
            s._draft_refresh()
        else:
            reason = getattr(result, "reason", "unknown")
            messagebox.showwarning("重新生成", f"未生成新草稿: {reason}")
            s._draft_status.set(f"重新生成: {reason}")
            s._draft_set_actions_enabled(True)

    def _toggle_cat(s, name, var):
        for cat in s.cats:
            if cat["n"] == name:
                cat["e"] = var.get()
                break

    def _on_reply_toggle(s):
        """AI 自动回复开关切换时的处理"""
        if s.enable_reply_var.get():
            # 用户启用了 AI 自动回复，显示风险提醒
            result = messagebox.askokcancel(
                "风险提醒",
                "⚠️ AI 自动回复功能风险提示\n\n"
                "当前 GUI 已改为 AI 生成评论后自动提交：\n"
                "• 评论不再使用固定模板，而是结合帖子内容和现有回复风格生成\n"
                "• 数据隐私：启用后，当前帖子的标题/正文/已有回复会被上传到\n"
                "  Google Gemini（由 GOOGLE_API_KEY 指向的账号）用于生成评论；\n"
                "  请确认帖子内容可被第三方处理后再开启\n"
                "• 据社区反馈，L站可能存在检测自动回复的机制\n"
                "• 曾有用户因自动回复被举报\n"
                "• 可能影响账号信任等级\n"
                "• 建议保持低触发率，并仅在必要时谨慎使用\n\n"
                "是否确定要启用 AI 自动回复功能？",
                icon="warning",
            )
            if not result:
                # 用户取消，恢复为未选中状态
                s.enable_reply_var.set(False)

    def _update_info(s, info, is_final=False):
        """更新用户信息显示"""

        def update():
            if info.get("username"):
                s.user_label.set("用户: " + info["username"])
            if info.get("level"):
                s.level_label.set("等级: " + info["level"] + "级")
            if info.get("nextLevel"):
                s.next_level_label.set("下一级: " + info["nextLevel"] + "级")

            # 更新升级进度面板
            requirements = info.get("requirements", [])
            if requirements:
                if not s.initial_requirements:
                    # 首次获取，保存初始值
                    s.initial_requirements = requirements.copy()
                    s._build_progress_panel(requirements)
                elif is_final:
                    # 结束时更新，显示实际变化
                    s._update_final_progress(requirements)

        s.rt.after(0, update)

    def _update_final_progress(s, new_requirements):
        """结束时更新进度面板，显示实际变化"""
        for new_req in new_requirements:
            name = new_req.get("name", "")
            new_current = new_req.get("current", "0")

            if name in s.req_labels:
                labels = s.req_labels[name]
                try:
                    initial = int(labels["initial"].replace(",", ""))
                    new_val = int(new_current.replace(",", ""))
                    actual_added = new_val - initial

                    labels["current_var"].set(new_current)
                    if actual_added > 0:
                        labels["added_var"].set(f"+{actual_added}")
                    elif actual_added < 0:
                        labels["added_var"].set(str(actual_added))
                    else:
                        labels["added_var"].set("+0")
                except:
                    labels["current_var"].set(new_current)

    def _build_progress_panel(s, requirements):
        """构建升级进度面板"""
        # 清除旧内容
        for widget in s.progress_inner.winfo_children():
            widget.destroy()
        s.req_labels = {}

        # 创建表格头
        headers = ["指标", "初始值", "当前值", "目标值", "本次+"]
        # 列宽设置为0表示自动适应内容宽度
        col_widths = [0, 0, 0, 0, 0]
        # 每列的左右间距 (padx)
        col_padx = [(10, 20), (10, 20), (10, 15), (10, 15), (10, 10)]

        for col, header in enumerate(headers):
            tk.Label(
                s.progress_inner,
                text=header,
                bg="#1a1a2e",
                fg="#00d9ff",
                font=(FONT_FAMILY, 9, "bold"),
                anchor="w",
            ).grid(row=0, column=col, padx=col_padx[col], pady=5, sticky="w")

        # 创建数据行
        for row, req in enumerate(requirements[:8], start=1):
            name = req.get("name", "")
            current = req.get("current", "0")
            required = req.get("required", "0")

            # 指标名
            tk.Label(
                s.progress_inner,
                text=name,
                bg="#1a1a2e",
                fg="#eaeaea",
                font=(FONT_FAMILY, 9),
                anchor="w",
            ).grid(row=row, column=0, padx=col_padx[0], pady=3, sticky="w")

            # 初始值
            tk.Label(
                s.progress_inner,
                text=current,
                bg="#1a1a2e",
                fg="#888888",
                font=(FONT_FAMILY, 9),
                anchor="w",
            ).grid(row=row, column=1, padx=col_padx[1], pady=3, sticky="w")

            # 当前值（可更新）
            current_var = tk.StringVar(value=current)
            tk.Label(
                s.progress_inner,
                textvariable=current_var,
                bg="#1a1a2e",
                fg="#00ff88",
                font=(FONT_FAMILY, 9, "bold"),
                anchor="w",
            ).grid(row=row, column=2, padx=col_padx[2], pady=3, sticky="w")

            # 目标值
            tk.Label(
                s.progress_inner,
                text=required,
                bg="#1a1a2e",
                fg="#ffaa00",
                font=(FONT_FAMILY, 9),
                anchor="w",
            ).grid(row=row, column=3, padx=col_padx[3], pady=3, sticky="w")

            # 本次增加
            added_var = tk.StringVar(value="+0")
            tk.Label(
                s.progress_inner,
                textvariable=added_var,
                bg="#1a1a2e",
                fg="#00d9ff",
                font=(FONT_FAMILY, 9, "bold"),
                anchor="w",
            ).grid(row=row, column=4, padx=col_padx[4], pady=3, sticky="w")

            # 保存引用
            s.req_labels[name] = {
                "initial": current,
                "current_var": current_var,
                "added_var": added_var,
            }

    def _update_progress(s, stats):
        """根据统计更新进度显示"""

        def update():
            if not s.req_labels:
                return

            # 根据统计数据更新相关指标
            for name, labels in s.req_labels.items():
                try:
                    initial = int(labels["initial"].replace(",", ""))
                    added = 0

                    # 根据指标名匹配统计
                    name_lower = name.lower()
                    if "浏览" in name or "阅读" in name or "话题" in name:
                        added = stats.get("topic", 0)
                    elif "点赞" in name or "赞" in name:
                        added = stats.get("like", 0) + stats.get("like_reply", 0)
                    elif "回复" in name or "发帖" in name:
                        added = stats.get("reply", 0)

                    if added > 0:
                        new_val = initial + added
                        labels["current_var"].set(str(new_val))
                        labels["added_var"].set(f"+{added}")
                except:
                    pass

            # 更新托盘状态（实时显示统计）
            s._update_tray_status("运行中", stats)

        s.rt.after(0, update)

    def _update_countdown(s, text):
        """更新倒计时显示"""

        def update():
            s.countdown_var.set(text)

        s.rt.after(0, update)

    def _lg(s, msg):
        def log():
            ts = datetime.now().strftime("%H:%M:%S")
            s.log.config(state=tk.NORMAL)
            s.log.insert(tk.END, "[" + ts + "] " + msg + "\n")
            s.log.see(tk.END)
            s.log.config(state=tk.DISABLED)

            # 更新统计
            if s.bot:
                topics = s.bot.stats.get("topic", 0)
                floors = s.bot.stats.get("floors", 0)
                total_read = topics + floors
                s.stats_topic.set(f"帖子: {topics}")
                s.stats_floors.set(f"爬楼: {floors}")
                s.stats_total.set(f"已读: {total_read}")
                s.stats_like.set(
                    f"点赞: {s.bot.stats['like'] + s.bot.stats['like_reply']}"
                )
                s.stats_reply.set(f"回复: {s.bot.stats['reply']}")

        s.rt.after(0, log)

    def _start(s):
        if s.th and s.th.is_alive():
            return
        # 更新配置
        s.cfg["proxy"] = s.proxy_var.get()
        try:
            s.cfg["like_rate"] = int(s.like_var.get()) / 100
        except:
            s.cfg["like_rate"] = 0.3
        try:
            s.cfg["reply_rate"] = int(s.reply_var.get()) / 100
        except:
            s.cfg["reply_rate"] = 0.05
        try:
            parts = s.wait_var.get().split("-")
            s.cfg["wait_min"] = float(parts[0])
            s.cfg["wait_max"] = float(parts[1]) if len(parts) > 1 else float(parts[0])
        except:
            s.cfg["wait_min"], s.cfg["wait_max"] = 1, 3

        s.start_btn.config(state=tk.DISABLED)
        s.stop_btn.config(state=tk.NORMAL)
        s.status.set("运行中...")

        # 更新托盘状态
        s._update_tray_status("运行中")

        # 重置初始数据
        s.initial_requirements = []

        # 读取运行模式设置
        mode = s.mode_var.get()
        target_value = 0

        if mode == "topics":
            try:
                target_value = int(s.topics_var.get())
            except:
                target_value = 50
        elif mode == "time":
            try:
                target_value = int(s.time_var.get())
            except:
                target_value = 30

        # 读取开关状态
        enable_like = s.enable_like_var.get()
        enable_reply = s.enable_reply_var.get()
        enable_wait = s.enable_wait_var.get()
        browse_mode = s.browse_mode_var.get()

        s.bot = Bot(
            s.cfg,
            s.cats,
            s._lg,
            s._update_info,
            s._update_progress,
            s._update_countdown,
            mode=mode,
            target_value=target_value,
            enable_like=enable_like,
            enable_reply=enable_reply,
            enable_wait=enable_wait,
            browse_mode=browse_mode,
        )
        s.th = threading.Thread(target=s._run, daemon=True)
        s.th.start()

    def _run(s):
        try:
            s.bot.run_session()
        finally:
            s.rt.after(0, s._done)

    def _done(s):
        s.start_btn.config(state=tk.NORMAL)
        s.stop_btn.config(state=tk.DISABLED)
        s.status.set("已完成")

        # 更新托盘状态
        if s.bot:
            s._update_tray_status("已完成", s.bot.stats)
        else:
            s._update_tray_status("已完成")

    def _stop(s):
        if s.bot:
            s.bot.stop()
        s.status.set("正在停止...")
        s._update_tray_status("已停止")

    def run(s):
        s.rt.mainloop()


if __name__ == "__main__":
    GUI().run()
