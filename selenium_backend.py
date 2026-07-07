# selenium_backend.py
"""SeleniumBase backend adapter implementing BrowserPage protocol."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from seleniumbase_uc import (
    SBPage,
    SBElement,
    create_uc_page,
)


class SeleniumElementAdapter:
    """Adapter wrapping SBElement to BrowserElement protocol."""

    def __init__(self, element: SBElement):
        self._element = element

    def clear(self) -> "SeleniumElementAdapter":
        self._element.clear()
        return self

    def input(self, text: str) -> "SeleniumElementAdapter":
        self._element.input(text)
        return self

    def click(self) -> "SeleniumElementAdapter":
        self._element.click()
        return self

    def attr(self, name: str) -> Optional[str]:
        return self._element.attr(name)


class SeleniumPageAdapter:
    """Adapter wrapping SBPage to BrowserPage protocol."""

    def __init__(self, page: SBPage):
        self._page = page

    @property
    def title(self) -> str:
        return self._page.title

    @property
    def url(self) -> str:
        return self._page.url

    @property
    def page_source(self) -> str:
        return self._page.page_source

    def get(self, url: str, auto_handle_challenge: bool = True,
            wait_time: Optional[float] = None) -> None:
        self._page.get(url, auto_handle_challenge=auto_handle_challenge,
                       wait_time=wait_time)

    def reload(self, wait_time: Optional[float] = None) -> None:
        self._page.driver.refresh()
        if wait_time:
            time.sleep(wait_time)

    def back(self, wait_time: Optional[float] = None) -> None:
        self._page.driver.back()
        if wait_time:
            time.sleep(wait_time)

    def ele(self, selector: str, timeout: int = 10) -> Optional[SeleniumElementAdapter]:
        element = self._page.ele(selector, timeout=timeout)
        if element is None:
            return None
        return SeleniumElementAdapter(element)

    def run_js(self, script: str) -> Any:
        return self._page.run_js(script)

    def save_screenshot(self, path: Any) -> bool:
        return self._page.save_screenshot(path)

    def stop_loading(self) -> bool:
        return self._page.stop_loading()

    def cookies(self) -> List[Dict[str, Any]]:
        return self._page.driver.get_cookies()

    def add_cookies(self, cookies: List[Dict[str, Any]]) -> int:
        added = 0
        for cookie in cookies:
            # Strip keys unsupported by Selenium's add_cookie
            selenium_cookie = cookie.copy()
            selenium_cookie.pop("sameSite", None)
            selenium_cookie.pop("expirationDate", None)
            try:
                self._page.driver.add_cookie(selenium_cookie)
                added += 1
            except Exception:
                continue
        return added

    def delete_cookie(self, name: str) -> bool:
        try:
            self._page.driver.delete_cookie(name)
            return True
        except Exception:
            return False

    def export_storage_state(self, path: Optional[str] = None) -> Dict[str, Any]:
        # Selenium doesn't have storage_state, build from cookies
        cookies = self.cookies()
        state = {"cookies": cookies, "origins": []}
        if path:
            import json
            Path(path).write_text(json.dumps(state, indent=2))
        return state

    def has_human_verification(self, strict: bool = True) -> bool:
        return self._page.has_human_verification(strict=strict)

    def try_handle_bot_challenge(self, wait_time: Optional[float] = None,
                                 strict: bool = False) -> bool:
        return self._page.try_handle_bot_challenge(wait_time=wait_time, strict=strict)

    def quit(self) -> None:
        self._page.quit()


def create_sb_page(*, headless=False, proxy=None, user_data_dir=None,
                   window_size="1920,1080", locale="zh-CN",
                   challenge_config=None, logger=None) -> SeleniumPageAdapter:
    """Create SeleniumBase page wrapped in adapter."""
    page = create_uc_page(
        headless=headless,
        proxy=proxy,
        user_data_dir=user_data_dir,
        window_size=window_size,
        locale=locale,
        challenge_config=challenge_config,
        logger=logger,
    )
    return SeleniumPageAdapter(page)
