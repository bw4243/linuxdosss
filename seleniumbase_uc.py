from __future__ import annotations

import os
import time
from pathlib import Path

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from seleniumbase import Driver


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_PROFILE_DIR = PROJECT_ROOT / "browser_data" / "uc_profile"


def profile_has_browser_state(profile_dir=None):
    """粗略判断用户数据目录里是否已有可复用的浏览器状态。"""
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


def _merge_no_proxy_hosts(existing, hosts):
    values = [item.strip() for item in (existing or "").split(",") if item.strip()]
    for host in hosts:
        if host not in values:
            values.append(host)
    return ",".join(values)


def ensure_local_driver_bypass():
    """避免 WebDriver 到 localhost 的连接被系统代理劫持。"""
    hosts = ["localhost", "127.0.0.1"]
    os.environ["NO_PROXY"] = _merge_no_proxy_hosts(os.environ.get("NO_PROXY"), hosts)
    os.environ["no_proxy"] = _merge_no_proxy_hosts(os.environ.get("no_proxy"), hosts)


class SBElement:
    """给旧 DrissionPage 调用习惯提供一个最小兼容层。"""

    def __init__(self, page: "SBPage", element):
        self.page = page
        self.element = element

    def clear(self):
        try:
            self.element.clear()
        except Exception:
            self.element.send_keys(Keys.CONTROL, "a")
            self.element.send_keys(Keys.DELETE)
        return self

    def input(self, text):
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

    def attr(self, name):
        return self.element.get_attribute(name)


class SBPage:
    def __init__(self, driver, headless=False, reconnect_time=2.4):
        self.driver = driver
        self.headless = headless
        self.reconnect_time = reconnect_time

    @property
    def title(self):
        return self.driver.title

    @property
    def url(self):
        return self.driver.current_url

    @property
    def page_source(self):
        return self.driver.page_source

    def get(self, url):
        if (
            not self.headless
            and hasattr(self.driver, "uc_open_with_reconnect")
            and url.startswith(("http://", "https://"))
        ):
            self.driver.uc_open_with_reconnect(url, self.reconnect_time)
        else:
            self.driver.get(url)
        self.try_handle_bot_challenge()

    def ele(self, selector, timeout=10):
        try:
            element = WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, selector))
            )
        except TimeoutException:
            return None
        return SBElement(self, element)

    def run_js(self, script):
        return self.driver.execute_script(script)

    def stop_loading(self):
        try:
            self.driver.execute_script("window.stop();")
            return True
        except Exception:
            return False

    def save_screenshot(self, path):
        return self.driver.save_screenshot(str(path))

    def quit(self):
        self.driver.quit()

    def try_handle_bot_challenge(self, wait_time=4.0):
        """可见模式下尽量自动处理 Cloudflare / Turnstile。"""
        if self.headless:
            return False

        try:
            title = (self.driver.title or "").lower()
            source = (self.driver.page_source or "").lower()
        except WebDriverException:
            return False

        signals = (
            "cloudflare",
            "turnstile",
            "just a moment",
            "请稍候",
            "人机验证",
            "checking your browser",
        )
        if not any(token in title or token in source for token in signals):
            return False

        handlers = [
            "uc_gui_click_cf",
            "uc_gui_click_captcha",
            "solve_captcha",
        ]
        handled = False
        for handler_name in handlers:
            if not hasattr(self.driver, handler_name):
                continue
            try:
                getattr(self.driver, handler_name)()
                handled = True
                time.sleep(wait_time)
                break
            except Exception:
                continue
        return handled


def create_uc_page(
    *,
    headless=False,
    proxy=None,
    user_data_dir=None,
    window_size="1920,1080",
    locale="zh-CN",
    reconnect_time=2.4,
    extra_args=None,
):
    ensure_local_driver_bypass()
    env_profile_dir = os.environ.get("LINUXDO_USER_DATA_DIR")
    profile_dir = Path(user_data_dir or env_profile_dir or DEFAULT_PROFILE_DIR)
    profile_dir.mkdir(parents=True, exist_ok=True)

    chromium_args = [
        "disable-blink-features=AutomationControlled",
        "disable-dev-shm-usage",
        f"window-size={window_size}",
        f"lang={locale}",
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
    )
    driver.set_page_load_timeout(25)
    return SBPage(driver, headless=headless, reconnect_time=reconnect_time)
