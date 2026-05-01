from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from seleniumbase import Driver

from ai_comment_core.cloudflare import CloudflareDetector


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_PROFILE_DIR = PROJECT_ROOT / "browser_data" / "uc_profile"


class ChallengeHandler:
    """挑战处理策略类，支持重试和配置。"""

    def __init__(self, config: Optional[Dict[str, Any]] = None, logger: Optional[Any] = None):
        self.config = config or {}
        self.default_wait = self.config.get("challenge_wait_time", 4.0)
        self.max_retries = self.config.get("challenge_max_retries", 3)
        self.logger = logger

    def _log(self, level: str, message: str) -> None:
        prefixed = "[CHALLENGE] " + message
        if self.logger and hasattr(self.logger, level):
            getattr(self.logger, level)(prefixed)
            return
        print(prefixed)

    def handle(self, driver: Any, wait_time: Optional[float] = None, strict: bool = False) -> bool:
        """尝试处理挑战；仅在检测到挑战且处理成功时返回 True。"""
        if wait_time is None:
            wait_time = self.default_wait

        detector = CloudflareDetector()
        if not detector.has_challenge(driver, strict=strict):
            return False

        for attempt in range(1, self.max_retries + 1):
            if attempt > 1 and not detector.has_challenge(driver, strict=True):
                self._log("info", "挑战页已消失，视为处理成功")
                return True

            challenge_type = detector.get_challenge_type(driver)
            self._log(
                "warning",
                "检测到 %s 挑战 (尝试 %s/%s, strict=%s)"
                % (challenge_type, attempt, self.max_retries, strict),
            )

            handled = self._try_handle_with_seleniumbase(driver, challenge_type)
            if not handled:
                self._log("debug", "当前驱动未能执行任何内置挑战处理动作")
            else:
                time.sleep(wait_time)
                if not detector.has_challenge(driver, strict=True):
                    self._log("info", "挑战处理成功")
                    return True

            if attempt == self.max_retries:
                self._log("warning", "挑战处理已达到最大重试次数")
                return False

            time.sleep(1.5 ** attempt)

        return False

    def _try_handle_with_seleniumbase(self, driver: Any, challenge_type: str) -> bool:
        """调用 SeleniumBase 内置处理方法。"""
        handler_orders = {
            "cloudflare": ["uc_gui_click_cf", "uc_gui_click_captcha", "solve_captcha"],
            "turnstile": ["uc_gui_click_captcha", "solve_captcha", "uc_gui_click_cf"],
            "unknown": ["uc_gui_click_cf", "uc_gui_click_captcha", "solve_captcha"],
        }
        handlers = handler_orders.get(challenge_type, handler_orders["unknown"])
        for handler_name in handlers:
            if not hasattr(driver, handler_name):
                continue
            try:
                getattr(driver, handler_name)()
                self._log("debug", "已执行处理动作: %s" % handler_name)
                return True
            except Exception:
                continue
        return False


def profile_has_browser_state(profile_dir=None) -> bool:
    """判断用户数据目录是否已有可复用的浏览器状态。"""
    target_dir = Path(
        profile_dir or os.environ.get("LINUXDO_USER_DATA_DIR") or DEFAULT_PROFILE_DIR
    )
    candidates = [
        target_dir / "Default" / "Cookies",
        target_dir / "Default" / "Network" / "Cookies",
        target_dir / "Default" / "Preferences",
        target_dir / "Local State",
    ]
    return any(path.exists() for path in candidates)


def save_cookies(driver: Any, cookies_path: Path = None) -> bool:
    """保存登录态 Cookie 到文件（推荐方式，比完整 profile 更稳定）。"""
    if cookies_path is None:
        cookies_path = Path("browser_data") / "cookies.json"
    cookies_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        cookies = driver.get_cookies()
        import json
        with open(cookies_path, "w", encoding="utf-8") as f:
            json.dump(cookies, f, ensure_ascii=False, indent=2)
        print(f"[COOKIE] 已保存 {len(cookies)} 个 Cookie 到 {cookies_path}")
        return True
    except Exception as e:
        print(f"[COOKIE] 保存失败: {e}")
        return False


