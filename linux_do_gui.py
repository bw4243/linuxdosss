# -*- coding: utf-8 -*-
"""
Linux.do 论坛刷帖助手 v8.5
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
import logging
import queue
import webbrowser
from datetime import datetime, date
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

import linux_do_gui_runtime as _runtime_helpers
from linux_do_gui_lottery_tab import init_lottery_ai_tab as _init_lottery_ai_tab_external
from linux_do_gui_watch_tab import (
    WatchTabController as _WatchTabController,
    cdkey_web_admin_url as _cdkey_web_admin_url,
    init_watch_tab as _init_watch_tab_external,
)

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*args, **kwargs):
        return False

# Reuse LinuxDo AI reply config when GUI is launched from the repository root.
ROOT_DIR = Path(__file__).resolve().parent
ROOT_ENV_PATH = ROOT_DIR / ".env"
LINUXDO_ENV_PATH = ROOT_DIR / "LinuxDo" / ".env"
GUI_SETTINGS_PATH = ROOT_DIR / "user_data" / "gui_settings.json"
WATCH_PROFILE_PATH = ROOT_DIR / "user_data" / "watch_profile.json"
LOTTERY_PROFILE_PATH = ROOT_DIR / "user_data" / "lottery_profile.json"
GUI_SETTINGS_VERSION = 1
GUI_SETTINGS_AUTOSAVE_DELAY_MS = 800


def _normalize_watch_sources_raw(raw_sources):
    from watch_runtime import normalize_watch_sources_raw

    return normalize_watch_sources_raw(raw_sources)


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


def _effective_ai_reply_mode(gui_enable_reply=False, runtime_override=None):
    """Return the AI reply mode used by the GUI runtime.

    ``settings.ai_reply.mode`` is the only authority allowed to enable a
    browser publish.  Runtime controls can make a run *safer* (off/dry-run/
    review), but can never promote it to ``live``.  The legacy checkbox keeps
    AI generation useful under an ``off`` setting by selecting a local
    dry-run, never by selecting a live override.
    """
    if runtime_override in {"off", "dry_run", "review"}:
        return runtime_override
    mode = _current_ai_reply_mode()
    if mode == "live":
        return "live"
    if mode == "off" and gui_enable_reply:
        return "dry_run"
    return mode


def _live_publish_allowed():
    """Hard safety gate shared by every browser-comment publish path."""
    return _current_ai_reply_mode() == "live"


def _watch_debug_titles_enabled(s):
    """Return whether the watch tab debug titles checkbox is enabled."""
    tab = getattr(s, "_watch_tab", None)
    if tab is None:
        return False
    var = getattr(tab, "debug_titles_var", None)
    if var is None:
        return False
    try:
        return bool(var.get())
    except Exception:
        return False


def _coerce_recent_window_days(value, default=0.0, minimum=0.0):
    """解析"最近窗口"输入，支持 0=不限、支持小数天。"""
    return _runtime_helpers.coerce_recent_window_days(value, default, minimum)


def _format_recent_window_label(value):
    """把最近窗口格式化成人类可读文本。"""
    return _runtime_helpers.format_recent_window_label(value)


def _describe_recent_window(value, by_created=False):
    """生成日志用的最近窗口描述。"""
    return _runtime_helpers.describe_recent_window(value, by_created)


def _format_wait_range_label(min_seconds, max_seconds):
    return _runtime_helpers.format_wait_range_label(min_seconds, max_seconds)


def _set_runtime_cfg_attr(attr_name, value):
    if AI_CFG is None:
        return
    try:
        object.__setattr__(AI_CFG, attr_name, value)
    except Exception:
        pass


def _apply_lottery_runtime_overrides(
    cfg_dict,
    lottery_settings,
    *,
    log=None,
    headless=None,
    profile_dir=None,
):
    """Lottery-mode runtime cfg overrides — delegated to ``linux_do_gui_runtime``."""
    _runtime_helpers.apply_lottery_runtime_overrides(
        cfg_dict,
        lottery_settings,
        set_runtime_cfg_attr=_set_runtime_cfg_attr,
        reset_settings_cache=_reset_linuxdo_settings_cache,
        log=log,
        headless=headless,
        profile_dir=profile_dir,
    )

_AI_IMPORT_ERROR = None
AIReplyManager = None
TopicContent = None
Reply = None
AI_CFG = None
LotteryPostDetector = None
_get_linuxdo_settings = None
_AI_PROMPT_PLACEHOLDERS = ("title", "content", "style_analysis", "max_length")
_list_drafts = None
_list_review_drafts = None
_has_pending_review_draft = None
_save_gui_review_draft = None
_mark_draft_published = None
_verify_ai_reply_schema = None
_init_storage_db = None
_DatabaseMigrator = None
_build_lottery_settings_from_mapping = None
_reset_linuxdo_settings_cache = None
_default_lottery_profile_payload = None
_load_lottery_profile_payload = None
_save_lottery_profile_payload = None

# 先加载配置/设置；不要因为 AI 生成器依赖缺失而把 mode/settings 一起拖成 off。
try:
    from ai_comment_core.config import cfg as AI_CFG
    from ai_comment_core.settings import (
        AI_REPLY_SUPPORTED_PLACEHOLDERS as _AI_PROMPT_PLACEHOLDERS,
        build_lottery_settings_from_mapping as _build_lottery_settings_from_mapping,
        get_settings as _get_linuxdo_settings,
        reset_settings_cache as _reset_linuxdo_settings_cache,
    )
    from ai_comment_core.lottery_profile import (
        default_lottery_profile as _default_lottery_profile_payload,
        load_lottery_profile as _load_lottery_profile_payload,
        save_lottery_profile as _save_lottery_profile_payload,
    )
    from ai_comment_core.lottery_detector import LotteryPostDetector
    from ai_comment_core.ai_reply_storage import (
        has_pending_review_draft as _has_pending_review_draft,
        list_drafts as _list_drafts,
        list_review_drafts as _list_review_drafts,
        mark_draft_published as _mark_draft_published,
        save_gui_review_draft as _save_gui_review_draft,
        verify_schema as _verify_ai_reply_schema,
    )
    from ai_comment_core.storage import init_db as _init_storage_db
    from ai_comment_core.db_migrate import DatabaseMigrator as _DatabaseMigrator
except Exception as e:
    _AI_IMPORT_ERROR = e

# BrowserLock is shared infrastructure (depends only on stdlib); keep its
# import isolated from the AI/lottery import block so a failure in either
# does not silently disable browser-session coordination.
try:
    from ai_comment_core.browser_lock import BrowserLock as _BrowserLock
except Exception:  # pragma: no cover — defensive; module has no third-party deps
    _BrowserLock = None  # type: ignore[assignment]


_DRAFT_STORAGE_REQUIRED_COLUMNS = (
    "ai_reply_decision",
    "ai_reply_decided_at",
    "ai_reply_draft",
    "ai_reply_source_category",
)


def _ensure_ai_draft_storage_ready():
    """Ensure review-draft storage exists before saving or listing drafts."""
    if _verify_ai_reply_schema is None:
        return True, ""

    try:
        probe = _verify_ai_reply_schema(_DRAFT_STORAGE_REQUIRED_COLUMNS)
    except Exception as e:
        return False, f"草稿存储检查失败: {e}"

    if probe.ok:
        return True, ""

    if _init_storage_db is not None:
        try:
            _init_storage_db()
        except Exception as e:
            return False, f"初始化数据库失败: {e}"

    if _DatabaseMigrator is not None:
        try:
            _DatabaseMigrator().migrate()
        except Exception as e:
            return False, f"数据库迁移失败: {e}"

    try:
        probe = _verify_ai_reply_schema(_DRAFT_STORAGE_REQUIRED_COLUMNS)
    except Exception as e:
        return False, f"草稿存储复检失败: {e}"

    if probe.ok:
        return True, ""

    return False, probe.error or "草稿存储未初始化"


# Merged auto-comment: safe import of full AI reply logic from prior project (LinuxDo/ai_reply_manager)
try:
    from ai_comment_core.ai_reply_manager import AIReplyManager
    from ai_comment_core.api_scraper import TopicContent, Reply
except Exception as e:
    _AI_IMPORT_ERROR = e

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
VERSION = "8.5.0"
GUI_DEFAULT_WIDTH = 700
GUI_DEFAULT_HEIGHT = 950
GUI_MIN_WIDTH = 650
GUI_MIN_HEIGHT = 560
GUI_SCREEN_MARGIN = 48


def _fit_gui_window_to_screen(
    desired_width,
    desired_height,
    screen_width,
    screen_height,
):
    """Return GUI dimensions that fit on the current display."""

    def fit_dimension(desired, minimum, screen_size):
        try:
            desired = int(desired)
        except (TypeError, ValueError):
            desired = minimum
        try:
            screen_size = int(screen_size)
        except (TypeError, ValueError):
            screen_size = 0

        if screen_size > 0:
            if screen_size > GUI_SCREEN_MARGIN:
                limit = screen_size - GUI_SCREEN_MARGIN
            else:
                limit = screen_size
        else:
            limit = max(desired, minimum)

        size = min(max(desired, minimum), max(1, limit))
        min_size = min(minimum, size)
        return size, min_size

    width, min_width = fit_dimension(desired_width, GUI_MIN_WIDTH, screen_width)
    height, min_height = fit_dimension(desired_height, GUI_MIN_HEIGHT, screen_height)
    return SimpleNamespace(
        width=width,
        height=height,
        min_width=min_width,
        min_height=min_height,
    )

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
    from browser_factory import create_browser_page
    from browser_paths import DEFAULT_PROFILE_DIR
    from seleniumbase_uc import profile_has_browser_state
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
    "proxy": "",
    "base": "https://linux.do",
    "connect": "https://connect.linux.do",
    "headless": False,
    "profile_dir": "",
    "lottery_state_dir": "dev_data",
    "like_rate": 0.0,  # Restored safety default (v8.4+): OFF by default per risk warning
    "reply_rate": 0.0,  # Restored safety default: auto-comment OFF by default + risk popup
    "like_reply_rate": 0.15,
    "use_ai_reply": False,  # Merged from prior project: enable AI review mode (LinuxDo/ai_reply_manager)
    "ai_reply_max_per_run": 5,
    "ai_context_reply_target": 0,
    "ai_reply_exclude_keywords": "",
    "scroll_time": 3,
    "wait_min": 1,
    "wait_max": 3,
    "recent_days": 30,
    "ai_recent_days": 2,
    "lottery_monitor_include_existing": True,
    "max_topics_per_category": 5,
    "precheck_limit": 8,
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
        ai_mode_override=None,
        lottery_mode=False,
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
        s.ai_mode_override = ai_mode_override  # GUI 运行时覆盖 AI_REPLY_MODE
        s.lottery_mode = bool(lottery_mode)  # 抽奖 AI 模式：endless 语义重解释为“新帖监控”
        s.pg = None
        s.run = False
        s.stats = {"topic": 0, "like": 0, "reply": 0, "like_reply": 0, "floors": 0}
        s.user_info = None
        s.level_requirements = []  # 保存升级要求
        s.initial_level_info = None  # 保存初始等级信息用于对比
        s.start_time = None  # 记录开始时间
        s.cookies_path = os.path.join(os.getcwd(), "browser_data", "cookies.json")
        _gui_udir = _get_linuxdo_settings().gui.user_data_dir if _get_linuxdo_settings else ""
        runtime_profile_dir = str(s.cfg.get("profile_dir") or "").strip()
        s.profile_dir = runtime_profile_dir or _gui_udir or str(DEFAULT_PROFILE_DIR)
        s.visited_topic_urls = set()
        state_dir_value = str(s.cfg.get("lottery_state_dir") or "dev_data").strip() or "dev_data"
        state_root = Path(state_dir_value)
        if not state_root.is_absolute():
            state_root = ROOT_DIR / state_root
        s.state_root = state_root
        s.ai_history_path = s.state_root / "ai_topic_history.json"
        s.ai_topic_history = {}
        s.ai_reply_manager = None
        s._ai_loop = None  # 常驻事件循环，避免每次 asyncio.run 重建/销毁连接池
        # BrowserLock — shared mutex coordinating selenium browser session
        # use across flows. P0-4 only wires the instance; brush/like/AI paths
        # do not yet acquire (single worker thread, no contention today). The
        # lock becomes load-bearing once the watch sprint adds its second
        # thread (P0-7 gui fallback collector), at which point new acquire
        # call sites land here without changing the surface.
        s._browser_lock = _BrowserLock(name="gui-bot") if _BrowserLock else None
        s._lottery_detector = None
        s.lottery_monitor_state_path = s.state_root / "lottery_monitor_state.json"
        s.lottery_monitor_seen = {}
        s.lottery_monitor_bootstrapped = set()
        s._ai_limit_stop_logged = False
        s._ai_round_limit_reached = False
        s._last_browse_should_retry = False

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

    def _topic_with_source_category(s, topic, cat):
        topic_copy = dict(topic or {})
        category_name = str((cat or {}).get("n") or "").strip()
        category_path = str((cat or {}).get("u") or "").strip()
        topic_copy["_source_category"] = category_name or category_path
        topic_copy["_source_category_path"] = category_path
        return topic_copy

    def _ai_history_enabled(s):
        return s.enable_reply and _effective_ai_reply_mode(s.enable_reply, s.ai_mode_override) != "off"

    def _topic_history_key(s, topic):
        if not isinstance(topic, dict):
            return ""
        try:
            topic_id = int(topic.get("id") or 0)
        except Exception:
            topic_id = 0
        if topic_id > 0:
            return f"topic:{topic_id}"
        normalized_url = s._normalize_topic_url(topic.get("url", ""))
        if normalized_url:
            return f"url:{normalized_url}"
        return ""

    def _load_ai_topic_history(s):
        s.ai_topic_history = {}
        if not s._ai_history_enabled():
            return
        try:
            s.ai_history_path.parent.mkdir(parents=True, exist_ok=True)
            if not s.ai_history_path.exists():
                return
            raw = json.loads(s.ai_history_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return
            entries = raw.get("topics", raw)
            if not isinstance(entries, dict):
                return
            s.ai_topic_history = {
                str(key): value for key, value in entries.items() if isinstance(value, dict)
            }
            before = len(s.ai_topic_history)
            # 方案 A：跨运行仅排除“已回复”帖子；旧版本留下的纯浏览记录直接忽略/清理。
            s.ai_topic_history = {
                key: value
                for key, value in s.ai_topic_history.items()
                if str(value.get("reply_status") or "").strip()
            }
            s._prune_ai_topic_history(save=False)
            if before != len(s.ai_topic_history):
                s._save_ai_topic_history()
            if s.ai_topic_history:
                s.lg(f"[抽奖模式] 已加载跨运行已回复历史 {len(s.ai_topic_history)} 条")
        except Exception as e:
            s.ai_topic_history = {}
            s.lg(f"[抽奖模式] 读取历史记录失败，已忽略: {e}")

    def _prune_ai_topic_history(s, save=True):
        if not s.ai_topic_history:
            return
        cutoff_ts = int(time.time()) - 90 * 24 * 60 * 60
        changed = False
        kept = {}
        for key, entry in s.ai_topic_history.items():
            last_reply = int(entry.get("last_reply_at_ts") or 0)
            if not str(entry.get("reply_status") or "").strip():
                changed = True
                continue
            if last_reply and last_reply < cutoff_ts:
                changed = True
                continue
            kept[key] = entry
        if changed:
            s.ai_topic_history = kept
            if save:
                s._save_ai_topic_history()

    def _save_ai_topic_history(s):
        if not s._ai_history_enabled():
            return
        try:
            s.ai_history_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "version": 1,
                "updated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
                "topics": s.ai_topic_history,
            }
            tmp_path = s.ai_history_path.with_suffix(".tmp")
            tmp_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp_path.replace(s.ai_history_path)
        except Exception as e:
            s.lg(f"[抽奖模式] 写入历史记录失败，已忽略: {e}")

    def _topic_replied_in_history(s, topic):
        if not s._ai_history_enabled() or not isinstance(topic, dict):
            return False
        key = s._topic_history_key(topic)
        if key and key in s.ai_topic_history:
            return True
        normalized_url = s._normalize_topic_url(topic.get("url", ""))
        try:
            topic_id = int(topic.get("id") or 0)
        except Exception:
            topic_id = 0
        for entry in s.ai_topic_history.values():
            try:
                if topic_id > 0 and int(entry.get("topic_id") or 0) == topic_id:
                    return True
            except Exception:
                pass
            if normalized_url and entry.get("url") == normalized_url:
                return True
        return False

    def _remember_ai_topic(s, topic, reply_status=None):
        if not s._ai_history_enabled() or not isinstance(topic, dict):
            return
        reply_status = str(reply_status or "").strip()
        if not reply_status:
            return
        key = s._topic_history_key(topic)
        if not key:
            return
        now_ts = int(time.time())
        normalized_url = s._normalize_topic_url(topic.get("url", ""))
        try:
            topic_id = int(topic.get("id") or 0)
        except Exception:
            topic_id = 0
        try:
            created_ts = int(topic.get("created_ts") or 0)
        except Exception:
            created_ts = 0

        entry = dict(s.ai_topic_history.get(key, {}))
        if topic_id > 0:
            entry["topic_id"] = topic_id
        if normalized_url:
            entry["url"] = normalized_url
        title = (topic.get("title") or "").strip()
        if title:
            entry["title"] = title
        if created_ts > 0:
            entry["created_ts"] = created_ts
        entry["reply_status"] = reply_status
        entry["last_reply_at_ts"] = now_ts
        s.ai_topic_history[key] = entry
        s._save_ai_topic_history()

    def _ensure_draft_storage_ready(s):
        return _ensure_ai_draft_storage_ready()

    def _is_lottery_monitor_mode(s):
        """抽奖 AI 的 endless 语义：不刷旧帖，只持续检查新帖。"""
        return bool(s.lottery_mode and s.mode == "endless")

    def _load_lottery_monitor_state(s):
        """加载跨运行新帖监控状态，支持每天/间隔运行时识别停机期间的新帖。"""
        s.lottery_monitor_seen = {}
        s.lottery_monitor_bootstrapped = set()
        if not s._is_lottery_monitor_mode():
            return
        if s.cfg.get("lottery_monitor_include_existing", True):
            if s.lottery_monitor_state_path.exists():
                s.lg(
                    "[抽奖模式] 当前配置为处理最近窗口内未回复帖子，"
                    "已忽略旧的新帖基线状态；去重以已回复历史为准"
                )
            return

        try:
            if not s.lottery_monitor_state_path.exists():
                s.lg(
                    "[抽奖模式] 未找到历史监控状态，"
                    f"本次首轮将建立基线: {s.lottery_monitor_state_path}"
                )
                return
            raw = json.loads(s.lottery_monitor_state_path.read_text(encoding="utf-8"))
            categories = raw.get("categories", {}) if isinstance(raw, dict) else {}
            if not isinstance(categories, dict):
                s.lg("[抽奖模式] 历史监控状态格式无效，本次首轮将重新建立基线")
                return

            total_seen = 0
            for cat_key, entry in categories.items():
                key = str(cat_key or "").strip()
                if not key:
                    continue
                if isinstance(entry, dict):
                    seen_values = entry.get("seen_keys") or []
                elif isinstance(entry, list):
                    seen_values = entry
                else:
                    continue
                seen = {str(item).strip() for item in seen_values if str(item).strip()}
                if not seen:
                    continue
                s.lottery_monitor_seen[key] = seen
                s.lottery_monitor_bootstrapped.add(key)
                total_seen += len(seen)

            if total_seen:
                s.lg(
                    f"[抽奖模式] 已加载新帖监控状态 {len(s.lottery_monitor_seen)} 个板块 / "
                    f"{total_seen} 条已见帖子"
                )
            else:
                s.lg("[抽奖模式] 历史监控状态为空，本次首轮将重新建立基线")
        except Exception as e:
            s.lottery_monitor_seen = {}
            s.lottery_monitor_bootstrapped = set()
            s.lg(f"[抽奖模式] 读取新帖监控状态失败，已按首次运行处理: {e}")

    def _save_lottery_monitor_state(s):
        """保存跨运行新帖监控状态。"""
        if not s._is_lottery_monitor_mode():
            return
        if s.cfg.get("lottery_monitor_include_existing", True):
            return

        try:
            s.lottery_monitor_state_path.parent.mkdir(parents=True, exist_ok=True)
            categories = {}
            for cat_key, seen_keys in s.lottery_monitor_seen.items():
                key = str(cat_key or "").strip()
                if not key:
                    continue
                seen = sorted({str(item).strip() for item in seen_keys if str(item).strip()})
                if not seen:
                    continue
                categories[key] = {
                    "seen_keys": seen,
                    "count": len(seen),
                    "updated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
                }

            payload = {
                "version": 1,
                "updated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
                "categories": categories,
            }
            tmp_path = s.lottery_monitor_state_path.with_suffix(".tmp")
            tmp_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp_path.replace(s.lottery_monitor_state_path)
        except Exception as e:
            s.lg(f"[抽奖模式] 写入新帖监控状态失败，已忽略: {e}")

    def _lottery_monitor_category_key(s, cat):
        if not isinstance(cat, dict):
            return ""
        return str(cat.get("u") or cat.get("n") or "").strip()

    def _sort_topics_by_newness(s, topics):
        def _sort_key(topic):
            if not isinstance(topic, dict):
                return (0, 0)
            try:
                created_ts = int(topic.get("created_ts") or 0)
            except Exception:
                created_ts = 0
            try:
                topic_id = int(topic.get("id") or 0)
            except Exception:
                topic_id = 0
            return (created_ts, topic_id)

        return sorted(list(topics or []), key=_sort_key, reverse=True)

    def _ai_reply_active(s):
        return (
            s.enable_reply
            and _effective_ai_reply_mode(s.enable_reply, s.ai_mode_override) != "off"
        )

    def _ai_reply_limit_reached(s):
        """抽奖 AI 已达到本轮最大回复数时，避免继续打开/采集新帖子。"""
        if not s.lottery_mode or not s._ai_reply_active():
            return False
        manager = getattr(s, "ai_reply_manager", None)
        if manager is None:
            return False
        try:
            stats = manager.get_stats()
            max_replies = int(stats.get("run_limit", 0) or 0)
            reply_count = int(stats.get("run_count", 0) or 0)
        except Exception:
            return False
        return max_replies > 0 and reply_count >= max_replies

    def _reset_ai_reply_round_state(s):
        """开始新一轮监控前，重置“单轮上限”计数。"""
        previous_count = 0
        max_replies = int(s.cfg.get("ai_reply_max_per_run") or 0)

        if s.lottery_mode and s._ai_reply_active():
            manager = getattr(s, "ai_reply_manager", None)
            if manager is not None:
                try:
                    stats = manager.get_stats()
                    previous_count = int(stats.get("run_count", 0) or 0)
                    max_replies = int(stats.get("run_limit", max_replies) or 0)
                except Exception:
                    previous_count = 0
                try:
                    manager.reset_run_counter()
                except Exception:
                    pass

        if previous_count > 0:
            s.lg(
                f"[抽奖模式] 开始新一轮检查，已重置单轮回复计数（上一轮 {previous_count}/{max_replies}）"
            )

        s._ai_limit_stop_logged = False
        s._ai_round_limit_reached = False

    def _stop_for_ai_reply_limit(s):
        if not s._ai_reply_limit_reached():
            return False

        manager = s.ai_reply_manager
        try:
            stats = manager.get_stats()
            max_replies = int(stats.get("run_limit", 0) or 0)
            reply_count = int(stats.get("run_count", 0) or 0)
        except Exception:
            max_replies = int(s.cfg.get("ai_reply_max_per_run") or 0)
            reply_count = max_replies

        if not getattr(s, "_ai_limit_stop_logged", False):
            s.lg(
                f"已达到本轮最大回复数 {reply_count}/{max_replies}，结束当前轮次；"
                "等待一段时间后进入下一轮新帖检查。"
            )
            s._ai_limit_stop_logged = True
        s._ai_round_limit_reached = True
        return True

    def _wait_before_next_monitor_round(s, reason="新帖监控轮询"):
        """抽奖监控轮询等待：与帖内浏览分离，避免达到上限后立即空转下一轮。"""
        try:
            wait_min = float(s.cfg.get("wait_min", 3) or 3)
        except Exception:
            wait_min = 3.0
        try:
            wait_max = float(s.cfg.get("wait_max", wait_min) or wait_min)
        except Exception:
            wait_max = wait_min

        wait_min = max(0.5, wait_min)
        wait_max = max(wait_min, wait_max)
        s._random_delay(wait_min, wait_max, reason)

    def _browse_selected_topics(s, topics, seen_keys=None):
        browsed = 0
        for topic in topics or []:
            if not s.run:
                s.lg("[抽奖模式] 任务已停止，跳过剩余新帖")
                break

            if s._check_target_reached():
                s.run = False
                break

            # 必须在记录 seen/visited 前判断上限，避免未处理帖子被误标为已见。
            if s._stop_for_ai_reply_limit():
                break

            topic_key = s._topic_history_key(topic)
            normalized_url = s._normalize_topic_url(topic.get("url", ""))
            browse_ok = s.browse_topic(topic)
            should_retry = bool(getattr(s, "_last_browse_should_retry", False))

            if seen_keys is not None and topic_key:
                if should_retry:
                    s.lg(
                        f"[抽奖模式] 保留待处理状态，下一轮继续尝试：{topic.get('title', '')}"
                    )
                else:
                    seen_keys.add(topic_key)

            if normalized_url and not should_retry:
                s.visited_topic_urls.add(normalized_url)

            if browse_ok:
                browsed += 1

            if s._check_target_reached():
                s.run = False
                break

            if s._stop_for_ai_reply_limit():
                break

            if s.run and s.enable_wait:
                s._random_delay(s.cfg["wait_min"], s.cfg["wait_max"], "切换帖子")

        return browsed

    def _browse_cat_new_topics_only(s, cat, topics):
        """抽奖 endless 模式：处理最近窗口内尚未回复的帖子，并持续补充新帖。"""
        cat_key = s._lottery_monitor_category_key(cat)
        seen_keys = s.lottery_monitor_seen.setdefault(cat_key, set())

        keyed_topics = []
        for topic in topics or []:
            key = s._topic_history_key(topic)
            if not key:
                continue
            keyed_topics.append((key, topic))

        include_existing = bool(s.cfg.get("lottery_monitor_include_existing", True))
        if cat_key not in s.lottery_monitor_bootstrapped:
            s.lottery_monitor_bootstrapped.add(cat_key)
            if include_existing:
                recent_window = _describe_recent_window(s.cfg.get("recent_days", 2))
                s.lg(
                    f"[抽奖模式] 首轮将扫描{recent_window}"
                    "尚未回复的帖子（包含启动前已有帖子）"
                )
            else:
                seen_keys.update(key for key, _ in keyed_topics)
                s._save_lottery_monitor_state()
                s.lg(
                    f"[抽奖模式] 已建立新帖监控基线：当前 {len(keyed_topics)} 个帖子视为存量，后续仅处理新发帖子"
                )
                return 0

        candidate_topics = []
        history_skipped = 0
        for key, topic in keyed_topics:
            if key in seen_keys:
                continue
            if s._topic_replied_in_history(topic):
                history_skipped += 1
                seen_keys.add(key)
                continue
            candidate_topics.append(topic)

        if history_skipped:
            s.lg(f"[抽奖模式] 已排除跨运行已回复帖子 {history_skipped} 个")

        if not candidate_topics:
            s.lg("该板块暂无待处理帖子")
            return 0

        candidate_topics = s._sort_topics_by_newness(candidate_topics)

        # 兼容旧“纯新帖监控”日志；当前默认语义是补扫最近窗口。
        if include_existing:
            s.lg(f"[抽奖模式] 待处理候选帖子 {len(candidate_topics)} 个")
        else:
            s.lg(f"[抽奖模式] 检测到新帖子 {len(candidate_topics)} 个")

        filtered_topics = s._filter_topics_for_ai_reply(candidate_topics)
        candidate_keys = {
            s._topic_history_key(topic)
            for topic in candidate_topics
            if s._topic_history_key(topic)
        }
        filtered_keys = {
            s._topic_history_key(topic)
            for topic in filtered_topics
            if s._topic_history_key(topic)
        }
        for key, _topic in keyed_topics:
            if key in seen_keys:
                continue
            if key in candidate_keys and key not in filtered_keys:
                seen_keys.add(key)

        if s.enable_reply and _effective_ai_reply_mode(s.enable_reply, s.ai_mode_override) != "off":
            if not filtered_topics:
                s._save_lottery_monitor_state()
                s.lg("该板块暂无可用于通用 AI 回复的新帖子（抽奖/福利类已屏蔽）")
                return 0
            candidate_topics = filtered_topics

        max_per_category = max(
            1,
            int(s.cfg.get("ai_reply_max_per_run") or s.cfg.get("max_topics_per_category", 5)),
        )
        selected = candidate_topics[:max_per_category]
        if len(candidate_topics) > len(selected):
            s.lg(
                f"[抽奖模式] 待处理帖子超过单轮上限，本次先处理最新 {len(selected)} 个，剩余将在后续检查继续尝试"
            )
        s.lg(f"[抽奖模式] 本轮准备处理 {len(selected)} 个帖子")

        browsed = s._browse_selected_topics(selected, seen_keys=seen_keys)
        s._save_lottery_monitor_state()
        return browsed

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
            import json
            with open(s.cookies_path, "r", encoding="utf-8") as f:
                raw_cookies = json.load(f)

            domain = urlparse(s.cfg["base"]).netloc or "linux.do"

            if isinstance(raw_cookies, dict):
                cookies = [
                    {"name": name, "value": value, "domain": domain, "path": "/"}
                    for name, value in raw_cookies.items()
                    if value is not None and value != ""
                ]
            elif isinstance(raw_cookies, list):
                cookies = raw_cookies
            else:
                return False

            blocked_names = {"email", "destination_url", "sso_destination_url"}
            cookies = [c for c in cookies if c.get("name") not in blocked_names]

            if not cookies:
                return False

            s.pg.get(f"https://{domain}")
            time.sleep(2)
            s.pg.add_cookies(cookies)
            s.pg.get(f"https://{domain}")
            time.sleep(3)

            user_ele = s.pg.ele("#current-user", timeout=3)
            if user_ele:
                s.lg("已通过 cookies.json 复用登录态")
                return True
            s.lg("cookies.json 已注入，但未检测到有效登录态；已跳过本次 Cookie 复用")
            s._clear_stale_auth_cookies()
        except Exception as e:
            s.lg(f"Cookie 复用失败: {e}")
            s._clear_stale_auth_cookies()
        return False

    def _reuse_existing_session(s, allow_latest_probe=False):
        if not profile_has_browser_state(s.profile_dir):
            return False

        s.lg("检测到已有浏览器状态，尝试复用...")
        candidates = []
        try:
            current_url = (s.pg.url or "").strip()
        except Exception:
            current_url = ""

        if current_url.startswith(s.cfg["base"].rstrip("/")):
            candidates.append((current_url, "当前页登录态检查"))

        base_url = s.cfg["base"].rstrip("/")
        if not any(url.rstrip("/") == base_url for url, _ in candidates):
            candidates.append((base_url, "首页登录态检查"))

        if allow_latest_probe:
            latest_url = base_url + "/latest"
            if not any(url.rstrip("/") == latest_url for url, _ in candidates):
                candidates.append((latest_url, "最新页登录态检查"))

        for url, reason in candidates:
            if not s._safe_get(url, reason=reason, retries=2, strict_challenge_check=True):
                continue
            user_ele = s.pg.ele("#current-user", timeout=3)
            if user_ele:
                s.lg(f"已复用现有登录态（来源: {reason}）")
                return True
        return False

    def _clear_stale_auth_cookies(s):
        """清理可能干扰手动登录的旧认证 Cookie，保留 cf_clearance。"""
        if not s.pg or not getattr(s.pg, "driver", None):
            return []

        stale_cookie_names = {
            "_t",
            "_forum_session",
            "email",
            "destination_url",
            "sso_destination_url",
        }
        deleted = []
        try:
            for cookie in s.pg.cookies() or []:
                name = (cookie or {}).get("name")
                if name in stale_cookie_names:
                    try:
                        s.pg.delete_cookie(name)
                        deleted.append(name)
                    except Exception:
                        continue
        except Exception as e:
            s.lg(f"清理旧认证 Cookie 失败: {e}")
            return []

        if deleted:
            deleted = sorted(set(deleted))
            s.lg(
                "已清理可能干扰手动登录的旧认证 Cookie: "
                + ", ".join(deleted)
            )
        return deleted

    def _clear_stale_login_storage(s):
        """清理可能导致登录页反复弹“您已退出”的站内存储残留。"""
        if not s.pg:
            return False

        try:
            cleared = s.pg.run_js(
                """
                return (function() {
                    const removed = [];
                    try {
                        const localKeys = Object.keys(window.localStorage || {});
                        for (const key of localKeys) {
                            if (
                                /destination|logout|currentUser|ember_simple_auth|discourse/i.test(key)
                            ) {
                                window.localStorage.removeItem(key);
                                removed.push("local:" + key);
                            }
                        }
                    } catch (e) {}

                    try {
                        const sessionKeys = Object.keys(window.sessionStorage || {});
                        for (const key of sessionKeys) {
                            if (
                                /destination|logout|currentUser|ember_simple_auth|discourse/i.test(key)
                            ) {
                                window.sessionStorage.removeItem(key);
                                removed.push("session:" + key);
                            }
                        }
                    } catch (e) {}

                    return removed;
                })();
                """
            )
            cleared = list(cleared or [])
            if cleared:
                s.lg("已清理可能干扰手动登录的站内存储: " + ", ".join(cleared[:8]))
            return True
        except Exception as e:
            s.lg(f"清理站内登录存储失败: {e}")
            return False

    def _prepare_manual_login_state(s):
        """仅在确认无法复用旧会话、即将手动登录时，清理脏认证态。"""
        s._clear_stale_auth_cookies()
        s._clear_stale_login_storage()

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
        headless = bool(s.cfg.get("headless", False))
        for attempt in range(max_retries):
            try:
                if headless:
                    screen_height = 900
                else:
                    # 设置浏览器窗口大小为屏幕高度
                    import tkinter as tk

                    root = tk.Tk()
                    screen_height = root.winfo_screenheight()
                    root.destroy()

                # 设置窗口大小：宽度1200，高度为屏幕高度
                s.lg(f"设置浏览器窗口大小: 1200x{screen_height}")

                s.pg = create_browser_page(
                    headless=headless,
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

    def _sync_cookies_to_api_client(s):
        """登录成功后，将浏览器 cookie 同步到 API 客户端的 cookies.json。

        Web Admin 的 watch runtime 通过 LinuxDoAPIClient 发 HTTP 请求，
        它从 {user_data_dir}/cookies.json 读取 cookie。GUI 用 Chrome profile
        维持登录态，两者不共享。此方法在登录成功后自动桥接。
        """
        if not s.pg:
            return
        try:
            browser_cookies = s.pg.cookies()
            if not browser_cookies:
                return
            # 转为 {name: value} 格式，与 CookieManager.load_cookies 兼容
            cookie_dict = {}
            for c in browser_cookies:
                name = c.get("name")
                value = c.get("value")
                if name and value:
                    cookie_dict[name] = value

            if not cookie_dict.get("cf_clearance") and not cookie_dict.get("_t"):
                return  # 没有关键 cookie，跳过

            import json
            api_cookie_path = Path(os.environ.get("USER_DATA_DIR_PATH", "./dev_data/user_data")) / "cookies.json"
            api_cookie_path.parent.mkdir(parents=True, exist_ok=True)
            with open(api_cookie_path, "w", encoding="utf-8") as f:
                json.dump(cookie_dict, f, ensure_ascii=False, indent=2)
            s.lg(f"[Cookie 同步] 已同步 {len(cookie_dict)} 个 cookie 到 API 客户端: {api_cookie_path}")
        except Exception as e:
            s.lg(f"[Cookie 同步] 失败: {e}")

    def check_login(s, wait_for_login=True, max_wait=600, check_interval=15):
        """
        检查登录状态
        wait_for_login: 是否等待用户登录
        max_wait: 最大等待时间（秒）
        check_interval: 检查间隔（秒）
        """
        s.lg("检查登录...")
        if s._reuse_existing_session(allow_latest_probe=False):
            s._sync_cookies_to_api_client()
            return True

        if s._reuse_cookie_session():
            s._sync_cookies_to_api_client()
            return True

        if wait_for_login:
            # 只有在 profile / cookies 都无法复用时，才清理脏认证态后进入手动登录。
            # 这样既尽量保留可复用登录态，又避免卡在“您已退出”弹窗循环。
            s._prepare_manual_login_state()
            login_url = s.cfg["base"].rstrip("/") + "/login"
            if s._safe_get(login_url, reason="登录页加载", retries=2, strict_challenge_check=False):
                s.lg("已打开登录页，请在浏览器中手动完成登录")
            elif not s._safe_get(
                s.cfg["base"], reason="首页登录态检查", retries=2, strict_challenge_check=False
            ):
                return False
        else:
            if not s._safe_get(
                s.cfg["base"], reason="首页登录态检查", retries=2, strict_challenge_check=False
            ):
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
                    s._sync_cookies_to_api_client()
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

                // 获取用户名（从 card-subtitle 中提取）
                const subtitle = document.querySelector('.card-subtitle');
                if (subtitle) {
                    const text = subtitle.textContent;
                    const match = text.match(/@([^\\s·]+)/);
                    if (match) {
                        result.username = match[1];
                    }
                }

                // 获取下一级要求（从 card-title 中提取）
                const cardTitle = document.querySelector('.card-title');
                if (cardTitle) {
                    const text = cardTitle.textContent;
                    const match = text.match(/信任级别\\s*(\\d+)/);
                    if (match) {
                        result.nextLevel = match[1];
                        // 当前等级 = 目标等级 - 1
                        result.level = String(parseInt(match[1]) - 1);
                    }
                }

                // 获取活跃程度数据（tl3-ring 结构）
                const rings = document.querySelectorAll('.tl3-ring');
                rings.forEach(ring => {
                    const label = ring.querySelector('.tl3-ring-label');
                    const current = ring.querySelector('.tl3-ring-current');
                    const target = ring.querySelector('.tl3-ring-target');

                    if (label && current && target) {
                        const name = label.textContent.trim();
                        const currentVal = current.textContent.trim();
                        const targetVal = target.textContent.replace('/', '').trim();

                        result.requirements.push({
                            name: name,
                            current: currentVal,
                            required: targetVal
                        });
                    }
                });

                // 获取互动参与数据（tl3-bar 结构）
                const bars = document.querySelectorAll('.tl3-bar-item');
                bars.forEach(bar => {
                    const label = bar.querySelector('.tl3-bar-label');
                    const nums = bar.querySelector('.tl3-bar-nums');

                    if (label && nums) {
                        const name = label.textContent.trim();
                        const numsText = nums.textContent.trim();
                        const match = numsText.match(/(\\d+)\\/(\\d+)/);

                        if (match) {
                            result.requirements.push({
                                name: name,
                                current: match[1],
                                required: match[2]
                            });
                        }
                    }
                });

                // 获取合规记录数据（tl3-quota 结构）
                const quotas = document.querySelectorAll('.tl3-quota-card');
                quotas.forEach(quota => {
                    const label = quota.querySelector('.tl3-quota-label');
                    const nums = quota.querySelector('.tl3-quota-nums');

                    if (label && nums) {
                        const name = label.textContent.trim();
                        const numsText = nums.textContent.trim();
                        const match = numsText.match(/(\\d+)\\s*\\/\\s*(\\d+)/);

                        if (match) {
                            result.requirements.push({
                                name: name,
                                current: match[1],
                                required: match[2]
                            });
                        }
                    }
                });

                // 获取禁言/封禁数据（tl3-veto 结构）
                const vetos = document.querySelectorAll('.tl3-veto-item');
                vetos.forEach(veto => {
                    const label = veto.querySelector('.tl3-veto-label');
                    const value = veto.querySelector('.tl3-veto-value');

                    if (label && value) {
                        const name = label.textContent.trim();
                        const currentVal = value.textContent.trim();

                        result.requirements.push({
                            name: name,
                            current: currentVal,
                            required: '0'
                        });
                    }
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

        recent_days = _coerce_recent_window_days(s.cfg.get("recent_days", 30), 30.0, 0.0)
        ai_mode = _effective_ai_reply_mode(s.enable_reply, s.ai_mode_override)
        if s.enable_reply and ai_mode != "off":
            topics = s._fetch_category_topics_by_created_at(cat, recent_days)
            if topics is None:
                recent_window = _describe_recent_window(recent_days, by_created=True)
                s.lg(
                    f"[抽奖模式] 板块 JSON 获取失败，已跳过该板块（为保证只看{recent_window}的帖子，不回退活跃时间过滤）"
                )
                return []
            return topics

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

        # 使用JS获取帖子 - 优先获取未读话题（带小蓝点）
        topics = s.pg.run_js("""
        function getTopics(maxRecentDays) {
            const now = Date.now();
            const maxAgeMs = maxRecentDays > 0 ? maxRecentDays * 24 * 60 * 60 * 1000 : 0;
            const rows = document.querySelectorAll('tr.topic-list-item');
            const unreadTopics = [];  // 未读话题（带小蓝点）
            const readTopics = [];    // 已读话题（无小蓝点）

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
                    const newTopicBadge = row.querySelector('.badge.badge-notification.new-topic');

                    // 跳过置顶帖
                    if (href && title && !row.classList.contains('pinned')) {
                        if (maxAgeMs && ts && (now - ts > maxAgeMs)) {
                            return;
                        }
                        const topicData = {
                            url: href,
                            title: title,
                            id: topicId,
                            last_activity_ts: ts,
                            isUnread: !!newTopicBadge
                        };

                        if (newTopicBadge) {
                            unreadTopics.push(topicData);
                        } else {
                            readTopics.push(topicData);
                        }
                    }
                }
            });

            // 优先返回未读话题，如果没有未读的再返回已读的
            return {
                unread: unreadTopics,
                read: readTopics,
                all: [...unreadTopics, ...readTopics]
            };
        }
        return getTopics(__RECENT_DAYS__);
        """.replace("__RECENT_DAYS__", str(recent_days)))

        if topics:
            unread_count = len(topics.get("unread", []))
            read_count = len(topics.get("read", []))
            s.lg(f"找到 {unread_count} 个未读话题，{read_count} 个已读话题")

            # 优先返回未读话题，如果未读话题少于3个，补充一些已读话题
            unread = topics.get("unread", [])
            read = topics.get("read", [])

            if unread:
                s.lg(f"优先浏览 {len(unread)} 个未读话题")
                # 如果未读话题较少，可以补充一些已读话题
                if len(unread) < 3 and read:
                    s.lg(f"未读话题较少，补充 {min(3, len(read))} 个已读话题")
                    return unread + read[:3]
                return unread
            else:
                s.lg("没有未读话题，浏览已读话题")
                return read

        return []

    def _fetch_category_topics_by_created_at(s, cat, recent_days):
        """抽奖 AI 模式：通过当前浏览器会话抓取板块 JSON，并按创建时间过滤。"""
        if not s.pg:
            return None
        category_path = str(cat.get("u") or "").strip()
        if not category_path:
            return None
        try:
            result = s.pg.run_js(
                """
                return (function() {
                    const categoryPath = (__CATEGORY_PATH__ || '').replace(/\\/$/, '');
                    const maxRecentDays = __RECENT_DAYS__;
                    const maxPages = __MAX_PAGES__;
                    const now = Date.now();
                    const maxAgeMs = maxRecentDays > 0 ? maxRecentDays * 24 * 60 * 60 * 1000 : 0;
                    const appendParam = (url, name, value) => {
                        return url + (url.includes('?') ? '&' : '?') +
                            encodeURIComponent(name) + '=' + encodeURIComponent(value);
                    };
                    const appendPage = (url, page) => {
                        let nextUrl = appendParam(url, '_monitor_ts', String(Date.now()) + '_' + page);
                        if (!page) {
                            return nextUrl;
                        }
                        return appendParam(nextUrl, 'page', page);
                    };
                    const parseTopics = (data) => {
                        const sourceTopics = (((data || {}).topic_list || {}).topics || []);
                        return sourceTopics
                            .filter(topic => !topic.pinned)
                            .map(topic => {
                                const createdTs = Date.parse(topic.created_at || '') || 0;
                                const lastActivityTs = Date.parse(topic.last_posted_at || topic.bumped_at || '') || 0;
                                const postsCount = parseInt(topic.posts_count || 0, 10) || 0;
                                const topicId = parseInt(topic.id || 0, 10) || 0;
                                const title = String(topic.title || '').trim();
                                const url = topic.slug ? `/t/${topic.slug}/${topicId}` : `/t/${topicId}`;
                                return {
                                    url,
                                    title,
                                    id: topicId,
                                    created_ts: createdTs,
                                    last_activity_ts: lastActivityTs,
                                    posts_count: postsCount
                                };
                            })
                            .filter(topic => topic.url && topic.title);
                    };
                    const fetchJson = (url) => {
                        const xhr = new XMLHttpRequest();
                        xhr.open('GET', url, false);
                        xhr.setRequestHeader('Accept', 'application/json');
                        xhr.setRequestHeader('Cache-Control', 'no-cache');
                        xhr.setRequestHeader('Pragma', 'no-cache');
                        xhr.send(null);
                        if (xhr.status < 200 || xhr.status >= 300) {
                            return { ok: false, error: 'HTTP ' + xhr.status, requestUrl: url };
                        }
                        const data = JSON.parse(xhr.responseText || '{}');
                        return { ok: true, data, requestUrl: url };
                    };

                    const candidates = [
                        {
                            label: '板块JSON(created)',
                            baseUrl: categoryPath + '.json?order=created',
                            orderedByCreated: true
                        },
                        {
                            label: '板块JSON(l/latest created)',
                            baseUrl: categoryPath + '/l/latest.json?order=created',
                            orderedByCreated: true
                        },
                        {
                            label: '板块JSON(latest)',
                            baseUrl: categoryPath + '.json',
                            orderedByCreated: false
                        },
                        {
                            label: '板块JSON(l/latest)',
                            baseUrl: categoryPath + '/l/latest.json',
                            orderedByCreated: false
                        }
                    ];

                    let lastError = null;
                    for (const candidate of candidates) {
                        try {
                            const collected = [];
                            const seenIds = new Set();
                            let fetchedPages = 0;
                            for (let page = 0; page < maxPages; page += 1) {
                                const pageUrl = appendPage(candidate.baseUrl, page);
                                const pageResult = fetchJson(pageUrl);
                                if (!pageResult.ok) {
                                    if (page === 0) {
                                        lastError = pageResult.error;
                                        fetchedPages = 0;
                                    }
                                    break;
                                }

                                const pageTopics = parseTopics(pageResult.data);
                                fetchedPages += 1;
                                if (!pageTopics.length) {
                                    break;
                                }

                                let pageHasRecent = false;
                                let pageNewestCreatedTs = 0;
                                for (const topic of pageTopics) {
                                    const createdTs = topic.created_ts || 0;
                                    if (createdTs > pageNewestCreatedTs) {
                                        pageNewestCreatedTs = createdTs;
                                    }
                                    if (maxAgeMs && (!createdTs || now - createdTs > maxAgeMs)) {
                                        continue;
                                    }
                                    pageHasRecent = true;
                                    if (!seenIds.has(topic.id)) {
                                        seenIds.add(topic.id);
                                        collected.push(topic);
                                    }
                                }

                                if (candidate.orderedByCreated && maxAgeMs && pageNewestCreatedTs && (now - pageNewestCreatedTs > maxAgeMs)) {
                                    break;
                                }
                                if (!candidate.orderedByCreated && page > 0 && !pageHasRecent) {
                                    break;
                                }
                            }

                            if (fetchedPages > 0) {
                                collected.sort((a, b) => (b.posts_count || 0) - (a.posts_count || 0));
                                return {
                                    ok: true,
                                    source: candidate.label,
                                    pages: fetchedPages,
                                    topics: collected
                                };
                            }
                        } catch (error) {
                            lastError = String(error);
                        }
                    }

                    return {
                        ok: false,
                        error: lastError || 'no_json_candidate_succeeded'
                    };
                })();
                """
                .replace("__CATEGORY_PATH__", json.dumps(category_path, ensure_ascii=False))
                .replace("__RECENT_DAYS__", str(recent_days))
                .replace("__MAX_PAGES__", "6")
            )
        except Exception as e:
            s.lg(f"[抽奖模式] 板块 JSON 抓取异常: {e}")
            return None

        if not isinstance(result, dict) or not result.get("ok"):
            if isinstance(result, dict) and result.get("error"):
                s.lg(f"[抽奖模式] 板块 JSON 抓取失败: {result.get('error')}")
            return None

        topics = result.get("topics") or []
        newest_topic = None
        if topics:
            newest_topic = max(
                topics,
                key=lambda item: (
                    int(item.get("created_ts") or 0),
                    int(item.get("id") or 0),
                ),
            )
        newest_desc = ""
        if newest_topic:
            newest_created_ts = int(newest_topic.get("created_ts") or 0)
            newest_created = ""
            if newest_created_ts > 0:
                newest_created = datetime.fromtimestamp(newest_created_ts / 1000).strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
            newest_desc = (
                f"，最新ID {newest_topic.get('id')}"
                f"{' / ' + newest_created if newest_created else ''}"
            )
        recent_window = _describe_recent_window(recent_days, by_created=True)
        s.lg(
            f"[抽奖模式] 已按{recent_window}获取帖子"
            f"（来源: {result.get('source') or '板块JSON'}，页数 {result.get('pages') or 0}，"
            f"命中 {len(topics)} 个{newest_desc}）"
        )
        return topics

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

    def _get_visible_reply_count(s):
        """返回当前页面已加载的回复数（不含主帖）。"""
        try:
            count = s.pg.run_js("""
            const nodes = Array.from(document.querySelectorAll(
                'article.topic-post[data-post-number], article.onscreen-post[data-post-number]'
            ));
            const replyNumbers = new Set(
                nodes
                  .map((node) => parseInt(node.getAttribute('data-post-number') || '', 10))
                  .filter((num) => Number.isFinite(num) && num > 1)
            );
            return replyNumbers.size;
            """)
            return max(0, int(count or 0))
        except Exception:
            return 0

    def _get_ai_context_reply_target(s):
        """返回 AI 生成前至少需要加载的回复数。"""
        try:
            configured_target = int(s.cfg.get("ai_context_reply_target", 0) or 0)
            if configured_target > 0:
                return configured_target
        except Exception:
            pass

        if _get_linuxdo_settings is not None:
            try:
                ai_settings = _get_linuxdo_settings().ai_reply
                return max(
                    int(ai_settings.context_replies or 0),
                    int(ai_settings.min_existing_replies or 0),
                )
            except Exception:
                pass

        if AI_CFG is not None:
            try:
                return max(
                    int(getattr(AI_CFG, "ai_reply_context_replies", 0) or 0),
                    int(getattr(AI_CFG, "ai_reply_min_existing_replies", 0) or 0),
                )
            except Exception:
                pass

        return 0

    def _get_lottery_detector(s):
        """返回 GUI 当前运行时使用的抽奖帖识别器。"""
        if s.ai_reply_manager and getattr(s.ai_reply_manager, "lottery_detector", None):
            return s.ai_reply_manager.lottery_detector
        if s._lottery_detector is not None:
            return s._lottery_detector
        if LotteryPostDetector is None:
            return None

        keywords = (s.cfg.get("ai_reply_keywords") or "").strip()
        exclude_keywords = (s.cfg.get("ai_reply_exclude_keywords") or "").strip()
        if _get_linuxdo_settings is not None:
            try:
                if not keywords:
                    keywords = (_get_linuxdo_settings().ai_reply.keywords or "").strip()
                if not exclude_keywords:
                    exclude_keywords = (
                        getattr(_get_linuxdo_settings().ai_reply, "exclude_keywords", "") or ""
                    ).strip()
            except Exception:
                if not keywords:
                    keywords = ""
                if not exclude_keywords:
                    exclude_keywords = ""
        if not keywords and AI_CFG is not None:
            keywords = (getattr(AI_CFG, "ai_reply_keywords", "") or "").strip()
        if not keywords:
            return None

        try:
            s._lottery_detector = LotteryPostDetector(
                keywords,
                exclude_keywords=exclude_keywords,
            )
        except Exception as e:
            s.lg(f"初始化抽奖帖子识别器失败: {e}")
            s._lottery_detector = None
        return s._lottery_detector

    def _filter_topics_for_ai_reply(s, topics):
        """通用 AI 回复开启时，排除抽奖/赠送/福利活动类帖子。"""
        ai_mode = _effective_ai_reply_mode(s.enable_reply, s.ai_mode_override)
        if not s.enable_reply or ai_mode == "off":
            return list(topics or [])

        detector = s._get_lottery_detector()
        if detector is None:
            return list(topics or [])

        kept = []
        excluded = 0
        for topic in topics or []:
            title = (topic.get("title") or "").strip()
            if not title:
                continue
            if detector.is_lottery_post(title):
                excluded += 1
                topic["_excluded_lottery_keywords"] = detector.get_matched_keywords(title)
                continue
            kept.append(dict(topic))

        s.lg(
            f"[通用AI] 标题筛选：候选 {len(topics or [])} 个，"
            f"已屏蔽命中抽奖/福利关键词 {excluded} 个，保留 {len(kept)} 个"
        )
        return kept

    def _describe_ai_skip_reason(s, reason):
        """把内部 skip reason 映射成更易读的 GUI 日志。"""
        reason_map = {
            "not_lottery": "标题未命中抽奖关键词",
            "excluded_lottery_topic": "命中抽奖/福利关键词，通用回复已屏蔽",
            "content_filtered": "内容未通过抽奖/回复条件校验",
            "rate_limited": "触发回复间隔限制",
            "max_replies_reached": "已达到本轮最大回复数",
            "author_filtered": "楼主命中过滤规则",
            "generate_failed": "生成草稿失败",
            "no_existing_replies": "主题没有现成回复可供模仿",
            "insufficient_replies": "现有回复数不足",
            "empty_ai_reply": "AI 未返回有效内容",
            "empty_reply_content": "生成内容为空",
            "reply_too_short": "生成内容少于最小字数",
            "reply_too_short_after_sanitization": "清洗后内容少于最小字数",
            "reply_contains_forbidden_pattern": "生成内容命中过滤词",
            "reply_too_generic": "生成内容过于空泛",
            "reply_not_lottery_relevant": "生成内容未命中抽奖/福利语义",
            "reply_generation_timeout": "AI 生成超时",
            "reply_generation_failed": "AI 调用失败",
            "reply_generation_invalid_response": "AI 返回内容无效",
            "reply_generation_content_filtered": "AI 响应被模型安全策略拦截",
            "reply_generation_quota_exceeded": "AI 配额或频率超限",
            "config_invalid": "AI 配置无效",
        }
        return reason_map.get(reason, reason or "unknown")

    def _format_ai_skip_reason(s, reason, manager=None):
        """补充后端/模型/失败摘要，避免 GUI 只显示笼统的“AI 失败”或“配额超限”。

        仅对生成链路失败追加上下文，普通 gate 仍保持简洁。
        """
        summary = s._describe_ai_skip_reason(reason)
        if reason not in {
            "reply_generation_failed",
            "reply_generation_timeout",
            "reply_generation_invalid_response",
            "reply_generation_content_filtered",
            "reply_generation_quota_exceeded",
            "config_invalid",
            "generate_failed",
        }:
            if reason == "content_filtered" and manager is not None:
                detail = (getattr(manager, "last_review_detail", "") or "").strip()
                if detail and detail != reason:
                    return f"{summary}；{detail}"
            return summary

        backend = getattr(AI_CFG, "ai_backend", "") if AI_CFG is not None else ""
        model_name = getattr(AI_CFG, "ai_model_name", "") if AI_CFG is not None else ""
        detail = ""
        if manager is not None:
            detail = (getattr(manager, "last_generate_failure_detail", "") or "").strip()
        if detail:
            detail = detail.splitlines()[0].strip()
            if len(detail) > 120:
                detail = detail[:117] + "..."

        parts = [summary]
        if backend or model_name:
            parts.append(f"backend={backend or 'unknown'} model={model_name or 'unknown'}")
        if detail:
            parts.append(detail)
        return "；".join(parts)

    def _should_retry_ai_skip(s, reason, manager=None):
        """判断当前跳过/失败是否应在后续监控轮次继续尝试同一帖子。"""
        reason = str(reason or "").strip()
        if not reason:
            return False

        retryable_reasons = {
            "rate_limited",
            "max_replies_reached",
            "generate_failed",
            "empty_ai_reply",
            "empty_reply_content",
            "reply_too_short",
            "reply_too_short_after_sanitization",
            "reply_contains_forbidden_pattern",
            "reply_too_generic",
            "reply_not_lottery_relevant",
            "reply_generation_timeout",
            "reply_generation_failed",
            "reply_generation_invalid_response",
            "reply_generation_content_filtered",
            "reply_generation_quota_exceeded",
        }
        if reason in retryable_reasons:
            return True

        if reason != "content_filtered" or manager is None:
            return False

        manager_review_reason = (getattr(manager, "last_review_reason", "") or "").strip()
        return manager_review_reason in {"insufficient_replies", "no_existing_replies"}

    def _fetch_topic_payload_via_browser_session(s, topic_id):
        """使用当前浏览器会话抓取主题 JSON，避免单独 API 客户端与浏览器态漂移。"""
        if topic_id <= 0 or not s.pg:
            return None

        try:
            payload = s.pg.run_js(
                f"""
            return (function() {{
                function htmlToText(html) {{
                    if (!html) return "";
                    const div = document.createElement("div");
                    div.innerHTML = html;
                    return (div.innerText || div.textContent || "").trim();
                }}

                try {{
                    const xhr = new XMLHttpRequest();
                    xhr.open("GET", "/t/{topic_id}.json", false);
                    xhr.setRequestHeader("Accept", "application/json");
                    xhr.send(null);

                    if (xhr.status < 200 || xhr.status >= 300) {{
                        return {{
                            ok: false,
                            status: xhr.status,
                            error: (xhr.responseText || "").slice(0, 200)
                        }};
                    }}

                    const data = JSON.parse(xhr.responseText || "{{}}");
                    const stream = (data.post_stream && Array.isArray(data.post_stream.posts))
                        ? data.post_stream.posts
                        : [];
                    const totalPostsCount =
                        parseInt(data.posts_count || 0, 10) ||
                        ((data.post_stream && Array.isArray(data.post_stream.stream))
                            ? data.post_stream.stream.length
                            : stream.length);

                    const posts = stream.map((post) => {{
                        return {{
                            post_number: parseInt(post.post_number || 0, 10) || 0,
                            user_id: parseInt(post.user_id || 0, 10) || 0,
                            username: (post.username || "").replace(/^@/, "").trim(),
                            content: htmlToText(post.cooked || ""),
                            created_at: (post.created_at || "").trim()
                        }};
                    }}).filter((post) => post.content);

                    return {{
                        ok: true,
                        topic_id: parseInt(data.id || 0, 10) || {topic_id},
                        title: (data.title || "").trim(),
                        total_posts_count: totalPostsCount,
                        posts: posts
                    }};
                }} catch (e) {{
                    return {{ ok: false, error: String(e) }};
                }}
            }})();
            """
            )
            return payload if isinstance(payload, dict) else None
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _log_ai_context_reply_preview(s, replies, source, target_replies=0):
        """记录 AI 上下文实际抓取到的回复内容预览。"""
        total = len(replies or [])
        requested = max(int(target_replies or 0), 0)
        if requested > 0:
            preview_limit = min(total, requested)
            s.lg(
                f"[AI 上下文][{source}] 主题共提取到 {total} 条回复，"
                f"本次用于 AI 上下文 {preview_limit} 条"
            )
        else:
            preview_limit = min(total, 3)
            s.lg(f"[AI 上下文][{source}] 共抓取到 {total} 条回复")
        if preview_limit <= 0:
            return

        preview_items = list(replies[-preview_limit:])
        s.lg(f"[AI 上下文][{source}] 预览最近 {preview_limit} 条回复：")
        for idx, item in enumerate(preview_items, 1):
            if isinstance(item, dict):
                post_number = int(item.get("post_number") or 0)
                username = (item.get("username") or "").strip() or "未知用户"
                content = (item.get("content") or "").strip()
            else:
                post_number = int(getattr(item, "post_number", 0) or 0)
                username = (getattr(item, "username", "") or "").strip() or "未知用户"
                content = (getattr(item, "content", "") or "").strip()

            content = re.sub(r"\s+", " ", content)
            if len(content) > 120:
                content = content[:117] + "..."

            prefix = f"#{post_number}" if post_number > 0 else f"第{idx}条"
            s.lg(f"[AI 上下文][{source}] {prefix} @{username}: {content}")

    def _scroll_page_for_ai_context(s, topic, target_replies):
        """滚动到够 AI 生成所需上下文就停，避免完整爬楼。"""
        if target_replies <= 0:
            return s.scroll_page(quick_mode=True)

        topic_id = s._extract_topic_id(topic)
        browser_payload = s._fetch_topic_payload_via_browser_session(topic_id)
        if isinstance(browser_payload, dict) and browser_payload.get("ok"):
            posts = browser_payload.get("posts") or []
            extracted_reply_items = [
                item
                for item in posts
                if int(item.get("post_number") or 0) > 1 and (item.get("content") or "").strip()
            ]
            extracted_replies = len(extracted_reply_items)
            total_reply_count = max(
                0, int(browser_payload.get("total_posts_count") or 0) - 1
            )
            s.lg(
                "[AI 上下文] 已通过浏览器会话获取主题 JSON："
                f"已提取回复 {extracted_replies}，主题总回复 {total_reply_count}，跳过滚动采集"
            )
            s._log_ai_context_reply_preview(
                extracted_reply_items,
                source="浏览器会话JSON",
                target_replies=target_replies,
            )
            return 0
        elif isinstance(browser_payload, dict) and browser_payload:
            error = browser_payload.get("error") or f"HTTP {browser_payload.get('status')}"
            s.lg(f"[AI 上下文] 浏览器会话 JSON 获取失败，回退滚动采集：{error}")

        floor_info = s.get_floor_info()
        if not floor_info:
            s.lg("⚠ 无法获取楼层信息，AI 上下文采集降级为快速浏览")
            return s.scroll_page(quick_mode=True)

        total_floors = floor_info["total"]
        start_floor = floor_info["current"]
        current_floor = start_floor
        last_floor = start_floor
        scroll_count = 0
        stuck_count = 0
        visible_replies = max(s._get_visible_reply_count(), max(0, start_floor - 1))

        s.lg(
            f"[AI 上下文] 目标回复数: {target_replies}，当前已加载: {visible_replies}，"
            f"开始楼层: {start_floor}/{total_floors}"
        )

        while current_floor < total_floors and s.run:
            if visible_replies >= target_replies:
                break

            if s._check_target_reached():
                s.lg("已达到目标，停止 AI 上下文采集")
                s.run = False
                break

            time.sleep(random.uniform(1.2, 2.2))
            s.pg.run_js(f"window.scrollBy(0, {random.randint(500, 900)})")
            scroll_count += 1
            time.sleep(0.4)

            floor_info = s.get_floor_info()
            if floor_info:
                current_floor = floor_info["current"]
                if current_floor > last_floor:
                    floors_climbed = current_floor - last_floor
                    s.stats["floors"] += floors_climbed
                    last_floor = current_floor
                    if s.update_progress:
                        s.update_progress(s.stats)
                    s._update_countdown_display()
                    stuck_count = 0
                else:
                    stuck_count += 1
                    if stuck_count >= 3:
                        s.pg.run_js("window.scrollBy(0, 1200)")
                        time.sleep(0.8)
                        stuck_count = 0

            visible_replies = max(
                s._get_visible_reply_count(),
                max(0, current_floor - 1),
            )
            s.lg(
                f"[AI 上下文] 滚动 #{scroll_count} → 当前楼层 {current_floor}/{total_floors}，"
                f"已加载回复 {visible_replies}/{target_replies}"
            )

            if scroll_count >= 30:
                s.lg("[AI 上下文] 达到最大采集滚动次数，停止")
                break

        floors_climbed_total = current_floor - start_floor
        s.lg(
            f"[AI 上下文] 完成: 从 {start_floor} 爬到 {current_floor}，"
            f"共爬 {floors_climbed_total} 层，已加载回复 {visible_replies}"
        )
        return floors_climbed_total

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

    def _wait_for_reply_editor(s, timeout_seconds=8.0, interval_seconds=0.25):
        """等待回复编辑器出现。"""
        deadline = time.time() + max(float(timeout_seconds or 0), 0.1)
        poll_interval = max(float(interval_seconds or 0), 0.05)

        while time.time() < deadline:
            try:
                editor_ready = bool(
                    s.pg.run_js("""
                    return !!document.querySelector(
                        '#reply-control.open textarea, '
                        + '#reply-control textarea, '
                        + '#reply-control .d-editor-input, '
                        + 'textarea.d-editor-input'
                    );
                    """)
                )
            except Exception:
                editor_ready = False

            if editor_ready:
                return True
            time.sleep(poll_interval)
        return False

    def _wait_for_reply_submit_ready(s, timeout_seconds=5.0, interval_seconds=0.25):
        """等待回复提交按钮可点击，返回命中的 selector。"""
        deadline = time.time() + max(float(timeout_seconds or 0), 0.1)
        poll_interval = max(float(interval_seconds or 0), 0.05)

        while time.time() < deadline:
            try:
                selector = s.pg.run_js("""
                return (function() {
                    const selectors = [
                        '#reply-control button.create',
                        '#reply-control .save-or-cancel button.create',
                        '#reply-control button.btn-primary.create'
                    ];
                    for (const selector of selectors) {
                        const btn = document.querySelector(selector);
                        if (btn && !btn.disabled) {
                            return selector;
                        }
                    }
                    return '';
                })();
                """)
            except Exception:
                selector = ""

            if selector:
                return selector
            time.sleep(poll_interval)
        return ""

    def _open_reply_composer(s):
        """稳妥打开回复编辑器，兼容未滚到底/按钮延迟渲染。"""
        if s._wait_for_reply_editor(timeout_seconds=0.2, interval_seconds=0.1):
            return True

        attempts = (
            {"scroll_to_bottom": False, "label": "当前视图"},
            {"scroll_to_bottom": True, "label": "滚动到底部后"},
            {"scroll_to_bottom": True, "label": "二次重试"},
        )
        last_result = {}

        for index, attempt in enumerate(attempts, 1):
            scroll_to_bottom = "true" if attempt["scroll_to_bottom"] else "false"
            try:
                result = s.pg.run_js(f"""
                return (function() {{
                    const scrollToBottom = {scroll_to_bottom};

                    function isVisible(el) {{
                        if (!el) return false;
                        const rect = el.getBoundingClientRect();
                        const style = window.getComputedStyle(el);
                        return rect.width > 0
                            && rect.height > 0
                            && style.display !== 'none'
                            && style.visibility !== 'hidden';
                    }}

                    function findReplyButton() {{
                        const selectors = [
                            '.topic-footer-main-buttons button.create',
                            '#topic-footer-buttons button.create',
                            'button.create.topic-footer-button',
                            '#topic-footer-buttons .btn-primary.create',
                            'button[aria-label*="reply"]',
                            'button[title*="reply"]',
                            'button[aria-label*="回复"]',
                            'button[title*="回复"]'
                        ];

                        for (const selector of selectors) {{
                            const buttons = Array.from(document.querySelectorAll(selector));
                            for (const btn of buttons) {{
                                if (!isVisible(btn) || btn.disabled) {{
                                    continue;
                                }}
                                return {{ button: btn, selector }};
                            }}
                        }}

                        const textMatch = Array.from(document.querySelectorAll('button')).find((btn) => {{
                            if (!isVisible(btn) || btn.disabled) {{
                                return false;
                            }}
                            const text = (btn.innerText || btn.textContent || '').trim();
                            return /(回复|reply)/i.test(text);
                        }});
                        if (textMatch) {{
                            return {{ button: textMatch, selector: 'text-match' }};
                        }}
                        return null;
                    }}

                    const alreadyOpen = !!document.querySelector(
                        '#reply-control.open textarea, '
                        + '#reply-control textarea, '
                        + '#reply-control .d-editor-input, '
                        + 'textarea.d-editor-input'
                    );
                    if (alreadyOpen) {{
                        return {{
                            ok: true,
                            selector: 'already-open',
                            footerExists: !!document.querySelector('.topic-footer-main-buttons, #topic-footer-buttons'),
                            createButtonCount: document.querySelectorAll('button.create').length
                        }};
                    }}

                    if (scrollToBottom) {{
                        window.scrollTo({{ top: document.body.scrollHeight, behavior: 'auto' }});
                        window.dispatchEvent(new Event('scroll'));
                    }}

                    const match = findReplyButton();
                    if (match && match.button) {{
                        match.button.scrollIntoView({{ behavior: 'auto', block: 'center' }});
                        match.button.click();
                        return {{
                            ok: true,
                            selector: match.selector,
                            footerExists: !!document.querySelector('.topic-footer-main-buttons, #topic-footer-buttons'),
                            createButtonCount: document.querySelectorAll('button.create').length
                        }};
                    }}

                    return {{
                        ok: false,
                        selector: 'not-found',
                        footerExists: !!document.querySelector('.topic-footer-main-buttons, #topic-footer-buttons'),
                        createButtonCount: document.querySelectorAll('button.create').length
                    }};
                }})();
                """)
            except Exception as e:
                result = {
                    "ok": False,
                    "selector": f"js-error:{e}",
                    "footerExists": False,
                    "createButtonCount": 0,
                }

            last_result = result if isinstance(result, dict) else {"ok": bool(result)}

            if last_result.get("ok") and s._wait_for_reply_editor(timeout_seconds=5.0, interval_seconds=0.25):
                selector = (last_result.get("selector") or "").strip()
                if index > 1 and selector and selector != "already-open":
                    s.lg(f"回复按钮需滚动页面后才能出现（命中 {selector}）")
                return True

            time.sleep(0.6)

        footer_exists = "Y" if last_result.get("footerExists") else "N"
        create_button_count = int(last_result.get("createButtonCount") or 0)
        s.lg(f"未找到回复按钮（footer={footer_exists}，create按钮={create_button_count}）")
        return False

    def do_reply(s, content):
        """回帖。AI 模式下 content 由上层生成，必须非空；不再回退到模板。"""
        try:
            if not content:
                s.lg("回复内容为空，已跳过提交")
                return False

            s.lg("准备回复: " + content)

            if not s._open_reply_composer():
                return False

            s._random_delay(0.6, 1.2, "等待编辑器稳定")

            # 输入内容 - 使用安全的方式传递内容
            payload = json.dumps(content, ensure_ascii=False)
            filled = s.pg.run_js(f"""
            return (function() {{
                const textarea = document.querySelector(
                    '#reply-control.open textarea, '
                    + '#reply-control textarea, '
                    + '#reply-control .d-editor-input, '
                    + 'textarea.d-editor-input'
                );
                if (!textarea) {{
                    return false;
                }}

                const nativeSetter = Object.getOwnPropertyDescriptor(
                    window.HTMLTextAreaElement.prototype,
                    'value'
                );
                textarea.focus();
                if (nativeSetter && typeof nativeSetter.set === 'function') {{
                    nativeSetter.set.call(textarea, {payload});
                }} else {{
                    textarea.value = {payload};
                }}
                textarea.dispatchEvent(new Event('input', {{ bubbles: true }}));
                textarea.dispatchEvent(new Event('change', {{ bubbles: true }}));
                return true;
            }})();
            """)

            if not filled:
                s.lg("回复编辑器已打开，但未找到输入框")
                return False

            s._random_delay(0.8, 1.5, "输入内容后")

            # 提交
            submit_selector = s._wait_for_reply_submit_ready(
                timeout_seconds=5.0,
                interval_seconds=0.25,
            )
            submitted = False
            if submit_selector:
                submitted = bool(
                    s.pg.run_js(f"""
                    return (function() {{
                        const btn = document.querySelector({json.dumps(submit_selector)});
                        if (btn && !btn.disabled) {{
                            btn.click();
                            return true;
                        }}
                        return false;
                    }})();
                    """)
                )

            if submitted:
                s._random_delay(2, 4, "回复提交后")
                s.stats["reply"] += 1
                s.lg("回复成功")
                # 更新进度
                if s.update_progress:
                    s.update_progress(s.stats)
                return True
            else:
                s.lg("提交失败（未找到可点击的发布按钮）")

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
            if _AI_IMPORT_ERROR is not None:
                s.lg(
                    "AI 回复模块不可用，无法生成智能评论："
                    f"{type(_AI_IMPORT_ERROR).__name__}: {_AI_IMPORT_ERROR}"
                )
            else:
                s.lg("AI 回复模块不可用，无法生成智能评论")
            return False

        if not (getattr(AI_CFG, "ai_api_key", "") or getattr(AI_CFG, "google_api_key", "")):
            s.lg("未配置 AI_API_KEY（或兼容旧变量 GOOGLE_API_KEY），无法启用 AI 自动回复")
            return False

        prompt_template = getattr(AI_CFG, "ai_reply_prompt_template", "")
        required_placeholders = ("title", "content", "style_analysis", "max_length")
        missing = [p for p in required_placeholders if "{" + p + "}" not in prompt_template]
        if missing:
            s.lg(f"AI_REPLY_PROMPT_TEMPLATE 缺少占位符 {missing}，无法启用 AI 自动回复")
            return False
        # Dry-run: 用空值 .format() 一次，提前拦截未转义 {...}（如 JSON 示例写成 {"k":"v"}）导致的 KeyError
        try:
            prompt_template.format(**{p: "" for p in (_AI_PROMPT_PLACEHOLDERS or required_placeholders)})
        except (KeyError, IndexError, ValueError) as e:
            s.lg(
                f"AI_REPLY_PROMPT_TEMPLATE 存在未转义的 {{...}}（{type(e).__name__}: {e}），"
                "请把字面量花括号写成 {{...}}，无法启用 AI 自动回复"
            )
            return False

        try:
            s.ai_reply_manager = AIReplyManager()
            trace_logger = getattr(s.ai_reply_manager, "trace_logger", None)
            if trace_logger is not None:
                s.lg(f"AI 评审/生成日志目录: {trace_logger.base_dir}")
            keywords_override = (s.cfg.get("ai_reply_keywords") or "").strip()
            exclude_keywords_override = (s.cfg.get("ai_reply_exclude_keywords") or "").strip()
            if keywords_override and getattr(s.ai_reply_manager, "lottery_detector", None):
                try:
                    s.ai_reply_manager.lottery_detector.update_keywords(
                        keywords_override,
                        exclude_keywords=exclude_keywords_override,
                    )
                except Exception:
                    pass
            if "ai_reply_interval_minutes" in s.cfg:
                try:
                    s.ai_reply_manager.reply_interval_minutes = int(
                        s.cfg.get("ai_reply_interval_minutes", 0)
                    )
                except Exception:
                    pass
            if s.cfg.get("ai_reply_max_per_run"):
                try:
                    s.ai_reply_manager.max_replies_per_run = int(
                        s.cfg["ai_reply_max_per_run"]
                    )
                except Exception:
                    pass
            # 为 AI 调用建立常驻事件循环：避免每次 asyncio.run 销毁 loop 时一并销毁 session/连接池
            if s._ai_loop is None or s._ai_loop.is_closed():
                s._ai_loop = asyncio.new_event_loop()
            if s.ai_reply_manager.reply_interval_minutes > 0:
                s.lg(
                    "AI 自动回复已启用: "
                    f"每轮最多 {s.ai_reply_manager.max_replies_per_run} 次，"
                    f"间隔 {s.ai_reply_manager.reply_interval_minutes} 分钟"
                )
                pacing_desc = "浏览等待 + AI_REPLY_INTERVAL_MINUTES + AI_REPLY_MAX_PER_RUN"
            else:
                s.lg(
                    "AI 自动回复已启用: "
                    f"每轮最多 {s.ai_reply_manager.max_replies_per_run} 次，"
                    "回复节奏跟随浏览等待（未额外设置评论间隔）"
                )
                pacing_desc = "浏览等待 + AI_REPLY_MAX_PER_RUN"
            s.lg(
                "AI 回帖采用逐帖尝试模式：GUI 触发率参数已忽略，"
                f"实际节奏由{pacing_desc}控制"
            )
            return True
        except Exception as e:
            s.lg(f"初始化 AI 回复失败: {e}")
            s.ai_reply_manager = None
            return False

    def _run_ai_coro(s, coro, timeout=30):
        """在常驻 loop 上运行协程，统一加超时，避免 AI 请求挂起阻塞 worker 线程。"""
        return _runtime_helpers.run_coroutine_blocking(coro, timeout=timeout)

    def acquired_browser(s, owner, *, timeout=120.0):
        """Context manager wrapper for s._browser_lock.acquired_by.

        Future flows that need to coordinate browser-session use (watch
        gui_collector in P0-7, eventually brush/like/AI when their
        worker model changes) should call this rather than touching the
        lock directly. Returns a no-op context if BrowserLock failed to
        import — keeps backwards compatibility with the unlocked path.
        """
        if s._browser_lock is None:
            from contextlib import nullcontext
            return nullcontext()
        return s._browser_lock.acquired_by(owner, timeout=timeout)

    def _collect_current_topic_content(s, topic):
        """从当前 GUI 页面提取帖子正文和已有回复，构造成 LinuxDo AI 管线所需结构。"""
        if TopicContent is None or Reply is None:
            return None

        topic_id = s._extract_topic_id(topic)
        payload = s._fetch_topic_payload_via_browser_session(topic_id)
        if isinstance(payload, dict) and payload.get("ok"):
            posts = payload.get("posts") or []
            posts = sorted(
                posts,
                key=lambda item: int(item.get("post_number") or 0) or 0,
            )
            main_post = next(
                (item for item in posts if int(item.get("post_number") or 0) == 1),
                posts[0] if posts else None,
            )
            if main_post:
                main_author_id = int(main_post.get("user_id") or 0)
                main_author_username = (main_post.get("username") or "").strip()
                replies = [
                    Reply(
                        user_id=int(item.get("user_id") or 0),
                        username=(item.get("username") or "").strip(),
                        content=(item.get("content") or "").strip(),
                        created_at=(item.get("created_at") or "").strip(),
                    )
                    for item in posts
                    if int(item.get("post_number") or 0) > 1
                    and (item.get("content") or "").strip()
                ]
                topic_content = TopicContent(
                    topic_id=int(payload.get("topic_id") or 0) or topic_id,
                    title=(payload.get("title") or topic.get("title") or "").strip(),
                    content=(main_post.get("content") or "").strip(),
                    replies=replies,
                    reply_count=len(replies),
                    main_author_id=main_author_id,
                    main_author_username=main_author_username,
                )
                s._log_ai_context_reply_preview(
                    replies,
                    source="浏览器会话JSON",
                    target_replies=s._get_ai_context_reply_target(),
                )
                return topic_content, main_author_id

            s.lg("主题 JSON 提取成功，但未找到可分析的帖子内容，回退 DOM 提取")
        elif isinstance(payload, dict) and payload:
            error = payload.get("error") or f"HTTP {payload.get('status')}"
            s.lg(f"通过浏览器会话抓取主题 JSON 失败，回退 DOM 提取：{error}")

        payload = s.pg.run_js(
            """
        return (function() {
            function getText(node) {
                return node ? (node.innerText || node.textContent || "").trim() : "";
            }

            const postNodes = Array.from(document.querySelectorAll(
                "article.topic-post[data-post-number], article.onscreen-post[data-post-number]"
            ));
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
                const postNumberRaw = node.getAttribute("data-post-number") || "";

                return {
                    index,
                    post_number: parseInt(postNumberRaw, 10) || 0,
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

        topic_id = int(payload.get("topic_id") or 0) or topic_id
        title = (payload.get("title") or topic.get("title") or "").strip()
        posts = sorted(posts, key=lambda item: int(item.get("post_number") or 0) or 0)
        main_post = next(
            (item for item in posts if int(item.get("post_number") or 0) == 1),
            posts[0],
        )
        main_author_id = int(main_post.get("user_id") or 0)
        main_author_username = (main_post.get("username") or "").strip()
        replies = [
            Reply(
                user_id=int(item.get("user_id") or 0),
                username=(item.get("username") or "").strip(),
                content=(item.get("content") or "").strip(),
                created_at=(item.get("created_at") or "").strip(),
            )
            for item in posts
            if int(item.get("post_number") or 0) > 1
            if (item.get("content") or "").strip()
        ]

        topic_content = TopicContent(
            topic_id=topic_id,
            title=title,
            content=(main_post.get("content") or "").strip(),
            replies=replies,
            reply_count=len(replies),
            main_author_id=main_author_id,
            main_author_username=main_author_username,
        )
        s._log_ai_context_reply_preview(
            replies,
            source="DOM回退",
            target_replies=s._get_ai_context_reply_target(),
        )
        return topic_content, main_author_id

    def _generate_ai_reply_content(s, topic, *, count_on_draft=True):
        """使用 LinuxDo AI 回复链路生成评论内容，但保留 GUI 的页面发布方式。

        统一走 AIReplyManager.generate_reply_for_content() 公共 facade：
        限流/抽奖检测/作者过滤/内容校验/计数/时间戳全部由 manager 内部处理，
        GUI 不再访问私有成员，避免后续 drift。

        Args:
            topic: Topic dict from the GUI browse loop.
            count_on_draft: If True, count generated drafts toward per-run
                quota (dry_run default). If False, the caller is responsible
                for calling manager.record_reply_success() after publish.
        """
        s._last_browse_should_retry = True

        if not s._ensure_ai_reply_manager():
            return None

        manager = s.ai_reply_manager
        if s._stop_for_ai_reply_limit():
            return None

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
                manager.generate_reply_for_content(
                    topic_content,
                    main_author_id=main_author_id,
                    count_on_draft=count_on_draft,
                    reply_policy="general",
                ),
                timeout=30,
            )
        except asyncio.TimeoutError:
            s.lg("AI 生成评论超时（>30s），已跳过")
            return None
        except Exception as e:
            s.lg(f"AI 生成评论失败: {e}")
            return None

        if skipped:
            s.lg(f"跳过 AI 评论: {reason}（{s._format_ai_skip_reason(reason, manager)}）")
            s._last_browse_should_retry = s._should_retry_ai_skip(reason, manager)
            if reason == "max_replies_reached":
                s._stop_for_ai_reply_limit()
            return None

        s._last_browse_should_retry = False
        s.lg(f"AI 生成评论: {reply_text[:80]}")
        return reply_text

    def _save_ai_review_draft(s, topic, reply_content):
        if _save_gui_review_draft is None:
            s.lg("AI 草稿存储不可用，已跳过保存；不会自动发布")
            return False
        ok, message = s._ensure_draft_storage_ready()
        if not ok:
            s.lg(f"[review] 草稿存储未就绪: {message}；已跳过发布")
            return False
        topic_id = s._extract_topic_id(topic)
        normalized_url = s._normalize_topic_url(topic.get("url", ""))
        if _has_pending_review_draft is not None and _has_pending_review_draft(
            topic_id=topic_id if topic_id > 0 else None,
            url=normalized_url,
        ):
            s.lg(f"[review] 已存在待审草稿，跳过重复保存: {topic.get('title', '')}")
            return True
        post_id = _save_gui_review_draft(
            topic_id=topic_id if topic_id > 0 else None,
            url=normalized_url,
            title=str(topic.get("title") or ""),
            source_category=str(topic.get("_source_category") or ""),
            draft=reply_content,
        )
        if post_id is None:
            ok, message = s._ensure_draft_storage_ready()
            detail = f": {message}" if not ok and message else ""
            s.lg(f"[review] 保存待审草稿失败{detail}，已跳过发布")
            return False
        s.lg(f"[review] 已保存待审草稿 post_id={post_id}: {topic.get('title', '')}")
        s._remember_ai_topic(topic, reply_status="review_drafted")
        return True

    def browse_topic(s, topic):
        """浏览帖子 - 优先点击列表链接，失败时回退到直接打开 URL。"""
        title = topic["title"]
        topic_id = topic.get("id", "")
        topic_id_js = json.dumps(str(topic_id), ensure_ascii=False)
        is_unread = topic.get("isUnread", False)
        url = s._normalize_topic_url(topic.get("url", ""))

        if is_unread:
            s.lg("浏览未读话题: " + title)
        else:
            s.lg("浏览已读话题: " + title)

        if s._stop_for_ai_reply_limit():
            return False

        s._last_browse_should_retry = True
        s.lg("浏览: " + title)
        try:
            clicked = False
            if topic_id:
                clicked = bool(s.pg.run_js(f"""
                return (function() {{
                    const topicId = {topic_id_js};
                    const topicRow = Array.from(document.querySelectorAll('tr.topic-list-item'))
                        .find(row => row.getAttribute('data-topic-id') === topicId);
                    if (!topicRow) {{
                        return false;
                    }}

                    const link = topicRow.querySelector('a.title.raw-link.raw-topic-link, a.title');
                    if (!link) {{
                        return false;
                    }}

                    link.click();
                    return true;
                }})();
                """))

            if clicked:
                s._random_delay(3, 5, "话题页面加载")
                if s._page_has_human_verification(strict=True):
                    s.lg("话题点击后仍处于验证页，跳过")
                    return False
                s.lg("话题页面已加载")
            else:
                if not url:
                    s.lg("话题 URL 为空，跳过")
                    return False
                s.lg("点击话题失败，回退为直接打开 URL")
                if not s._safe_get(url, reason="帖子加载", retries=2, strict_challenge_check=True):
                    s.lg("帖子加载失败或被验证页阻断")
                    return False

            s.stats["topic"] += 1
            ai_mode = _effective_ai_reply_mode(s.enable_reply, s.ai_mode_override)
            ai_context_target = s._get_ai_context_reply_target()

            # 更新进度
            if s.update_progress:
                s.update_progress(s.stats)

            # 更新倒计时
            s._update_countdown_display()

            # AI 关闭时不深爬；AI 开启时只滚到够生成所需上下文。
            if ai_mode == "off":
                s.lg("AI 回帖已关闭（settings.ai_reply.mode=off），切换为快速浏览")
                s.scroll_page(quick_mode=True)
            elif s.enable_reply:
                if not s._ensure_ai_reply_manager():
                    s.lg("AI 运行时不可用，降级为快速浏览")
                    s.scroll_page(quick_mode=True)
                else:
                    if _current_ai_reply_mode() == "off" and s.ai_mode_override is None:
                        s.lg("GUI 已启用 AI 回复；settings=off 时仅生成 dry_run 预览")
                    s._scroll_page_for_ai_context(topic, ai_context_target)
            else:
                s.scroll_page(quick_mode=True)

            s._random_delay(1, 2, "阅读后")

            btn_count = 0
            if s.enable_like:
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
            # 设计说明：
            # - AI 模式下不再按 GUI“触发率”随机丢弃可回帖主题，否则会出现
            #   “只刷帖不回复、导致帖子漏回复”的问题。
            # - 抽奖 GUI 运行时不再叠加独立评论间隔；实际回复速度只由
            #   浏览等待时间 + AI_REPLY_MAX_PER_RUN 控制。
            if s.enable_reply:
                if ai_mode == "off":
                    s.lg("AI 回帖已关闭（settings.ai_reply.mode=off）")
                    s._last_browse_should_retry = False
                else:
                    if s.enable_wait:
                        s._random_delay(s.cfg["wait_min"], s.cfg["wait_max"], "准备回帖")
                    reply_content = s._generate_ai_reply_content(
                        topic,
                        count_on_draft=(ai_mode != "live"),
                    )
                    if reply_content:
                        # GUI live mode: count_on_draft=False above means
                        # the per-run quota counter is NOT incremented on
                        # draft generation. We call record_reply_success()
                        # only after browser publish succeeds (R4).
                        #
                        # dry_run mode: count_on_draft=True (default) so
                        # drafts still count toward per-run quota (R4.5).
                        #
                        # D0c 注意：dry_run 分支不持久化草稿。GUI 浏览路径
                        # 拿不到 posts.id（它没走 scraper→storage 的摄入
                        # 流水线），因此无法写 ai_reply_decision='drafted'。
                        # 「AI 草稿」tab 的数据由 CLI pipeline 的
                        # _process_single_post 填入；GUI 预览是一次性日志。
                        if ai_mode == "review":
                            if s._save_ai_review_draft(topic, reply_content):
                                s._last_browse_should_retry = False
                            else:
                                s._last_browse_should_retry = True
                        elif ai_mode == "live":
                            if not _live_publish_allowed():
                                # Defense in depth: settings may have changed
                                # after the mode was resolved for this topic.
                                s.lg("已阻止浏览器发布：settings.ai_reply.mode 不是 live")
                                s._last_browse_should_retry = False
                            else:
                                s.ai_reply_manager.record_reply_attempt()
                                if s.do_reply(reply_content):
                                    s.ai_reply_manager.record_reply_success()
                                    s._remember_ai_topic(topic, reply_status="live_replied")
                                    s._last_browse_should_retry = False
                                else:
                                    s._last_browse_should_retry = True
                        else:  # dry_run
                            s.lg(
                                "[dry_run 预览] AI 评论内容（仅本次日志可见，不进入草稿页）:\n"
                                f"{reply_content}"
                            )
                            s._last_browse_should_retry = False
            else:
                s._last_browse_should_retry = False

            # 关键修改：返回板块列表
            s.lg("返回板块列表...")
            s.pg.back()
            s._random_delay(2, 3, "返回后等待")

            # 如果是未读话题，检查小蓝点是否消失（确认已被标记为已读）
            if is_unread:
                badge_gone = s.pg.run_js(f"""
                return (function() {{
                    const topicId = {topic_id_js};
                    const topicRow = Array.from(document.querySelectorAll('tr.topic-list-item'))
                        .find(row => row.getAttribute('data-topic-id') === topicId);
                    if (!topicRow) {{
                        return true;  // 找不到行，可能已刷新
                    }}
                    // 检查小蓝点是否还存在
                    const badge = topicRow.querySelector('.badge.badge-notification.new-topic');
                    return !badge;  // 返回 true 表示小蓝点已消失
                }})();
                """)

                if badge_gone:
                    s.lg("✓ 小蓝点已消失，话题已标记为已读")
                else:
                    s.lg("⚠ 小蓝点仍存在，可能需要更长浏览时间")

            return True
        except Exception as e:
            s.lg("浏览失败: " + str(e))
            # 失败时也尝试返回
            try:
                s.pg.back()
                time.sleep(1)
            except:
                pass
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
        elif s._is_lottery_monitor_mode():
            text = f"监控中: {elapsed_minutes}:{elapsed_seconds:02d} | 已读: {total_read} ({read_desc})"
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
        topics = [s._topic_with_source_category(topic, cat) for topic in topics]
        s.lg(f"找到 {len(topics)} 个帖子")

        if not topics:
            return 0

        if s._is_lottery_monitor_mode():
            return s._browse_cat_new_topics_only(cat, topics)

        fresh_topics = []
        history_skipped = 0
        for topic in topics:
            normalized_url = s._normalize_topic_url(topic.get("url", ""))
            if normalized_url and normalized_url in s.visited_topic_urls:
                continue
            if s._topic_replied_in_history(topic):
                history_skipped += 1
                continue
            if normalized_url:
                fresh_topics.append(topic)

        if history_skipped:
            s.lg(f"[抽奖模式] 已排除跨运行已回复帖子 {history_skipped} 个")

        if not fresh_topics:
            s.lg("该板块暂无新的未访问帖子")
            return 0

        filtered_topics = s._filter_topics_for_ai_reply(fresh_topics)
        if s.enable_reply and _effective_ai_reply_mode(s.enable_reply, s.ai_mode_override) != "off":
            if not filtered_topics:
                s.lg("该板块暂无可用于通用 AI 回复的新帖子（抽奖/福利类已屏蔽）")
                return 0
            fresh_topics = filtered_topics

        # 随机选择几个帖子
        max_per_category = max(1, int(s.cfg.get("max_topics_per_category", 5)))
        precheck_limit = max(1, int(s.cfg.get("precheck_limit", 8)))
        candidate_pool = fresh_topics[: min(len(fresh_topics), max(max_per_category, precheck_limit))]
        count = min(random.randint(1, max_per_category), len(candidate_pool))
        selected = random.sample(candidate_pool, count)
        return s._browse_selected_topics(selected)

    def run_session(s):
        s.run = True
        s.stats = {"topic": 0, "like": 0, "reply": 0, "like_reply": 0, "floors": 0}
        s.start_time = time.time()  # 记录开始时间
        s.visited_topic_urls = set()
        s.lottery_monitor_seen = {}
        s.lottery_monitor_bootstrapped = set()
        s._ai_limit_stop_logged = False
        s._ai_round_limit_reached = False
        s._load_ai_topic_history()
        s._load_lottery_monitor_state()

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
            s.lg("已启用板块: " + "、".join(c["n"] for c in enabled))

            # 显示运行模式
            if s.mode == "topics":
                s.lg("=" * 30)
                s.lg(f"运行模式: 帖子数量限制 (目标: {s.target_value} 个帖子)")
                s.lg("=" * 30)
            elif s.mode == "time":
                s.lg("=" * 30)
                s.lg(f"运行模式: 时间限制 (目标: {s.target_value} 分钟)")
                s.lg("=" * 30)
            elif s._is_lottery_monitor_mode():
                s.lg("=" * 30)
                s.lg("运行模式: 新帖监控 (手动停止)")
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

            if s._is_lottery_monitor_mode():
                s.lg(f"开始监控 {len(enabled)} 个板块")
            else:
                s.lg(f"开始浏览 {len(enabled)} 个板块")
            s.lg("=" * 30)

            # 无尽循环板块
            while s.run:
                if s._is_lottery_monitor_mode():
                    s._reset_ai_reply_round_state()

                for cat in enabled:
                    if not s.run:
                        break
                    if s._ai_round_limit_reached:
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
                    if not s.run:
                        break
                    if s._ai_round_limit_reached:
                        break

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

                # 无尽模式：普通浏览继续下一轮；抽奖 AI endless 则等待下一次新帖检查
                if s.run:
                    if not s._is_lottery_monitor_mode():
                        random.shuffle(enabled)
                    s.lg("=" * 30)
                    if s._is_lottery_monitor_mode():
                        if s._ai_round_limit_reached:
                            s.lg("本轮回复额度已用尽，等待下一轮新帖检查...")
                            s._wait_before_next_monitor_round(reason="单轮上限冷却")
                        elif s.enable_wait:
                            s.lg("等待下一次新帖检查...")
                            s._wait_before_next_monitor_round()
                        else:
                            s.lg("等待延迟已关闭，立即开始下一轮新帖检查...")
                    else:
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
        s._ui_main_thread_id = threading.get_ident()
        s._ui_queue = queue.Queue()
        s._ui_queue_poll_job = None
        s.rt.title(f"Linux.do 刷帖助手 v{VERSION}")
        window_size = _fit_gui_window_to_screen(
            GUI_DEFAULT_WIDTH,
            GUI_DEFAULT_HEIGHT,
            s.rt.winfo_screenwidth(),
            s.rt.winfo_screenheight(),
        )
        s.rt.geometry(f"{window_size.width}x{window_size.height}")
        s.rt.minsize(window_size.min_width, window_size.min_height)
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
        s.ai_cats = [{**c, "e": c["n"] == "福利羊毛"} for c in CATS]
        s.cfg = CFG.copy()
        s.gui_settings = s._load_gui_settings()
        s.lottery_profile = s._load_lottery_profile()
        s.lottery_form_settings = s._lottery_profile_to_form_settings(s.lottery_profile)
        s._save_settings_job = None
        s._settings_traces_bound = False
        s._settings_autosave_ready = False
        s._apply_saved_category_settings()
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
        s._restore_saved_window_state()

        # 初始化托盘
        if TRAY_SUPPORT:
            s._init_tray()

        # 窗口关闭时的处理
        s.rt.protocol("WM_DELETE_WINDOW", s._on_close_window)
        s._ui_queue_poll_job = s.rt.after(100, s._drain_ui_queue)

    def _post_ui(s, func, *args, **kwargs):
        if threading.get_ident() == getattr(s, "_ui_main_thread_id", None):
            return func(*args, **kwargs)
        s._ui_queue.put((func, args, kwargs))
        return None

    def _drain_ui_queue(s):
        while True:
            try:
                func, args, kwargs = s._ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                func(*args, **kwargs)
            except Exception:
                logging.getLogger(__name__).exception("GUI callback failed")
        try:
            s._ui_queue_poll_job = s.rt.after(100, s._drain_ui_queue)
        except Exception:
            s._ui_queue_poll_job = None

    def _settings_section(s, section_name):
        """读取 GUI 本地偏好配置的某个分区。"""
        if section_name == "lottery_ai":
            section = getattr(s, "lottery_form_settings", {})
            return section if isinstance(section, dict) else {}
        if not isinstance(getattr(s, "gui_settings", None), dict):
            return {}
        section = s.gui_settings.get(section_name, {})
        return section if isinstance(section, dict) else {}

    def _setting(s, section_name, key, default):
        section = s._settings_section(section_name)
        value = section.get(key, default)
        return default if value is None else value

    def _choice_setting(s, section_name, key, default, choices):
        value = str(s._setting(section_name, key, default))
        return value if value in choices else default

    def _coerce_bool(s, value, default=False):
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"1", "true", "yes", "on"}:
                return True
            if lowered in {"0", "false", "no", "off"}:
                return False
        return default

    def _bool_setting(s, section_name, key, default=False):
        return s._coerce_bool(s._setting(section_name, key, default), default)

    def _var_value(s, attr_name, default=""):
        var = getattr(s, attr_name, None)
        try:
            return var.get()
        except Exception:
            return default

    def _load_gui_settings(s):
        """加载 GUI 表单偏好；失败时回退默认值，不影响启动。"""
        if not GUI_SETTINGS_PATH.exists():
            return {}
        try:
            raw = json.loads(GUI_SETTINGS_PATH.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except Exception as exc:
            print(f"加载 GUI 设置失败，已使用默认值: {exc}")
            return {}

    def _default_lottery_profile(s):
        default_keywords = [
            part.strip()
            for part in str(s._resolve_ai_keyword_default() or "").split(",")
            if part.strip()
        ]
        if _default_lottery_profile_payload is not None:
            try:
                return _default_lottery_profile_payload()
            except Exception:
                pass
        return {
            "schema_version": 1,
            "run": {"mode": "endless", "topics": 20, "time_minutes": 30},
            "reply": {
                "mode": "dry_run",
                "include_keywords": default_keywords or ["抽奖", "抽取", "送", "免费", "赠送", "活动"],
                "exclude_keywords": [],
                "context_replies": int(s._ai_default_int("ai_reply_context_replies", 2)),
                "min_existing_replies": int(
                    s._ai_default_int("ai_reply_min_existing_replies", 5)
                ),
                "max_per_run": int(s._ai_default_int("ai_reply_max_per_run", 5)),
            },
            "browse": {
                "recent_window_days": float(s.cfg.get("ai_recent_days", 2)),
                "include_existing": bool(s.cfg.get("lottery_monitor_include_existing", True)),
                "wait": {"enabled": True, "min_seconds": 3.0, "max_seconds": 8.0},
            },
            "network": {"proxy": str(s.cfg.get("proxy", ""))},
            "categories": ["/c/welfare/36"],
            "state": {"dir": str(s.cfg.get("lottery_state_dir", "dev_data"))},
        }

    def _legacy_lottery_profile(s):
        section = {}
        if isinstance(getattr(s, "gui_settings", None), dict):
            raw = s.gui_settings.get("lottery_ai", {})
            if isinstance(raw, dict):
                section = raw
        if not section:
            return None

        wait_min, wait_max = s._parse_wait_range(section.get("wait_range", "3-8"), 3, 8)
        saved_categories = section.get("categories", {})
        selected_paths = []
        if isinstance(saved_categories, dict):
            for cat in CATS:
                name = cat.get("n")
                if not name:
                    continue
                enabled = saved_categories.get(name, cat.get("e", True))
                if s._coerce_bool(enabled, bool(cat.get("e", True))):
                    selected_paths.append(cat.get("u") or name)
        if not selected_paths:
            selected_paths = [cat["u"] for cat in CATS if cat.get("n") == "福利羊毛"]

        return {
            "schema_version": 1,
            "run": {
                "mode": str(section.get("run_mode", "endless") or "endless"),
                "topics": section.get("topics", "20"),
                "time_minutes": section.get("time_minutes", "30"),
            },
            "reply": {
                "mode": str(section.get("reply_mode", "dry_run") or "dry_run"),
                "include_keywords": section.get("keywords", s._resolve_ai_keyword_default()),
                "exclude_keywords": section.get(
                    "exclude_keywords",
                    s._resolve_ai_exclude_keyword_default(),
                ),
                "context_replies": section.get(
                    "context_replies",
                    s._ai_default_int("ai_reply_context_replies", 2),
                ),
                "min_existing_replies": section.get(
                    "min_existing_replies",
                    s._ai_default_int("ai_reply_min_existing_replies", 5),
                ),
                "max_per_run": section.get(
                    "max_per_run",
                    s._ai_default_int("ai_reply_max_per_run", 5),
                ),
            },
            "browse": {
                "recent_window_days": section.get("recent_days", s.cfg.get("ai_recent_days", 2)),
                "include_existing": bool(s.cfg.get("lottery_monitor_include_existing", True)),
                "wait": {
                    "enabled": s._coerce_bool(section.get("enable_wait", True), True),
                    "min_seconds": wait_min,
                    "max_seconds": wait_max,
                },
            },
            "network": {
                "proxy": str(section.get("proxy", s.cfg.get("proxy", "")))
            },
            "categories": selected_paths,
            "state": {"dir": str(s.cfg.get("lottery_state_dir", "dev_data"))},
        }

    def _load_lottery_profile(s):
        legacy_profile = s._legacy_lottery_profile()
        if _load_lottery_profile_payload is None:
            return legacy_profile or s._default_lottery_profile()

        profile_exists = LOTTERY_PROFILE_PATH.exists()
        try:
            profile = _load_lottery_profile_payload()
        except Exception as exc:
            print(f"加载抽奖配置失败，已使用默认值: {exc}")
            profile = s._default_lottery_profile()

        if not profile_exists and legacy_profile and _save_lottery_profile_payload is not None:
            try:
                profile = _save_lottery_profile_payload(legacy_profile)
            except Exception:
                profile = legacy_profile
        return profile

    def _lottery_profile_to_form_settings(s, profile):
        payload = profile if isinstance(profile, dict) else s._default_lottery_profile()
        run = payload.get("run", {}) if isinstance(payload, dict) else {}
        reply = payload.get("reply", {}) if isinstance(payload, dict) else {}
        browse = payload.get("browse", {}) if isinstance(payload, dict) else {}
        wait = browse.get("wait", {}) if isinstance(browse, dict) else {}
        network = payload.get("network", {}) if isinstance(payload, dict) else {}
        has_categories = isinstance(payload, dict) and "categories" in payload
        selected_paths = set(payload.get("categories", []) or [])
        categories = {
            cat["n"]: (cat.get("u") in selected_paths if has_categories else bool(cat.get("e", True)))
            for cat in CATS
            if cat.get("n")
        }
        include_keywords = reply.get("include_keywords", [])
        exclude_keywords = reply.get("exclude_keywords", [])
        return {
            "run_mode": str(run.get("mode", "endless") or "endless"),
            "topics": str(run.get("topics", 20)),
            "time_minutes": str(run.get("time_minutes", 30)),
            "proxy": str(network.get("proxy", "")) if "proxy" in network else str(CFG["proxy"]),
            "enable_wait": s._coerce_bool(wait.get("enabled", True), True),
            "wait_range": _format_wait_range_label(
                wait.get("min_seconds", 3),
                wait.get("max_seconds", 8),
            ),
            "reply_mode": str(reply.get("mode", "dry_run") or "dry_run"),
            "keywords": ",".join(include_keywords) if isinstance(include_keywords, (list, tuple)) else str(include_keywords or ""),
            "exclude_keywords": ",".join(exclude_keywords) if isinstance(exclude_keywords, (list, tuple)) else str(exclude_keywords or ""),
            "context_replies": str(reply.get("context_replies", 2)),
            "min_existing_replies": str(reply.get("min_existing_replies", 5)),
            "recent_days": str(browse.get("recent_window_days", s.cfg.get("ai_recent_days", 2))),
            "max_per_run": str(reply.get("max_per_run", 5)),
            "categories": categories,
        }

    def _collect_lottery_profile(s):
        wait_min, wait_max = s._parse_wait_range(s._var_value("ai_wait_var", "3-8"), 3, 8)
        current_profile = (
            s.lottery_profile if isinstance(getattr(s, "lottery_profile", None), dict) else {}
        )
        browse = current_profile.get("browse", {}) if isinstance(current_profile, dict) else {}
        state = current_profile.get("state", {}) if isinstance(current_profile, dict) else {}
        selected_categories = s._collect_category_settings(s.ai_cats, "ai_cat_vars")
        base_profile = {
            "schema_version": 1,
            "run": {
                "mode": s._var_value("ai_run_mode_var", "endless"),
                "topics": s._var_value("ai_topics_var", "20"),
                "time_minutes": s._var_value("ai_time_var", "30"),
            },
            "reply": {
                "mode": s._var_value("ai_reply_mode_var", "dry_run"),
                "include_keywords": s._var_value(
                    "ai_keywords_var",
                    s._resolve_ai_keyword_default(),
                ),
                "exclude_keywords": s._var_value(
                    "ai_exclude_keywords_var",
                    s._resolve_ai_exclude_keyword_default(),
                ),
                "context_replies": s._var_value(
                    "ai_context_reply_target_var",
                    s._ai_default_int("ai_reply_context_replies", 2),
                ),
                "min_existing_replies": s._var_value(
                    "ai_min_replies_var",
                    s._ai_default_int("ai_reply_min_existing_replies", 5),
                ),
                "max_per_run": s._var_value(
                    "ai_max_per_run_var",
                    s._ai_default_int("ai_reply_max_per_run", 5),
                ),
            },
            "browse": {
                "recent_window_days": s._var_value(
                    "ai_recent_days_var",
                    str(s.cfg.get("ai_recent_days", 2)),
                ),
                "include_existing": (
                    browse.get("include_existing")
                    if isinstance(browse, dict)
                    else s.cfg.get("lottery_monitor_include_existing", True)
                ),
                "wait": {
                    "enabled": bool(s._var_value("ai_enable_wait_var", True)),
                    "min_seconds": wait_min,
                    "max_seconds": wait_max,
                },
            },
            "network": {
                "proxy": s._var_value("ai_proxy_var", s.cfg.get("proxy", CFG["proxy"]))
            },
            "categories": [
                cat.get("u") or cat.get("n")
                for cat in s.ai_cats
                if s._coerce_bool(selected_categories.get(cat.get("n")), bool(cat.get("e", True)))
            ],
            "state": {
                "dir": (
                    state.get("dir")
                    if isinstance(state, dict) and state.get("dir")
                    else s.cfg.get("lottery_state_dir", "dev_data")
                )
            },
        }
        if (
            _build_lottery_settings_from_mapping is not None
            and _default_lottery_profile_payload is not None
        ):
            try:
                return _default_lottery_profile_payload(
                    _build_lottery_settings_from_mapping(base_profile)
                )
            except Exception:
                pass
        return base_profile

    def _apply_saved_category_settings(s):
        """将已保存的板块勾选状态合并到默认板块配置。"""
        for section_name, cats in (("browse", s.cats), ("lottery_ai", s.ai_cats)):
            saved_categories = s._setting(section_name, "categories", {})
            if not isinstance(saved_categories, dict):
                continue
            for cat in cats:
                name = cat.get("n")
                if name in saved_categories:
                    cat["e"] = s._coerce_bool(saved_categories[name], cat.get("e", True))

    def _collect_category_settings(s, cats, var_attr_name):
        result = {}
        var_map = getattr(s, var_attr_name, {}) or {}
        for cat in cats:
            name = cat.get("n")
            if not name:
                continue
            var = var_map.get(name) if isinstance(var_map, dict) else None
            try:
                result[name] = bool(var.get()) if var is not None else bool(cat.get("e", True))
            except Exception:
                result[name] = bool(cat.get("e", True))
        return result

    def _collect_gui_settings(s):
        """收集当前 GUI 表单值；不保存日志、统计、登录态或运行状态。"""
        window_geometry = ""
        try:
            window_geometry = s.rt.geometry()
        except Exception:
            pass

        return {
            "schema_version": GUI_SETTINGS_VERSION,
            "browse": {
                "run_mode": s._var_value("mode_var", "endless"),
                "topics": str(s._var_value("topics_var", "50")),
                "time_minutes": str(s._var_value("time_var", "30")),
                "browse_mode": s._var_value("browse_mode_var", "deep"),
                "proxy": str(s._var_value("proxy_var", CFG["proxy"])),
                "enable_like": bool(s._var_value("enable_like_var", False)),
                "like_percent": str(s._var_value("like_var", "30")),
                "enable_wait": bool(s._var_value("enable_wait_var", True)),
                "wait_range": str(s._var_value("wait_var", "1-3")),
                "categories": s._collect_category_settings(s.cats, "browse_cat_vars"),
            },
            "window": {
                "last_tab": (
                    s._current_notebook_tab_label()
                    if hasattr(s, "notebook")
                    else "普通浏览"
                ),
                "geometry": window_geometry,
            },
        }

    def _save_gui_settings(s):
        """原子写入 GUI 表单偏好。"""
        s._save_settings_job = None
        try:
            GUI_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
            gui_payload = s._collect_gui_settings()
            lottery_payload = s._collect_lottery_profile()
            tmp_path = GUI_SETTINGS_PATH.with_suffix(".json.tmp")
            tmp_path.write_text(
                json.dumps(gui_payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp_path.replace(GUI_SETTINGS_PATH)
            if _save_lottery_profile_payload is not None:
                s.lottery_profile = _save_lottery_profile_payload(
                    lottery_payload,
                    path=LOTTERY_PROFILE_PATH,
                )
            else:
                s.lottery_profile = lottery_payload
            s.lottery_form_settings = s._lottery_profile_to_form_settings(s.lottery_profile)
        except Exception as exc:
            print(f"保存 GUI 设置失败: {exc}")

    def _cancel_pending_gui_settings_save(s):
        job = getattr(s, "_save_settings_job", None)
        if not job:
            return
        try:
            s.rt.after_cancel(job)
        except Exception:
            pass
        s._save_settings_job = None

    def _flush_gui_settings(s):
        """立即保存当前表单值，用于启动任务和关闭窗口前。"""
        s._cancel_pending_gui_settings_save()
        s._save_gui_settings()

    def _schedule_save_gui_settings(s):
        """表单变更后防抖保存，避免输入时频繁写文件。"""
        if not getattr(s, "_settings_autosave_ready", False):
            return
        s._cancel_pending_gui_settings_save()
        try:
            s._save_settings_job = s.rt.after(
                GUI_SETTINGS_AUTOSAVE_DELAY_MS,
                s._save_gui_settings,
            )
        except Exception:
            s._save_gui_settings()

    def _bind_gui_settings_autosave(s):
        if getattr(s, "_settings_traces_bound", False):
            return
        for attr_name in (
            "mode_var",
            "topics_var",
            "time_var",
            "browse_mode_var",
            "proxy_var",
            "enable_like_var",
            "like_var",
            "enable_wait_var",
            "wait_var",
            "ai_run_mode_var",
            "ai_topics_var",
            "ai_time_var",
            "ai_proxy_var",
            "ai_enable_wait_var",
            "ai_wait_var",
            "ai_reply_mode_var",
            "ai_keywords_var",
            "ai_exclude_keywords_var",
            "ai_context_reply_target_var",
            "ai_min_replies_var",
            "ai_recent_days_var",
            "ai_max_per_run_var",
        ):
            var = getattr(s, attr_name, None)
            if var is None:
                continue
            try:
                var.trace_add(
                    "write",
                    lambda *_args: s._schedule_save_gui_settings(),
                )
            except Exception:
                pass
        s._settings_traces_bound = True
        s._settings_autosave_ready = True

    def _restore_saved_window_state(s):
        """恢复上次标签页和窗口大小；位置仍由居中逻辑控制，避免多屏漂移。"""
        window = s._settings_section("window")
        geometry = str(window.get("geometry", "") or "").strip()
        match = re.match(r"^(\d+)x(\d+)", geometry)
        if match:
            try:
                window_size = _fit_gui_window_to_screen(
                    int(match.group(1)),
                    int(match.group(2)),
                    s.rt.winfo_screenwidth(),
                    s.rt.winfo_screenheight(),
                )
                s.rt.minsize(window_size.min_width, window_size.min_height)
                s.rt.geometry(f"{window_size.width}x{window_size.height}")
                s._center_window()
            except Exception:
                pass

        last_tab = str(window.get("last_tab", "") or "").strip()
        if not last_tab or not hasattr(s, "notebook"):
            return
        try:
            for tab_id in s.notebook.tabs():
                if s.notebook.tab(tab_id, "text") == last_tab:
                    s.notebook.select(tab_id)
                    break
        except Exception:
            pass

    def _build_tray_menu(s):
        """Construct the tray menu, including watch lifecycle entries.

        Pulled out as a helper so :meth:`_sync_watch_tray_menu` can
        rebuild the menu after a watch start / stop without
        re-initialising the entire tray icon.
        """
        watch_running = False
        service = getattr(s, "_watch_service", None)
        if service is not None:
            try:
                watch_running = bool(service.is_running())
            except Exception:
                watch_running = False
        watch_label = "停止内容监控" if watch_running else "启动内容监控"
        watch_callback = s._tray_watch_stop if watch_running else s._tray_watch_start
        return pystray.Menu(
            pystray.MenuItem("显示窗口", s._show_window, default=True),
            pystray.MenuItem("开始运行", s._tray_start),
            pystray.MenuItem("停止运行", s._tray_stop),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(watch_label, watch_callback, enabled=service is not None),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", s._tray_quit),
        )

    def _init_tray(s):
        """初始化系统托盘"""
        if not TRAY_SUPPORT:
            return

        # 创建托盘图标
        s.tray_icon = pystray.Icon(
            "LinuxDoHelper",
            create_tray_image("#0f3460"),
            "Linux.do 刷帖助手 - 就绪",
            s._build_tray_menu(),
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
            elif getattr(s.bot, "lottery_mode", False):
                tooltip += "模式: 新帖监控\n"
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
        s._post_ui(s._do_show_window)

    def _do_show_window(s):
        """在主线程中显示窗口"""
        s.rt.deiconify()
        s.rt.lift()
        s.rt.focus_force()

    def _tray_start(s, icon=None, item=None):
        """从托盘启动"""
        s._post_ui(s._start)

    def _tray_stop(s, icon=None, item=None):
        """从托盘停止"""
        s._post_ui(s._stop)

    def _tray_quit(s, icon=None, item=None):
        """从托盘退出"""
        if s.tray_icon:
            s.tray_icon.stop()
        s._post_ui(s._close)

    def _on_close_window(s):
        """窗口关闭按钮处理 - 最小化到托盘"""
        s._flush_gui_settings()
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
        x = max((sw - w) // 2, 0)
        y = max((sh - h) // 2, 0)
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
        s._flush_gui_settings()
        if TRAY_SUPPORT and s.tray_icon:
            s.rt.withdraw()  # 最小化到托盘
        else:
            s.rt.iconify()

    def _on_restore(s, event):
        """恢复窗口"""
        pass  # 不再需要overrideredirect

    def _close(s):
        """关闭窗口"""
        s._flush_gui_settings()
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
        # Watch tab owns a long-lived WatchStore; release it before the
        # window goes away so the SQLite connection does not survive into
        # the next process invocation on Windows file locks.
        s._close_watch_service()
        s._close_watch_store()
        if getattr(s, "_ui_queue_poll_job", None) is not None:
            try:
                s.rt.after_cancel(s._ui_queue_poll_job)
            except Exception:
                pass
            s._ui_queue_poll_job = None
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
        notebook.add(main_tab, text="普通浏览")
        s._browse_tab = main_tab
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

        s.mode_var = tk.StringVar(
            value=s._choice_setting(
                "browse",
                "run_mode",
                "endless",
                {"endless", "topics", "time"},
            )
        )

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

        s.topics_var = tk.StringVar(value=str(s._setting("browse", "topics", "50")))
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

        s.time_var = tk.StringVar(
            value=str(s._setting("browse", "time_minutes", "30"))
        )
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

        s.browse_mode_var = tk.StringVar(
            value=s._choice_setting("browse", "browse_mode", "deep", {"deep", "quick"})
        )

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
        s.proxy_var = tk.StringVar(
            value=str(s._setting("browse", "proxy", s.cfg["proxy"]))
        )
        tk.Entry(
            ctrl,
            textvariable=s.proxy_var,
            width=18,
            bg="#16213e",
            fg="#eaeaea",
            insertbackground="#eaeaea",
        ).pack(side=tk.LEFT, padx=5)

        s.browse_start_btn = tk.Button(
            ctrl,
            text="开始",
            command=s._start_browse,
            width=10,
            bg="#0f3460",
            fg="white",
            font=(FONT_FAMILY, 10, "bold"),
        )
        s.browse_start_btn.pack(side=tk.LEFT, padx=10)
        s.browse_stop_btn = tk.Button(
            ctrl,
            text="停止",
            command=s._stop,
            width=8,
            bg="#e94560",
            fg="white",
            state=tk.DISABLED,
        )
        s.browse_stop_btn.pack(side=tk.LEFT)

        # 倒计时/倒计数显示
        s.browse_countdown_var = tk.StringVar(value="")
        s.browse_countdown_label = tk.Label(
            ctrl,
            textvariable=s.browse_countdown_var,
            bg="#1a1a2e",
            fg="#00d9ff",
            font=(FONT_FAMILY, 10, "bold"),
        )
        s.browse_countdown_label.pack(side=tk.LEFT, padx=15)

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

        s.browse_cat_vars = {}
        for cat in s.cats:
            var = tk.BooleanVar(value=cat.get("e", True))
            s.browse_cat_vars[cat["n"]] = var
            cb = tk.Checkbutton(
                left,
                text=cat["n"],
                variable=var,
                bg="#1a1a2e",
                fg="#eaeaea",
                selectcolor="#0f3460",
                activebackground="#1a1a2e",
                command=lambda n=cat["n"], v=var: s._toggle_cat(n, v, target="browse"),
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
        s.browse_log = scrolledtext.ScrolledText(
            right,
            height=14,
            bg="#16213e",
            fg="#eaeaea",
            font=(FONT_MONO, 9),
            insertbackground="#eaeaea",
        )
        s.browse_log.pack(fill=tk.BOTH, expand=True, pady=5)
        s.browse_log.config(state=tk.DISABLED)

        # 参数设置
        param = tk.Frame(right, bg="#1a1a2e")
        param.pack(fill=tk.X, pady=5)

        # 第一行：点赞率和 AI 回复触发率
        param_row1 = tk.Frame(param, bg="#1a1a2e")
        param_row1.pack(fill=tk.X, pady=2)

        # 自动点赞开关（默认关闭）
        s.enable_like_var = tk.BooleanVar(
            value=s._bool_setting("browse", "enable_like", False)
        )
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
        s.like_var = tk.StringVar(
            value=str(s._setting("browse", "like_percent", "30"))
        )
        tk.Entry(
            param_row1, textvariable=s.like_var, width=4, bg="#16213e", fg="#eaeaea"
        ).pack(side=tk.LEFT)
        tk.Label(param_row1, text="%", bg="#1a1a2e", fg="#eaeaea").pack(
            side=tk.LEFT, padx=(0, 15)
        )

        tk.Label(
            param_row1,
            text="通用 AI 回复已拆分到“通用AI回复”标签页",
            bg="#1a1a2e",
            fg="#ffaa00",
            font=(FONT_FAMILY, 9, "bold"),
        ).pack(side=tk.LEFT, padx=(10, 0))

        # 第二行：等待时间
        param_row2 = tk.Frame(param, bg="#1a1a2e")
        param_row2.pack(fill=tk.X, pady=2)

        # 等待时间开关
        s.enable_wait_var = tk.BooleanVar(
            value=s._bool_setting("browse", "enable_wait", True)
        )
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
        s.wait_var = tk.StringVar(
            value=str(s._setting("browse", "wait_range", "1-3"))
        )
        tk.Entry(
            param_row2, textvariable=s.wait_var, width=6, bg="#16213e", fg="#eaeaea"
        ).pack(side=tk.LEFT)
        tk.Label(param_row2, text="秒", bg="#1a1a2e", fg="#eaeaea").pack(
            side=tk.LEFT, padx=(0, 5)
        )
        tk.Label(
            param_row2,
            text="通用 AI 的上下文/间隔/屏蔽关键词等配置，请到“通用AI回复”标签页调整",
            bg="#1a1a2e",
            fg="#888888",
            font=(FONT_FAMILY, 8),
        ).pack(side=tk.LEFT, padx=(12, 8))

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

        s.browse_stats_topic = tk.StringVar(value="帖子: 0")
        s.browse_stats_floors = tk.StringVar(value="爬楼: 0")
        s.browse_stats_total = tk.StringVar(value="已读: 0")
        s.browse_stats_like = tk.StringVar(value="点赞: 0")
        s.browse_stats_reply = tk.StringVar(value="回复: 0")

        tk.Label(
            stats_inner,
            textvariable=s.browse_stats_topic,
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(FONT_FAMILY, 10),
        ).pack(side=tk.LEFT, padx=10)
        tk.Label(
            stats_inner,
            textvariable=s.browse_stats_floors,
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(FONT_FAMILY, 10),
        ).pack(side=tk.LEFT, padx=10)
        tk.Label(
            stats_inner,
            textvariable=s.browse_stats_total,
            bg="#1a1a2e",
            fg="#00ff88",
            font=(FONT_FAMILY, 10, "bold"),
        ).pack(side=tk.LEFT, padx=10)
        tk.Label(
            stats_inner,
            textvariable=s.browse_stats_like,
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(FONT_FAMILY, 10),
        ).pack(side=tk.LEFT, padx=10)
        tk.Label(
            stats_inner,
            textvariable=s.browse_stats_reply,
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(FONT_FAMILY, 10),
        ).pack(side=tk.LEFT, padx=10)

        s._bind_output_widgets(
            log_widget=s.browse_log,
            countdown_var=s.browse_countdown_var,
            stats_topic=s.browse_stats_topic,
            stats_floors=s.browse_stats_floors,
            stats_total=s.browse_stats_total,
            stats_like=s.browse_stats_like,
            stats_reply=s.browse_stats_reply,
        )

        # 通用 AI 回复 tab
        s._init_lottery_ai_tab()

        # C2: AI 草稿预览 tab
        s._init_draft_tab()

        # 内容监控 tab (P3-1)
        s._init_watch_tab()
        s._bind_gui_settings_autosave()

    def _bind_output_widgets(
        s,
        *,
        log_widget,
        countdown_var,
        stats_topic,
        stats_floors,
        stats_total,
        stats_like,
        stats_reply,
    ):
        """绑定当前运行使用的日志/统计控件。"""
        s.log = log_widget
        s.countdown_var = countdown_var
        s.stats_topic = stats_topic
        s.stats_floors = stats_floors
        s.stats_total = stats_total
        s.stats_like = stats_like
        s.stats_reply = stats_reply

    def _set_run_buttons(s, running):
        """统一维护普通浏览 / 通用AI回复两组启动按钮状态。"""
        start_state = tk.DISABLED if running else tk.NORMAL
        stop_state = tk.NORMAL if running else tk.DISABLED
        for attr in ("browse_start_btn", "ai_start_btn"):
            btn = getattr(s, attr, None)
            if btn is not None:
                btn.config(state=start_state)
        for attr in ("browse_stop_btn", "ai_stop_btn"):
            btn = getattr(s, attr, None)
            if btn is not None:
                btn.config(state=stop_state)

    def _current_notebook_tab_label(s):
        try:
            return s.notebook.tab(s.notebook.select(), "text")
        except Exception:
            return "普通浏览"

    def _resolve_ai_keyword_default(s):
        if _get_linuxdo_settings is not None:
            try:
                lottery_settings = getattr(_get_linuxdo_settings(), "lottery", None)
                if lottery_settings is not None:
                    value = ",".join(getattr(lottery_settings, "include_keywords", ()) or ())
                    value = value.strip()
                    if value:
                        return value
                value = (_get_linuxdo_settings().ai_reply.keywords or "").strip()
                if value:
                    return value
            except Exception:
                pass
        if AI_CFG is not None:
            try:
                value = (getattr(AI_CFG, "ai_reply_keywords", "") or "").strip()
                if value:
                    return value
            except Exception:
                pass
        return "抽奖,抽取,送,免费,赠送,活动"

    def _resolve_ai_exclude_keyword_default(s):
        if _get_linuxdo_settings is not None:
            try:
                lottery_settings = getattr(_get_linuxdo_settings(), "lottery", None)
                if lottery_settings is not None:
                    value = ",".join(getattr(lottery_settings, "exclude_keywords", ()) or ())
                    value = value.strip()
                    if value:
                        return value
                value = (getattr(_get_linuxdo_settings().ai_reply, "exclude_keywords", "") or "").strip()
                if value:
                    return value
            except Exception:
                pass
        if AI_CFG is not None:
            try:
                value = (getattr(AI_CFG, "ai_reply_exclude_keywords", "") or "").strip()
                if value:
                    return value
            except Exception:
                pass
        return str(s.cfg.get("ai_reply_exclude_keywords", "") or "").strip()

    def _ai_default_int(s, attr_name, fallback):
        if AI_CFG is not None:
            try:
                return str(int(getattr(AI_CFG, attr_name, fallback) or fallback))
            except Exception:
                pass
        return str(fallback)

    def _init_lottery_ai_tab(s):
        """Lottery AI tab — body lives in ``linux_do_gui_lottery_tab``."""
        _init_lottery_ai_tab_external(
            s,
            font_family=FONT_FAMILY,
            font_mono=FONT_MONO,
            current_ai_reply_mode=_current_ai_reply_mode,
        )

    def _watch_assembly_get(s):
        """Lazily build the shared watch runtime assembly.

        The assembly encapsulates store / runtime / service wiring;
        the rest of this class delegates to it so GUI and Web Admin
        share the same initialization path. Returns ``None`` when the
        ``ai_comment_core`` config is missing so the watch tab
        degrades gracefully.
        """
        existing = getattr(s, "_watch_assembly", None)
        if existing is not None:
            return existing
        if AI_CFG is None or not getattr(AI_CFG, "db_path", ""):
            s._watch_service_init_error = "内容监控存储未初始化（请检查 DB_PATH 配置）"
            return None
        try:
            from watch_runtime import (
                WatchRuntimeAssembly,
                WatchRuntimeConfig,
            )
        except Exception as exc:
            s._watch_service_init_error = f"内容监控模块导入失败：{exc}"
            logging.getLogger(__name__).exception("watch runtime import failed")
            return None
        settings_loader = (
            _get_linuxdo_settings if _get_linuxdo_settings is not None else None
        )
        config = WatchRuntimeConfig(
            db_path=AI_CFG.db_path,
            watch_profile_path=WATCH_PROFILE_PATH,
            settings_loader=settings_loader,
            debug_titles_provider=lambda: _watch_debug_titles_enabled(s),
        )
        assembly = WatchRuntimeAssembly(config)
        s._watch_assembly = assembly
        return assembly

    def _watch_store_get(s):
        """Return the shared watch store, or ``None`` on init failure."""
        existing = getattr(s, "_watch_store", None)
        if existing is not None:
            return existing
        assembly = s._watch_assembly_get()
        if assembly is None:
            return None
        try:
            store = assembly.store()
        except Exception as exc:
            s._watch_service_init_error = str(exc)
            return None
        s._watch_store = store
        return store

    def _close_watch_store(s):
        store = getattr(s, "_watch_store", None)
        if store is None:
            return
        # The assembly owns the underlying store lifetime; closing
        # through it keeps the service and store shutdown in lockstep.
        assembly = getattr(s, "_watch_assembly", None)
        if assembly is not None:
            try:
                assembly.close()
            except Exception:
                pass
            s._watch_assembly = None
        else:
            try:
                store.close()
            except Exception:
                pass
        s._watch_store = None

    def _watch_service_error_message(s):
        return getattr(s, "_watch_service_init_error", None) or "内容监控服务未初始化"

    def _watch_service_get(s):
        """Lazily instantiate the singleton :class:`WatchService`.

        Returns ``None`` when the underlying module fails to import
        (e.g. partial install), matching the graceful-degradation
        contract of :meth:`_watch_store_get`.
        """
        existing = getattr(s, "_watch_service", None)
        if existing is not None:
            return existing
        assembly = s._watch_assembly_get()
        if assembly is None:
            return None
        try:
            service = assembly.service()
        except Exception as exc:
            s._watch_service_init_error = str(exc)
            logging.getLogger(__name__).exception("watch service init failed")
            return None
        s._watch_service = service
        s._watch_service_init_error = None
        return service

    def _watch_schedule_load(s):
        """Load the on-disk watch profile, falling back to defaults."""
        assembly = s._watch_assembly_get()
        if assembly is not None:
            return assembly.schedule_load()
        try:
            from content_watch.watch_profile import load_watch_profile

            return load_watch_profile(WATCH_PROFILE_PATH)
        except Exception:
            from content_watch.watch_profile import DEFAULT_PROFILE

            return DEFAULT_PROFILE

    def _watch_schedule_save(s, profile):
        assembly = s._watch_assembly_get()
        if assembly is not None:
            return assembly.schedule_save(profile)
        from content_watch.watch_profile import save_watch_profile

        return save_watch_profile(profile, WATCH_PROFILE_PATH)

    def _watch_runtime_get(s):
        """Return the cached watch runtime component dict or ``None``."""
        assembly = s._watch_assembly_get()
        if assembly is None:
            return None
        try:
            return assembly.runtime()
        except Exception as exc:
            s._watch_service_init_error = str(exc)
            logging.getLogger(__name__).exception("watch runtime init failed")
            return None

    def _watch_enabled_rule_count(s):
        store = s._watch_store_get()
        if store is None:
            return 0
        try:
            return int(store.summarize_status().active_rule_count)
        except Exception:
            return 0

    async def _watch_scan_tick(s, runtime, service_provider):
        """Delegate to the shared :func:`watch_runtime.run_scan_tick`."""
        from watch_runtime import run_scan_tick

        store = s._watch_store_get()
        await run_scan_tick(
            runtime=runtime,
            store=store,
            service_provider=service_provider,
            debug_titles=lambda: _watch_debug_titles_enabled(s),
        )

    def _watch_push_tick(s, runtime, service_provider):
        """Delegate to the shared :func:`watch_runtime.run_push_tick`."""
        from watch_runtime import run_push_tick

        run_push_tick(
            runtime=runtime,
            store=s._watch_store_get(),
            service_provider=service_provider,
        )

    def _close_watch_service(s):
        service = getattr(s, "_watch_service", None)
        if service is None:
            return
        try:
            service.stop()
        except Exception:
            pass
        s._watch_service = None
        s._watch_service_listener_bound = None

    def _init_watch_tab(s):
        """Content watch tab — body lives in ``linux_do_gui_watch_tab``.

        The controller factory delays :class:`WatchStore` creation
        until the tab actually needs to read from disk; failure modes
        surface inside the tab via ``messagebox`` rather than blocking
        GUI startup.
        """

        def _controller_factory():
            store = s._watch_store_get()
            if store is None:
                raise RuntimeError("内容监控存储未初始化（请检查 DB_PATH 配置）")
            return _WatchTabController(lambda: store)

        from linux_do_gui_watch_tab import WatchTabLifecycle as _Lifecycle

        service = s._watch_service_get()

        def _on_state_change(_snapshot):
            # Snapshot listeners may fire from non-Tk threads; trampoline
            # the UI refresh only when we are already on the Tk main
            # thread. Background-thread notifications are telemetry-only
            # and will be reflected by the normal status poll.
            if threading.current_thread() is not threading.main_thread():
                return
            try:
                s.rt.after(0, s._sync_watch_tray_menu)
                if getattr(s, "_watch_tab", None) is not None:
                    s.rt.after(0, s._watch_tab.refresh_lifecycle_buttons)
            except Exception:
                pass

        def _ensure_watch_service_listener(service):
            if getattr(s, "_watch_service_listener_bound", None) is service:
                return service
            service.add_listener(_on_state_change)
            s._watch_service_listener_bound = service
            return service

        if service is not None:
            _ensure_watch_service_listener(service)

        def _require_watch_service():
            service = s._watch_service_get()
            if service is None:
                raise RuntimeError(s._watch_service_error_message())
            return _ensure_watch_service_listener(service)

        def _summary_provider():
            store = s._watch_store_get()
            if store is None:
                return None
            try:
                return store.summarize_status()
            except Exception:
                return None

        def _open_cdkey_web_admin():
            base_url = "http://localhost:8080"
            if _get_linuxdo_settings is not None:
                try:
                    publisher_settings = _get_linuxdo_settings().publisher
                    base_url = getattr(publisher_settings, "web_ui_domain", "") or base_url
                except Exception:
                    pass
            webbrowser.open(_cdkey_web_admin_url(base_url))

        lifecycle = _Lifecycle(
            start=lambda: _require_watch_service().start(),
            stop=lambda: _require_watch_service().stop(),
            restart=lambda: _require_watch_service().restart(),
            is_running=lambda: bool(
                getattr(s, "_watch_service", None) is not None
                and s._watch_service_get().is_running()
            ),
            snapshot=lambda: _require_watch_service().snapshot(),
            summary_provider=_summary_provider,
            schedule_provider=s._watch_schedule_load,
            save_schedule=s._watch_schedule_save,
            is_available=lambda: s._watch_service_get() is not None,
            open_cdkey_web_admin=_open_cdkey_web_admin,
        )

        _init_watch_tab_external(
            s,
            font_family=FONT_FAMILY,
            font_mono=FONT_MONO,
            controller_factory=_controller_factory,
            lifecycle=lifecycle,
        )

    def _sync_watch_tray_menu(s):
        """Refresh the tray menu so its watch entries reflect service state.

        ``pystray`` rebuilds the menu lazily — replacing ``icon.menu``
        triggers a redraw at the next user interaction. Safe to call
        from the Tk main loop.
        """
        if not TRAY_SUPPORT or getattr(s, "tray_icon", None) is None:
            return
        try:
            s.tray_icon.menu = s._build_tray_menu()
            s.tray_icon.update_menu()
        except Exception:
            pass

    def _tray_watch_start(s, icon=None, item=None):
        service = getattr(s, "_watch_service", None)
        if service is None:
            return
        try:
            service.start()
        except Exception:
            logging.getLogger(__name__).exception("tray watch start failed")

    def _tray_watch_stop(s, icon=None, item=None):
        service = getattr(s, "_watch_service", None)
        if service is None:
            return
        try:
            service.stop()
        except Exception:
            logging.getLogger(__name__).exception("tray watch stop failed")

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

        columns = ("source_category", "topic_id", "title", "decided_at")
        s._draft_tree = ttk.Treeview(
            tree_frame,
            columns=columns,
            show="headings",
            height=10,
            style="Draft.Treeview",
        )
        s._draft_tree.heading("source_category", text="版块")
        s._draft_tree.heading("topic_id", text="Topic")
        s._draft_tree.heading("title", text="标题")
        s._draft_tree.heading("decided_at", text="生成时间")
        s._draft_tree.column("source_category", width=120, anchor="w", stretch=False)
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

    def _ensure_draft_storage_ready(s):
        """确保草稿页依赖的 posts 表与 AI reply 列已就绪。"""
        return _ensure_ai_draft_storage_ready()

    def _draft_refresh(s):
        """Reload the draft list via the ``ai_reply_storage`` facade.

        GUI 不再直接 import ``storage.fetch_drafted_posts`` —— 那样
        会把 SQLite 细节漏到 GUI 层。facade 隐藏底层后端，后续若切
        MySQL 这里无需改（D0e）。
        """
        if _list_review_drafts is None:
            s._draft_status.set("LinuxDo 包不可用")
            return
        ok, message = s._ensure_draft_storage_ready()
        if not ok:
            s._draft_status.set(message)
            return
        try:
            rows = _list_review_drafts(limit=50)
        except Exception as e:
            s._draft_status.set(f"查询失败: {e}")
            return

        s._draft_tree.delete(*s._draft_tree.get_children())
        s._draft_rows = {}
        for row in rows:
            post_id = row.post_id
            topic_id = row.topic_id
            url = row.url
            source_category = row.source_category
            title = row.title
            draft = row.draft
            decided_at = row.decided_at
            iid = str(post_id)
            s._draft_rows[iid] = (post_id, topic_id, url, source_category, title, draft, decided_at)
            ts = (
                datetime.fromtimestamp(decided_at).strftime("%Y-%m-%d %H:%M")
                if decided_at
                else "-"
            )
            s._draft_tree.insert(
                "", tk.END, iid=iid,
                values=(source_category, topic_id if topic_id is not None else "-", title[:80], ts),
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
        _post_id, _topic_id, _url, _source_category, _title, draft, _ts = row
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

    def _draft_log(s, msg):
        """Log draft publishing messages without depending on a run tab log binding."""
        logging.getLogger(__name__).info("[draft] %s", msg)

        def update():
            try:
                s._draft_status.set(str(msg))
            except Exception:
                pass

        s._post_ui(update)

    def _draft_publish(s):
        row = s._selected_draft_row()
        if row is None:
            return
        post_id, topic_id, url, _source_category, title, draft, _ts = row
        if topic_id is None:
            messagebox.showerror("发布失败", "该草稿缺少 topic_id，无法发布")
            return
        if _mark_draft_published is None:
            messagebox.showerror("发布失败", "草稿状态更新模块不可用")
            return
        try:
            proxy_value = s._sanitize_configured_proxy(
                s.ai_proxy_var.get(),
                var_attr_name="ai_proxy_var",
            )
            s.cfg["proxy"] = proxy_value
            s._flush_gui_settings()
        except Exception:
            proxy_value = str(s.cfg.get("proxy", ""))

        s._draft_set_actions_enabled(False)
        s._draft_status.set(f"正在用浏览器发布 topic {topic_id}...")
        s._run_draft_action(
            lambda: s._publish_draft_via_browser(
                post_id=post_id,
                topic_id=topic_id,
                url=url,
                title=title,
                draft=draft,
                proxy=proxy_value,
            ),
            on_result=lambda r: s._on_publish_result(post_id, r),
        )

    def _publish_draft_via_browser(s, *, post_id, topic_id, url, title, draft, proxy):
        """Publish an approved draft through the browser session.

        Manual approval should reuse the same browser composer path as GUI live
        replies. The API publisher is more likely to fail on CSRF/Cloudflare.
        """
        if not draft or not str(draft).strip():
            return SimpleNamespace(outcome="failed", reason="empty_draft", error="草稿内容为空")
        if not _live_publish_allowed():
            return SimpleNamespace(
                outcome="blocked",
                reason="live_mode_required",
                error="发布草稿要求 settings.ai_reply.mode == 'live'",
            )

        bot_cfg = s.cfg.copy()
        bot_cfg["proxy"] = proxy
        bot = Bot(
            bot_cfg,
            [],
            s._draft_log,
            mode="topics",
            target_value=1,
            enable_like=False,
            enable_reply=False,
            enable_wait=True,
            browse_mode="quick",
            ai_mode_override=None,
        )

        try:
            if not bot.start():
                return SimpleNamespace(outcome="failed", reason="browser_start_failed", error="浏览器启动失败")
            if not bot.check_login(wait_for_login=True, max_wait=120, check_interval=5):
                return SimpleNamespace(outcome="failed", reason="login_failed", error="登录检查失败或超时")

            target_url = bot._normalize_topic_url(url) or f"{bot.cfg['base']}/t/{topic_id}"
            bot.lg(f"[review] 打开待发布草稿: {title}")
            if not bot._safe_get(
                target_url,
                reason="待审草稿帖子加载",
                retries=2,
                strict_challenge_check=True,
            ):
                return SimpleNamespace(outcome="failed", reason="topic_load_failed", error=target_url)

            # Settings can be changed while the operator is completing login
            # or while the browser is loading the topic; check again at the
            # irreversible composer-submit boundary.
            if not _live_publish_allowed():
                return SimpleNamespace(
                    outcome="blocked",
                    reason="live_mode_required",
                    error="发布草稿要求 settings.ai_reply.mode == 'live'",
                )
            if not bot.do_reply(str(draft).strip()):
                return SimpleNamespace(outcome="failed", reason="browser_publish_failed", error="浏览器页面提交失败")

            if not _mark_draft_published(post_id, str(draft).strip()):
                return SimpleNamespace(outcome="failed", reason="mark_published_failed", error="回复已提交，但数据库状态更新失败")

            return SimpleNamespace(outcome="published", reason="", draft=str(draft).strip())
        except Exception as e:
            return SimpleNamespace(outcome="failed", reason="publish_exception", error=f"{type(e).__name__}: {e}")
        finally:
            try:
                bot.close()
            except Exception as e:
                logging.getLogger(__name__).exception("Failed to close draft publish browser: %s", e)

    def _draft_discard(s):
        row = s._selected_draft_row()
        if row is None:
            return
        post_id, topic_id, _url, _source_category, _title, _draft, _ts = row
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
        post_id, topic_id, _url, _source_category, _title, _draft, _ts = row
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

    def _run_draft_action(s, action, on_result):
        """Run a blocking draft action in a worker and return through the queue."""
        def target():
            try:
                result = action()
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
            logging.getLogger(__name__).error(
                "Draft publish failed: post_id=%s reason=%s error=%s",
                post_id,
                reason,
                err,
            )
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

    def _toggle_cat(s, name, var, target="browse"):
        cats = s.cats if target == "browse" else s.ai_cats
        for cat in cats:
            if cat["n"] == name:
                cat["e"] = var.get()
                break
        s._schedule_save_gui_settings()

    def _on_reply_toggle(s):
        """AI 自动回复开关切换时的处理"""
        if s.enable_reply_var.get():
            # 用户启用了 AI 自动回复，显示风险提醒
            result = messagebox.askokcancel(
                "风险提醒",
                "⚠️ AI 自动回复功能风险提示\n\n"
                "仅当 settings.ai_reply.mode=live 时，GUI 才会自动提交评论：\n"
                "• 评论不再使用固定模板，而是结合帖子内容和现有回复风格生成\n"
                "• 数据隐私：启用后，当前帖子的标题/正文/已有回复会被上传到\n"
                "  当前配置的 AI 服务（由 AI_BACKEND / AI_API_KEY / AI_MODEL_NAME 控制）用于生成评论；\n"
                "  请确认帖子内容可被第三方处理后再开启\n"
                "• 据社区反馈，L站可能存在检测自动回复的机制\n"
                "• 曾有用户因自动回复被举报\n"
                "• 可能影响账号信任等级\n"
                "• 建议仅监控少量板块、设置足够浏览等待，并谨慎使用\n\n"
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

        s._post_ui(update)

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

        s._post_ui(update)

    def _update_countdown(s, text):
        """更新倒计时显示"""

        def update():
            s.countdown_var.set(text)

        s._post_ui(update)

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

        s._post_ui(log)

    def _start(s):
        tab_label = s._current_notebook_tab_label()
        if tab_label == "通用AI回复":
            s._start_lottery()
            return
        if tab_label == "AI 草稿":
            messagebox.showinfo("提示", "请切换到“普通浏览”或“通用AI回复”标签页后再启动。")
            return
        s._start_browse()

    def _parse_wait_range(s, raw_value, default_min, default_max):
        try:
            parts = str(raw_value).split("-")
            wait_min = float(parts[0])
            wait_max = float(parts[1]) if len(parts) > 1 else float(parts[0])
            return wait_min, wait_max
        except Exception:
            return default_min, default_max

    def _resolve_target_value(s, mode, topics_value, time_value, default_topics, default_time):
        target_value = 0
        if mode == "topics":
            try:
                target_value = int(topics_value)
            except Exception:
                target_value = default_topics
        elif mode == "time":
            try:
                target_value = int(time_value)
            except Exception:
                target_value = default_time
        return target_value

    def _sanitize_configured_proxy(s, value, *, var_attr_name=None):
        proxy, warning = _runtime_helpers.sanitize_browser_proxy(value)
        if var_attr_name:
            var = getattr(s, var_attr_name, None)
            try:
                if var is not None and var.get() != proxy:
                    var.set(proxy)
            except Exception:
                pass
        if warning:
            try:
                s.lg(warning)
            except Exception:
                print(warning)
        return proxy

    def _apply_lottery_runtime_settings(s):
        lottery_profile = s._collect_lottery_profile()
        s.lottery_profile = lottery_profile
        s.lottery_form_settings = s._lottery_profile_to_form_settings(lottery_profile)
        if _build_lottery_settings_from_mapping is not None:
            lottery_settings = _build_lottery_settings_from_mapping(lottery_profile)
        else:
            lottery_settings = None
        _apply_lottery_runtime_overrides(
            s.cfg,
            lottery_settings,
            log=s._lg,
            headless=s.cfg.get("headless", False),
            profile_dir=s.cfg.get("profile_dir"),
        )
        try:
            s.ai_interval_var.set("0")
        except Exception:
            pass
        s._lottery_detector = None

    def _start_browse(s):
        if s.th and s.th.is_alive():
            return
        s._bind_output_widgets(
            log_widget=s.browse_log,
            countdown_var=s.browse_countdown_var,
            stats_topic=s.browse_stats_topic,
            stats_floors=s.browse_stats_floors,
            stats_total=s.browse_stats_total,
            stats_like=s.browse_stats_like,
            stats_reply=s.browse_stats_reply,
        )
        s._sanitize_configured_proxy(s.proxy_var.get(), var_attr_name="proxy_var")
        s._flush_gui_settings()
        for cat in s.cats:
            var = s.browse_cat_vars.get(cat["n"])
            if var is not None:
                cat["e"] = bool(var.get())

        s.cfg["proxy"] = s.proxy_var.get()
        try:
            s.cfg["like_rate"] = int(s.like_var.get()) / 100
        except:
            s.cfg["like_rate"] = 0.3
        s.cfg["reply_rate"] = 0.0
        s.cfg["wait_min"], s.cfg["wait_max"] = s._parse_wait_range(s.wait_var.get(), 1, 3)
        s.cfg["recent_days"] = int(CFG.get("recent_days", 30))
        s.cfg["ai_context_reply_target"] = 0

        s._set_run_buttons(True)
        s.status.set("运行中...")
        s._update_tray_status("运行中")
        s.initial_requirements = []

        mode = s.mode_var.get()
        target_value = s._resolve_target_value(
            mode, s.topics_var.get(), s.time_var.get(), default_topics=50, default_time=30
        )
        enable_like = s.enable_like_var.get()
        enable_wait = s.enable_wait_var.get()
        browse_mode = s.browse_mode_var.get()
        if not any(c.get("e", True) for c in s.cats):
            messagebox.showwarning("提示", "普通浏览至少需要勾选一个板块。")
            s._set_run_buttons(False)
            s.status.set("就绪")
            s._update_tray_status("就绪")
            return

        s.bot = Bot(
            s.cfg.copy(),
            [c.copy() for c in s.cats],
            s._lg,
            s._update_info,
            s._update_progress,
            s._update_countdown,
            mode=mode,
            target_value=target_value,
            enable_like=enable_like,
            enable_reply=False,
            enable_wait=enable_wait,
            browse_mode=browse_mode,
            ai_mode_override=None,
        )
        s.th = threading.Thread(target=s._run, daemon=True)
        s.th.start()

    def _start_lottery(s):
        if s.th and s.th.is_alive():
            return
        s._bind_output_widgets(
            log_widget=s.ai_log,
            countdown_var=s.ai_countdown_var,
            stats_topic=s.ai_stats_topic,
            stats_floors=s.ai_stats_floors,
            stats_total=s.ai_stats_total,
            stats_like=s.ai_stats_like,
            stats_reply=s.ai_stats_reply,
        )
        s._sanitize_configured_proxy(s.ai_proxy_var.get(), var_attr_name="ai_proxy_var")
        s._flush_gui_settings()
        if not s.enable_reply_var.get():
            messagebox.showinfo("提示", "请先在“通用AI回复”标签页勾选“启用通用AI回复”。")
            return

        for cat in s.ai_cats:
            var = s.ai_cat_vars.get(cat["n"])
            if var is not None:
                cat["e"] = bool(var.get())

        s.cfg["proxy"] = s.ai_proxy_var.get()
        s.cfg["like_rate"] = 0.0
        s.cfg["reply_rate"] = 1.0
        s.cfg["wait_min"], s.cfg["wait_max"] = s._parse_wait_range(s.ai_wait_var.get(), 3, 8)
        s._apply_lottery_runtime_settings()

        s._set_run_buttons(True)
        s.status.set("运行中...")
        s._update_tray_status("运行中")
        s.initial_requirements = []

        mode = s.ai_run_mode_var.get()
        target_value = s._resolve_target_value(
            mode, s.ai_topics_var.get(), s.ai_time_var.get(), default_topics=20, default_time=30
        )
        if not any(c.get("e", True) for c in s.ai_cats):
            messagebox.showwarning("提示", "通用AI 至少需要勾选一个监控板块。")
            s._set_run_buttons(False)
            s.status.set("就绪")
            s._update_tray_status("就绪")
            return

        s.bot = Bot(
            s.cfg.copy(),
            [c.copy() for c in s.ai_cats],
            s._lg,
            s._update_info,
            s._update_progress,
            s._update_countdown,
            mode=mode,
            target_value=target_value,
            enable_like=False,
            enable_reply=True,
            enable_wait=s.ai_enable_wait_var.get(),
            browse_mode="quick",
            ai_mode_override=s.ai_reply_mode_var.get(),
            lottery_mode=True,
        )
        s.th = threading.Thread(target=s._run, daemon=True)
        s.th.start()

    def _run(s):
        try:
            s.bot.run_session()
        finally:
            s._post_ui(s._done)

    def _done(s):
        s._set_run_buttons(False)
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
