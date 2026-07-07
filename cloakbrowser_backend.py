# cloakbrowser_backend.py
"""CloakBrowser backend implementing BrowserPage protocol."""
import time
from pathlib import Path
from typing import Optional, List, Dict, Any

from browser_paths import DEFAULT_PROFILE_DIR


class CBElement:
    """Locator-based element wrapper (goes through humanize pipeline)."""

    def __init__(self, page: "CBPage", locator):
        self.page = page
        self.locator = locator

    def clear(self) -> "CBElement":
        self.locator.fill("")
        return self

    def input(self, text: str) -> "CBElement":
        self.locator.click()  # Focus
        self.locator.type(text)  # Per-character typing (humanize)
        return self

    def click(self) -> "CBElement":
        self.locator.click()
        return self

    def attr(self, name: str) -> Optional[str]:
        return self.locator.get_attribute(name)


class CBPage:
    """CloakBrowser page wrapper."""

    def __init__(
        self,
        *,
        page,
        context,
        browser=None,
        close_owner=None,
        headless: bool = False,
    ):
        self.page = page
        self.context = context
        self.browser = browser
        self._close_owner = close_owner
        self.headless = headless
        self._detector = None  # Lazy init

    def _get_detector(self):
        if self._detector is None:
            from cloudflare_detector_adapter import CloudflareDetectorAdapter
            self._detector = CloudflareDetectorAdapter(self.page)
        return self._detector

    @property
    def title(self) -> str:
        return self.page.title()

    @property
    def url(self) -> str:
        return self.page.url

    @property
    def page_source(self) -> str:
        return self.page.content()

    def get(self, url: str, auto_handle_challenge: bool = True,
            wait_time: Optional[float] = None) -> None:
        self.page.goto(url, wait_until="domcontentloaded", timeout=30000)
        if auto_handle_challenge:
            self.try_handle_bot_challenge(wait_time=wait_time)

    def reload(self, wait_time: Optional[float] = None) -> None:
        self.page.reload(wait_until="domcontentloaded")
        if wait_time:
            time.sleep(wait_time)

    def back(self, wait_time: Optional[float] = None) -> None:
        self.page.go_back(wait_until="domcontentloaded")
        if wait_time:
            time.sleep(wait_time)

    def ele(self, selector: str, timeout: int = 10) -> Optional[CBElement]:
        try:
            locator = self.page.locator(selector).first
            locator.wait_for(state="attached", timeout=timeout * 1000)
            return CBElement(self, locator)
        except Exception:
            return None

    def run_js(self, script: str) -> Any:
        # Compatible with Selenium execute_script semantics
        # Limitations: no arguments[0], no Promise, interactive ops should use native API
        return self.page.evaluate("(source) => (new Function(source))()", script)

    def save_screenshot(self, path: Any) -> bool:
        try:
            self.page.screenshot(path=str(path))
            return True
        except Exception:
            return False

    def stop_loading(self) -> bool:
        try:
            self.page.evaluate("window.stop()")
            return True
        except Exception:
            return False

    def cookies(self) -> List[Dict[str, Any]]:
        return self.context.cookies()

    def add_cookies(self, cookies: List[Dict[str, Any]]) -> int:
        self.context.add_cookies(cookies)
        return len(cookies)

    def delete_cookie(self, name: str) -> bool:
        try:
            self.context.clear_cookies(name=name)
            return True
        except Exception:
            return False

    def export_storage_state(self, path: Optional[str] = None) -> Dict[str, Any]:
        return self.context.storage_state(path=path)

    def has_human_verification(self, strict: bool = True) -> bool:
        detector = self._get_detector()
        return detector.has_challenge(strict=strict)

    def try_handle_bot_challenge(self, wait_time: Optional[float] = None,
                                 strict: bool = False) -> bool:
        if self.headless:
            return False
        from challenge_handler import ChallengeHandler
        handler = ChallengeHandler()
        detector = self._get_detector()
        return handler.handle_if_present(detector, wait_time=wait_time or 4.0)

    def quit(self) -> None:
        if self._close_owner is not None:
            self._close_owner()
            return
        try:
            self.context.close()
        finally:
            if self.browser is not None:
                self.browser.close()


def create_cb_page(*, headless=False, proxy=None, user_data_dir=None,
                   window_size="1920,1080", locale="zh-CN",
                   challenge_config=None, logger=None) -> CBPage:
    """Create CloakBrowser page instance."""
    from cloakbrowser import launch, launch_persistent_context

    # Proxy normalization
    proxy = str(proxy or "").strip()
    if not proxy:
        proxy = None
    elif "://" not in proxy:
        proxy = f"http://{proxy}"

    # Parse window size
    parts = window_size.split(",")
    width, height = int(parts[0]), int(parts[1])

    if user_data_dir:
        # Persistent context
        context = launch_persistent_context(
            user_data_dir=user_data_dir,
            headless=headless,
            proxy=proxy,
            humanize=True,
            viewport={"width": width, "height": height},
        )
        page = context.new_page()
        return CBPage(page=page, context=context, headless=headless)
    else:
        # Non-persistent
        browser = launch(
            headless=headless,
            proxy=proxy,
            humanize=True,
        )
        context = browser.new_context(
            viewport={"width": width, "height": height},
        )
        page = context.new_page()
        return CBPage(
            page=page,
            context=context,
            browser=browser,
            close_owner=browser.close,
            headless=headless,
        )