def load_cookies(driver: Any, cookies_path: Path = None, domain: str = "linux.do") -> bool:
    """加载 Cookie 并注入浏览器。必须先访问域名才能成功 add_cookie。"""
    if cookies_path is None:
        cookies_path = Path("browser_data") / "cookies.json"
    if not cookies_path.exists():
        return False

    try:
        import json
        with open(cookies_path, "r", encoding="utf-8") as f:
            raw_cookies = json.load(f)

        if isinstance(raw_cookies, dict):
            cookies = [
                {
                    "name": name,
                    "value": value,
                    "domain": domain,
                    "path": "/",
                }
                for name, value in raw_cookies.items()
                if value is not None and value != ""
            ]
        elif isinstance(raw_cookies, list):
            cookies = raw_cookies
        else:
            print(f"[COOKIE] 不支持的 cookie 格式: {type(raw_cookies)!r}")
            return False

        blocked_names = {
            "email",
            "destination_url",
            "sso_destination_url",
        }
        cookies = [
            cookie for cookie in cookies
            if (cookie or {}).get("name") not in blocked_names
        ]

        # 先访问域名建立上下文
        driver.get(f"https://{domain}")
        time.sleep(2)

        added = 0
        for cookie in cookies:
            # 清理不必要的字段，避免 add_cookie 报错
            cookie.pop("sameSite", None)
            cookie.pop("expirationDate", None)
            try:
                driver.add_cookie(cookie)
                added += 1
            except Exception:
                continue

        print(f"[COOKIE] 已注入 {added}/{len(cookies)} 个 Cookie")
        # 刷新页面使 Cookie 生效
        driver.get(f"https://{domain}")
        time.sleep(3)
        return True
    except Exception as e:
        print(f"[COOKIE] 加载失败: {e}")
        return False


def _merge_no_proxy_hosts(existing: Optional[str], hosts: Iterable[str]) -> str:
    """合并 no_proxy 设置，避免本地连接被代理劫持。"""
    values = [item.strip() for item in (existing or "").split(",") if item.strip()]
    for host in hosts:
        if host not in values:
            values.append(host)
    return ",".join(values)


def ensure_local_driver_bypass() -> None:
    """避免 WebDriver 到 localhost 的连接被系统代理劫持。"""
    hosts = ["localhost", "127.0.0.1"]
    os.environ["NO_PROXY"] = _merge_no_proxy_hosts(os.environ.get("NO_PROXY"), hosts)
    os.environ["no_proxy"] = _merge_no_proxy_hosts(os.environ.get("no_proxy"), hosts)


def _cleanup_profile_locks(profile_dir: Path) -> None:
    """清理 profile 中的锁文件和缓存，解决 'failed to close window' 和 session 问题。不再全局杀 chrome 以避免误杀新启动的浏览器。"""
    # 1. 删除锁文件
    lock_patterns = [
        "SingletonLock",
        "SingletonCookie",
        "SingletonSocket",
        "Lockfile",
        "Current Session",
        "Current Tabs",
    ]
    for pattern in lock_patterns:
        for p in profile_dir.rglob(pattern):
            try:
                if p.exists():
                    p.unlink()
                    print(f"[CLEANUP] 已移除锁文件: {p}")
            except Exception as e:
                print(f"[CLEANUP] 无法删除 {p}: {e}")

    # 2. 清理可能导致问题的缓存目录 (不删整个 Default)
    for bad_dir_name in ["Crash Reports", "GPUCache", "Code Cache", "Cache/Cache_Data"]:
        bad_path = profile_dir / bad_dir_name
        if bad_path.exists():
            try:
                import shutil
                shutil.rmtree(bad_path, ignore_errors=True)
                print(f"[CLEANUP] 已清理缓存目录: {bad_path}")
            except Exception as e:
                print(f"[CLEANUP] 清理缓存失败: {e}")

    print(f"[CLEANUP] Profile 清理完成: {profile_dir}")


class SBElement:
    """兼容旧 DrissionPage 调用习惯的最小适配层。"""

    def __init__(self, page: "SBPage", element: Any):
        self.page = page
        self.element = element

    def clear(self):
        try:
            self.element.clear()
        except Exception:
            self.element.send_keys(Keys.CONTROL, "a")
            self.element.send_keys(Keys.DELETE)
        return self

    def input(self, text: str):
        self.page.driver.execute_script("arguments[0].focus();", self.element)
        self.element.send_keys(text)
        return self

    def click(self):
        self.page.driver.execute_script(
            "arguments[0].scrollIntoView({block:'center', inline:'center'});",
            self.element,
        )
        try:
            self.element.click()
        except Exception:
            self.page.driver.execute_script("arguments[0].click();", self.element)
        return self

    def attr(self, name: str) -> Optional[str]:
        return self.element.get_attribute(name)


class SBPage:
    """页面封装：显式控制挑战处理。"""

    def __init__(
        self,
        driver: Any,
        headless: bool = False,
        reconnect_time: float = 2.4,
        challenge_config: Optional[Dict[str, Any]] = None,
        logger: Optional[Any] = None,
    ):
        self.driver = driver
        self.headless = headless
        self.reconnect_time = reconnect_time
        self.challenge_handler = ChallengeHandler(challenge_config, logger=logger)
        self.detector = CloudflareDetector()

    @property
    def title(self) -> str:
        return self.driver.title if self.driver else ""

    @property
    def url(self) -> str:
        return self.driver.current_url if self.driver else ""

    @property
    def page_source(self) -> str:
        return self.driver.page_source if self.driver else ""

    def get(
        self,
        url: str,
        auto_handle_challenge: bool = True,
        wait_time: Optional[float] = None,
    ) -> None:
        """导航并可选择是否自动处理挑战（默认兼容原有行为）。"""
        if (
            not self.headless
            and hasattr(self.driver, "uc_open_with_reconnect")
            and url.startswith(("http://", "https://"))
        ):
            self.driver.uc_open_with_reconnect(url, self.reconnect_time)
        else:
            self.driver.get(url)

        if auto_handle_challenge and not self.headless:
            self.try_handle_bot_challenge(wait_time=wait_time)

    def ele(self, selector: str, timeout: int = 10) -> Optional[SBElement]:
        try:
            element = WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, selector))
            )
            return SBElement(self, element)
        except TimeoutException:
            return None

    def run_js(self, script: str) -> Any:
        return self.driver.execute_script(script)

    def stop_loading(self) -> bool:
        try:
            self.driver.execute_script("window.stop();")
            return True
        except Exception:
            return False

    def save_screenshot(self, path: Any) -> bool:
        return self.driver.save_screenshot(str(path))

    def quit(self) -> None:
        if self.driver:
            self.driver.quit()

    def try_handle_bot_challenge(self, wait_time: Optional[float] = None, strict: bool = False) -> bool:
        """支持配置化重试和严格检测模式。"""
        if self.headless:
            return False
        return self.challenge_handler.handle(
            driver=self.driver,
            wait_time=wait_time,
            strict=strict,
        )

    def has_human_verification(self, strict: bool = True) -> bool:
        """检测当前页面是否存在挑战页。"""
        return self.detector.has_challenge(self.driver, strict=strict)


def create_uc_page(
    *,
    headless: bool = False,
    proxy: Optional[str] = None,
    user_data_dir: Optional[str] = None,
    window_size: str = "1920,1080",
    locale: str = "zh-CN",
    reconnect_time: float = 2.4,
    extra_args: Optional[List[str]] = None,
    challenge_config: Optional[Dict[str, Any]] = None,
    logger: Optional[Any] = None,
) -> SBPage:
    """
    创建 UC 浏览器实例。

    challenge_config 支持：
        - challenge_wait_time: 等待时间（默认 4.0 秒）
        - challenge_max_retries: 最大重试次数（默认 3 次）
    """
    ensure_local_driver_bypass()

    env_profile_dir = os.environ.get("LINUXDO_USER_DATA_DIR")
    profile_dir = Path(user_data_dir or env_profile_dir or DEFAULT_PROFILE_DIR)
    profile_dir.mkdir(parents=True, exist_ok=True)

    # 关键修复：清理锁文件和残留进程，解决 "failed to close window in 20 seconds"
    _cleanup_profile_locks(profile_dir)

    chromium_args = [
        "disable-blink-features=AutomationControlled",
        "disable-dev-shm-usage",
        f"window-size={window_size}",
        f"lang={locale}",
        "no-first-run",
        "no-default-browser-check",
        "disable-background-networking",
        "disable-background-timer-throttling",
        "disable-renderer-backgrounding",
        "disable-features=Translate,OptimizationHints,PrivacySandboxSettings4",
        "enable-features=NetworkService,VirtualKeyboard",
    ]
    if extra_args:
        chromium_args.extend(extra_args)

    driver = Driver(
        uc=True,
        headless=headless,
        proxy=proxy,
        locale=locale,
        user_data_dir=str(profile_dir),
        chromium_arg=chromium_args,
        no_sandbox=True,
        disable_gpu=True,
        page_load_strategy="eager",
        undetectable=True,
        uc_cdp_events=True,
        uc_subprocess=True,      # 关键：使用子进程模式减少窗口管理冲突
    )
    driver.set_page_load_timeout(30)  # 增加超时

    # 启动后立即重置状态，解决 "failed to close window" 顽固问题
    try:
        driver.get("about:blank")
        time.sleep(1.0)
        # 清理所有额外窗口
        if len(driver.window_handles) > 1:
            current = driver.current_window_handle
            for handle in driver.window_handles[:]:
                if handle != current:
                    driver.switch_to.window(handle)
                    driver.close()
            driver.switch_to.window(current)
        print("[UC] 浏览器状态已重置 (about:blank + 窗口清理)")
    except Exception as e:
        print(f"[UC] 初始状态重置警告: {e}")

    return SBPage(
        driver=driver,
        headless=headless,
        reconnect_time=reconnect_time,
        challenge_config=challenge_config or {},
        logger=logger,
    )
