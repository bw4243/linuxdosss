# CloakBrowser Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace SeleniumBase UC with CloakBrowser as the browser backend, maintaining compatibility with existing Cloudflare bypass code.

**Architecture:** Introduce a `BrowserPage` protocol abstraction layer, then implement CloakBrowser backend behind a factory switch. Selenium backend remains as fallback for Python 3.8 compatibility.

**Tech Stack:** CloakBrowser, Playwright (sync API), Python 3.9+

**Spec:** `docs/superpowers/specs/2026-05-24-cloakbrowser-migration-design.md`

---

## File Structure

### New Files

| File | Responsibility |
|------|----------------|
| `browser_protocol.py` | `BrowserPage` and `BrowserElement` Protocol definitions |
| `browser_factory.py` | Backend selection and `create_browser_page()` factory |
| `selenium_backend.py` | Adapt existing `SBPage`/`SBElement` to new protocol |
| `cloakbrowser_backend.py` | CloakBrowser implementation of the protocol |
| `cookie_codec.py` | Cookie format conversion (Selenium ↔ Playwright) |
| `auth_state_store.py` | Authentication state persistence |
| `challenge_handler.py` | Challenge detection and auto-wait logic |
| `cloudflare_detector_adapter.py` | Adapt Playwright Page to CloudflareDetector interface |
| `browser_paths.py` | Centralized path constants |
| `legacy_state_migrator.py` | One-time migration of old cookies/profiles |
| `tests/test_browser_protocol.py` | Contract tests for BrowserPage protocol |
| `tests/test_cookie_codec.py` | Cookie conversion tests |
| `tests/test_auth_state_store.py` | Auth state persistence tests |
| `tests/test_challenge_handler.py` | Challenge handler tests |
| `tests/test_legacy_state_migrator.py` | Migration logic tests |

### Modified Files

| File | Changes |
|------|---------|
| `seleniumbase_uc.py` | Keep as-is, becomes `selenium_backend.py` source |
| `bootstrap_login_profile.py` | Use `create_browser_page()` |
| `linux_do_gui.py` | Remove `.driver` access, use `BrowserPage` methods |
| `linux_do_headless.py` | Use `create_browser_page()` |
| `linux_do_auto_browse.py` | Use `create_browser_page()` |
| `ai_comment_core/api_scraper.py` | Use `create_browser_page()` |
| `refresh_api_cookies.py` | Use `create_browser_page()` |
| `requirements.txt` | Add `cloakbrowser>=0.3.30` |
| `README.md` | Update installation instructions |

---

## Phase 0: Technical Validation Spike

### Task 0.1: Validate CloakBrowser Basic Access

**Goal:** Confirm CloakBrowser can access linux.do with current proxy config.

**Files:**
- Create: `scripts/spike_cloakbrowser_basic.py`

- [ ] **Step 1: Create spike script**

```python
# scripts/spike_cloakbrowser_basic.py
"""Spike: Validate CloakBrowser can access linux.do"""
import sys
from cloakbrowser import launch

def main():
    print("[SPIKE] Launching CloakBrowser...")
    browser = launch(headless=False, humanize=True)
    page = browser.new_page()

    print("[SPIKE] Navigating to linux.do...")
    page.goto("https://linux.do", wait_until="domcontentloaded", timeout=30000)

    title = page.title()
    url = page.url
    print(f"[SPIKE] Title: {title}")
    print(f"[SPIKE] URL: {url}")

    # Check for Cloudflare challenge
    content = page.content()
    if "challenge" in content.lower() or "turnstile" in content.lower():
        print("[SPIKE] WARNING: Cloudflare challenge detected!")
    else:
        print("[SPIKE] OK: No Cloudflare challenge detected")

    # Check login state
    try:
        login_btn = page.locator("#login-button")
        if login_btn.count() > 0:
            print("[SPIKE] Status: Not logged in (login button visible)")
        else:
            print("[SPIKE] Status: Possibly logged in (no login button)")
    except Exception as e:
        print(f"[SPIKE] Could not check login state: {e}")

    page.screenshot(path="scripts/spike_basic.png")
    print("[SPIKE] Screenshot saved to scripts/spike_basic.png")

    browser.close()
    print("[SPIKE] Done")

if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run spike**

Run: `python scripts/spike_cloakbrowser_basic.py`
Expected: Browser opens, navigates to linux.do, no crash

- [ ] **Step 3: Document results**

Record: title, URL, challenge status, screenshot

### Task 0.2: Validate Persistent Profile Reuse

**Goal:** Confirm `launch_persistent_context()` can reuse login state.

**Files:**
- Create: `scripts/spike_cloakbrowser_persistent.py`

- [ ] **Step 1: Create persistent profile spike**

```python
# scripts/spike_cloakbrowser_persistent.py
"""Spike: Validate persistent profile login reuse"""
import sys
import time
from cloakbrowser import launch_persistent_context

PROFILE_DIR = "browser_data/cloak_test_profile"

def main():
    print(f"[SPIKE] Using profile: {PROFILE_DIR}")

    context = launch_persistent_context(
        user_data_dir=PROFILE_DIR,
        headless=False,
        humanize=True,
    )
    page = context.new_page()

    print("[SPIKE] Navigating to linux.do...")
    page.goto("https://linux.do", wait_until="domcontentloaded", timeout=30000)
    time.sleep(3)

    # Check login state
    content = page.content()
    if "#current-user" in content or "header-avatar" in content:
        print("[SPIKE] OK: Appears logged in")
    else:
        print("[SPIKE] NOT logged in - manual login required")
        print("[SPIKE] Please log in manually, then press Enter...")
        input()

    # Save state
    state = context.storage_state(path="browser_data/cloak_state.json")
    print(f"[SPIKE] State saved to browser_data/cloak_state.json")

    page.screenshot(path="scripts/spike_persistent.png")
    print("[SPIKE] Screenshot saved")

    context.close()
    print("[SPIKE] Done - run again to test profile reuse")

if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run first time (manual login)**

Run: `python scripts/spike_cloakbrowser_persistent.py`
Expected: Browser opens, prompts for manual login

- [ ] **Step 3: Run second time (test reuse)**

Run: `python scripts/spike_cloakbrowser_persistent.py`
Expected: Browser opens, already logged in

### Task 0.3: Validate Storage State for API Scraper

**Goal:** Confirm temporary context + `storage_state` can support API scraper.

**Files:**
- Create: `scripts/spike_cloakbrowser_storage_state.py`

- [ ] **Step 1: Create storage state spike**

```python
# scripts/spike_cloakbrowser_storage_state.py
"""Spike: Validate storage_state for API scraper fallback"""
import json
from cloakbrowser import launch

def main():
    # Load existing state
    try:
        with open("browser_data/cloak_state.json") as f:
            state = json.load(f)
        print(f"[SPIKE] Loaded state with {len(state.get('cookies', []))} cookies")
    except FileNotFoundError:
        print("[SPIKE] ERROR: No state file found. Run spike_cloakbrowser_persistent.py first")
        return

    # Create temporary context with state
    browser = launch(headless=True, humanize=True)
    context = browser.new_context(storage_state=state)
    page = context.new_page()

    print("[SPIKE] Navigating to linux.do with restored state...")
    page.goto("https://linux.do", wait_until="domcontentloaded", timeout=30000)

    # Check if logged in
    content = page.content()
    if "header-avatar" in content or "#current-user" in content:
        print("[SPIKE] OK: Logged in via storage_state")
    else:
        print("[SPIKE] FAIL: Not logged in despite storage_state")

    # Test API-like access
    cookies = context.cookies()
    print(f"[SPIKE] Cookies available: {len(cookies)}")

    browser.close()
    print("[SPIKE] Done")

if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run spike**

Run: `python scripts/spike_cloakbrowser_storage_state.py`
Expected: Temporary context restores login state

### Task 0.4: Validate Xvfb Headed Mode

**Goal:** Confirm Xvfb headed mode works on Linux server.

**Files:**
- Create: `scripts/spike_cloakbrowser_xvfb.py`

- [ ] **Step 1: Create Xvfb spike**

```python
# scripts/spike_cloakbrowser_xvfb.py
"""Spike: Validate Xvfb headed mode on Linux"""
import subprocess
import sys
from cloakbrowser import launch

def main():
    print("[SPIKE] Testing Xvfb headed mode...")

    # Check if Xvfb is available
    try:
        result = subprocess.run(["which", "Xvfb"], capture_output=True, text=True)
        if result.returncode != 0:
            print("[SPIKE] WARNING: Xvfb not found. Install with: sudo apt install xvfb")
            print("[SPIKE] Trying headless mode instead...")
            browser = launch(headless=True, humanize=True)
        else:
            print("[SPIKE] Xvfb found, using headed mode")
            browser = launch(headless=False, humanize=True)
    except Exception as e:
        print(f"[SPIKE] Error checking Xvfb: {e}")
        browser = launch(headless=True, humanize=True)

    page = browser.new_page()
    page.goto("https://linux.do", wait_until="domcontentloaded", timeout=30000)

    title = page.title()
    print(f"[SPIKE] Page title: {title}")

    page.screenshot(path="scripts/spike_xvfb.png")
    print("[SPIKE] Screenshot saved")

    browser.close()
    print("[SPIKE] Done")

if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run on Linux server**

Run: `xvfb-run python scripts/spike_cloakbrowser_xvfb.py` or `python scripts/spike_cloakbrowser_xvfb.py`
Expected: Browser runs, page loads, screenshot captured

---

## Phase 1A: Abstract Interface + Selenium Adaptation

### Task 1.1: Create Browser Protocol

**Files:**
- Create: `browser_protocol.py`
- Create: `tests/test_browser_protocol.py`

- [ ] **Step 1: Write protocol definition**

```python
# browser_protocol.py
"""Browser page and element protocol definitions."""
from typing import Protocol, Optional, List, Dict, Any


class BrowserElement(Protocol):
    """Protocol for browser element interactions."""

    def clear(self) -> "BrowserElement": ...
    def input(self, text: str) -> "BrowserElement": ...
    def click(self) -> "BrowserElement": ...
    def attr(self, name: str) -> Optional[str]: ...


class BrowserPage(Protocol):
    """Protocol for browser page interactions."""

    @property
    def title(self) -> str: ...

    @property
    def url(self) -> str: ...

    @property
    def page_source(self) -> str: ...

    def get(self, url: str, auto_handle_challenge: bool = True,
            wait_time: Optional[float] = None) -> None: ...

    def reload(self, wait_time: Optional[float] = None) -> None: ...

    def ele(self, selector: str, timeout: int = 10) -> Optional[BrowserElement]: ...

    def run_js(self, script: str) -> Any: ...

    def save_screenshot(self, path: Any) -> bool: ...

    def stop_loading(self) -> bool: ...

    def cookies(self) -> List[Dict[str, Any]]: ...

    def add_cookies(self, cookies: List[Dict[str, Any]]) -> int: ...

    def delete_cookie(self, name: str) -> bool: ...

    def export_storage_state(self, path: Optional[str] = None) -> Dict[str, Any]: ...

    def has_human_verification(self, strict: bool = True) -> bool: ...

    def try_handle_bot_challenge(self, wait_time: Optional[float] = None,
                                 strict: bool = False) -> bool: ...

    def quit(self) -> None: ...
```

- [ ] **Step 2: Write protocol compliance test**

```python
# tests/test_browser_protocol.py
"""Tests for browser protocol compliance."""
import pytest
from browser_protocol import BrowserPage, BrowserElement


def test_browser_page_protocol_has_required_methods():
    """Verify BrowserPage protocol defines all required methods."""
    required_methods = [
        "get", "reload", "ele", "run_js", "save_screenshot",
        "stop_loading", "cookies", "add_cookies", "delete_cookie",
        "export_storage_state", "has_human_verification",
        "try_handle_bot_challenge", "quit",
    ]
    for method in required_methods:
        assert hasattr(BrowserPage, method), f"BrowserPage missing: {method}"


def test_browser_page_protocol_has_required_properties():
    """Verify BrowserPage protocol defines all required properties."""
    required_props = ["title", "url", "page_source"]
    for prop in required_props:
        assert hasattr(BrowserPage, prop), f"BrowserPage missing property: {prop}"


def test_browser_element_protocol_has_required_methods():
    """Verify BrowserElement protocol defines all required methods."""
    required_methods = ["clear", "input", "click", "attr"]
    for method in required_methods:
        assert hasattr(BrowserElement, method), f"BrowserElement missing: {method}"
```

- [ ] **Step 3: Run test**

Run: `pytest tests/test_browser_protocol.py -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add browser_protocol.py tests/test_browser_protocol.py
git commit -m "feat(browser): add BrowserPage and BrowserElement protocol definitions"
```

### Task 1.2: Create Browser Paths Module

**Files:**
- Create: `browser_paths.py`

- [ ] **Step 1: Create paths module**

```python
# browser_paths.py
"""Centralized browser-related path constants."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
BROWSER_DATA_DIR = PROJECT_ROOT / "browser_data"
DEFAULT_PROFILE_DIR = BROWSER_DATA_DIR / "uc_profile"
COOKIES_JSON = BROWSER_DATA_DIR / "cookies.json"
COOKIES_FULL_JSON = BROWSER_DATA_DIR / "cookies.full.json"
CLOAK_STATE_JSON = BROWSER_DATA_DIR / "cloak_state.json"
```

- [ ] **Step 2: Commit**

```bash
git add browser_paths.py
git commit -m "feat(browser): add centralized path constants"
```

### Task 1.3: Create Selenium Backend Adapter

**Files:**
- Create: `selenium_backend.py`
- Create: `tests/test_selenium_backend.py`

- [ ] **Step 1: Write adapter**

```python
# selenium_backend.py
"""SeleniumBase backend adapter implementing BrowserPage protocol."""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from seleniumbase_uc import (
    SBPage,
    SBElement,
    create_uc_page,
    DEFAULT_PROFILE_DIR,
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
        from cookie_codec import selenium_cookie_to_playwright
        added = 0
        for cookie in cookies:
            # Convert if needed (Playwright format -> Selenium format)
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
```

- [ ] **Step 2: Write adapter test**

```python
# tests/test_selenium_backend.py
"""Tests for Selenium backend adapter."""
import pytest
from unittest.mock import MagicMock, patch
from selenium_backend import SeleniumPageAdapter, SeleniumElementAdapter


def test_selenium_element_adapter_clear():
    mock_element = MagicMock()
    adapter = SeleniumElementAdapter(mock_element)
    result = adapter.clear()
    mock_element.clear.assert_called_once()
    assert result is adapter


def test_selenium_element_adapter_input():
    mock_element = MagicMock()
    adapter = SeleniumElementAdapter(mock_element)
    result = adapter.input("test")
    mock_element.input.assert_called_once_with("test")
    assert result is adapter


def test_selenium_element_adapter_click():
    mock_element = MagicMock()
    adapter = SeleniumElementAdapter(mock_element)
    result = adapter.click()
    mock_element.click.assert_called_once()
    assert result is adapter


def test_selenium_element_adapter_attr():
    mock_element = MagicMock()
    mock_element.attr.return_value = "value"
    adapter = SeleniumElementAdapter(mock_element)
    result = adapter.attr("name")
    mock_element.attr.assert_called_once_with("name")
    assert result == "value"


def test_selenium_page_adapter_properties():
    mock_page = MagicMock()
    mock_page.title = "Test Title"
    mock_page.url = "https://example.com"
    mock_page.page_source = "<html>test</html>"

    adapter = SeleniumPageAdapter(mock_page)
    assert adapter.title == "Test Title"
    assert adapter.url == "https://example.com"
    assert adapter.page_source == "<html>test</html>"


def test_selenium_page_adapter_cookies():
    mock_page = MagicMock()
    mock_page.driver.get_cookies.return_value = [{"name": "test", "value": "val"}]

    adapter = SeleniumPageAdapter(mock_page)
    result = adapter.cookies()
    assert result == [{"name": "test", "value": "val"}]


def test_selenium_page_adapter_delete_cookie():
    mock_page = MagicMock()
    adapter = SeleniumPageAdapter(mock_page)
    result = adapter.delete_cookie("test")
    mock_page.driver.delete_cookie.assert_called_once_with("test")
    assert result is True
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/test_selenium_backend.py -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add selenium_backend.py tests/test_selenium_backend.py
git commit -m "feat(browser): add Selenium backend adapter implementing BrowserPage protocol"
```

### Task 1.4: Create Browser Factory

**Files:**
- Create: `browser_factory.py`

- [ ] **Step 1: Create factory**

```python
# browser_factory.py
"""Browser backend factory with environment-based selection."""
import os

BACKEND = os.environ.get("BROWSER_BACKEND", "seleniumbase")


def create_browser_page(*, headless=False, proxy=None, user_data_dir=None,
                        window_size="1920,1080", locale="zh-CN",
                        challenge_config=None, logger=None):
    """Create browser page using configured backend.

    Backend selection:
    - BROWSER_BACKEND=cloakbrowser: Use CloakBrowser (requires Python 3.9+)
    - BROWSER_BACKEND=seleniumbase (default): Use SeleniumBase UC
    """
    if BACKEND == "cloakbrowser":
        from cloakbrowser_backend import create_cb_page
        return create_cb_page(
            headless=headless,
            proxy=proxy,
            user_data_dir=user_data_dir,
            window_size=window_size,
            locale=locale,
            challenge_config=challenge_config,
            logger=logger,
        )
    else:
        from selenium_backend import create_sb_page
        return create_sb_page(
            headless=headless,
            proxy=proxy,
            user_data_dir=user_data_dir,
            window_size=window_size,
            locale=locale,
            challenge_config=challenge_config,
            logger=logger,
        )


# Backward-compatible alias
def create_uc_page(*, headless=False, proxy=None, user_data_dir=None,
                   window_size="1920,1080", locale="zh-CN",
                   challenge_config=None, logger=None):
    """Backward-compatible alias for create_browser_page."""
    return create_browser_page(
        headless=headless,
        proxy=proxy,
        user_data_dir=user_data_dir,
        window_size=window_size,
        locale=locale,
        challenge_config=challenge_config,
        logger=logger,
    )
```

- [ ] **Step 2: Commit**

```bash
git add browser_factory.py
git commit -m "feat(browser): add browser factory with backend selection"
```

### Task 1.5: Update Callers to Use Factory

**Files:**
- Modify: `bootstrap_login_profile.py`
- Modify: `linux_do_auto_browse.py`
- Modify: `refresh_api_cookies.py`
- Modify: `test_floor_climbing.py`

- [ ] **Step 1: Update bootstrap_login_profile.py imports**

Replace:
```python
from seleniumbase_uc import (
    DEFAULT_PROFILE_DIR,
    create_uc_page,
    profile_has_browser_state,
    save_cookies,
)
```

With:
```python
from browser_factory import create_browser_page
from browser_paths import DEFAULT_PROFILE_DIR
from seleniumbase_uc import profile_has_browser_state, save_cookies
```

Replace `create_uc_page(` with `create_browser_page(` in the file.

- [ ] **Step 2: Update linux_do_auto_browse.py imports**

Replace:
```python
from seleniumbase_uc import create_uc_page
```

With:
```python
from browser_factory import create_browser_page
```

Replace `create_uc_page(` with `create_browser_page(` in the file.

- [ ] **Step 3: Update refresh_api_cookies.py imports**

Replace:
```python
from seleniumbase_uc import create_uc_page
```

With:
```python
from browser_factory import create_browser_page
```

Replace `create_uc_page(` with `create_browser_page(` in the file.

- [ ] **Step 4: Update test_floor_climbing.py imports**

Replace:
```python
from seleniumbase_uc import create_uc_page
```

With:
```python
from browser_factory import create_browser_page
```

Replace `create_uc_page(` with `create_browser_page(` in the file.

- [ ] **Step 5: Verify no .driver access in updated files**

Run: `grep -n "\.driver" bootstrap_login_profile.py linux_do_auto_browse.py refresh_api_cookies.py test_floor_climbing.py`
Expected: No matches (or only in comments)

- [ ] **Step 6: Commit**

```bash
git add bootstrap_login_profile.py linux_do_auto_browse.py refresh_api_cookies.py test_floor_climbing.py
git commit -m "refactor(browser): migrate callers to use browser_factory"
```

### Task 1.6: Update GUI to Remove .driver Access

**Files:**
- Modify: `linux_do_gui.py`

- [ ] **Step 1: Find all .driver access points**

Run: `grep -n "\.driver" linux_do_gui.py | head -30`
Expected: List of lines accessing `.driver`

- [ ] **Step 2: Replace .driver access with BrowserPage methods**

Replace patterns like:
- `s.pg.driver.get_cookies()` → `s.pg.cookies()`
- `s.pg.driver.delete_cookie(name)` → `s.pg.delete_cookie(name)`
- `load_cookies(s.pg.driver, ...)` → `s.pg.add_cookies(load_cookies_list(...))`

- [ ] **Step 3: Update imports**

Replace:
```python
from seleniumbase_uc import create_uc_page
```

With:
```python
from browser_factory import create_browser_page
```

Replace `create_uc_page(` with `create_browser_page(` in the file.

- [ ] **Step 4: Verify no .driver access remains**

Run: `grep -n "\.driver" linux_do_gui.py`
Expected: No matches (or only in comments)

- [ ] **Step 5: Commit**

```bash
git add linux_do_gui.py
git commit -m "refactor(browser): remove .driver access from GUI, use BrowserPage methods"
```

---

## Phase 1B: Infrastructure

### Task 1.7: Create Cookie Codec

**Files:**
- Create: `cookie_codec.py`
- Create: `tests/test_cookie_codec.py`

- [ ] **Step 1: Create cookie codec**

```python
# cookie_codec.py
"""Cookie format conversion between Selenium and Playwright."""
from typing import Dict, List, Any


def selenium_cookie_to_playwright(c: dict) -> dict:
    """Convert Selenium cookie to Playwright format.

    Selenium format: {"name", "value", "domain", "path", "secure", "httpOnly", "expiry", "sameSite"}
    Playwright format: {"name", "value", "domain", "path", "secure", "httpOnly", "expires", "sameSite"}
    """
    out = {
        "name": c["name"],
        "value": c["value"],
        "domain": c.get("domain", "linux.do"),
        "path": c.get("path", "/"),
        "secure": bool(c.get("secure", False)),
        "httpOnly": bool(c.get("httpOnly", False)),
    }
    if c.get("expiry"):
        out["expires"] = float(c["expiry"])
    if c.get("sameSite") in {"Lax", "Strict", "None"}:
        out["sameSite"] = c["sameSite"]
    return out


def playwright_cookie_to_selenium(c: dict) -> dict:
    """Convert Playwright cookie to Selenium format."""
    out = {
        "name": c["name"],
        "value": c["value"],
        "domain": c.get("domain", "linux.do"),
        "path": c.get("path", "/"),
        "secure": bool(c.get("secure", False)),
        "httpOnly": bool(c.get("httpOnly", False)),
    }
    if c.get("expires"):
        out["expiry"] = int(c["expires"])
    if c.get("sameSite"):
        out["sameSite"] = c["sameSite"]
    return out


def to_flat_dict(cookies: List[Dict[str, Any]]) -> Dict[str, str]:
    """Convert cookie list to flat {name: value} dict for HTTP clients."""
    return {c["name"]: c["value"] for c in cookies if c.get("name")}


def from_flat_dict(flat: Dict[str, str], domain: str = "linux.do") -> List[Dict[str, Any]]:
    """Convert flat {name: value} dict to cookie list."""
    return [
        {"name": name, "value": value, "domain": domain, "path": "/"}
        for name, value in flat.items()
        if value is not None and value != ""
    ]
```

- [ ] **Step 2: Write cookie codec tests**

```python
# tests/test_cookie_codec.py
"""Tests for cookie codec."""
import pytest
from cookie_codec import (
    selenium_cookie_to_playwright,
    playwright_cookie_to_selenium,
    to_flat_dict,
    from_flat_dict,
)


def test_selenium_to_playwright_basic():
    selenium = {"name": "test", "value": "val", "domain": "linux.do", "path": "/"}
    result = selenium_cookie_to_playwright(selenium)
    assert result["name"] == "test"
    assert result["value"] == "val"
    assert result["domain"] == "linux.do"
    assert result["path"] == "/"


def test_selenium_to_playwright_with_expiry():
    selenium = {"name": "test", "value": "val", "expiry": 1234567890}
    result = selenium_cookie_to_playwright(selenium)
    assert result["expires"] == 1234567890.0


def test_selenium_to_playwright_with_samesite():
    selenium = {"name": "test", "value": "val", "sameSite": "Lax"}
    result = selenium_cookie_to_playwright(selenium)
    assert result["sameSite"] == "Lax"


def test_playwright_to_selenium_basic():
    pw = {"name": "test", "value": "val", "domain": "linux.do", "path": "/"}
    result = playwright_cookie_to_selenium(pw)
    assert result["name"] == "test"
    assert result["value"] == "val"


def test_playwright_to_selenium_with_expires():
    pw = {"name": "test", "value": "val", "expires": 1234567890.5}
    result = playwright_cookie_to_selenium(pw)
    assert result["expiry"] == 1234567890


def test_to_flat_dict():
    cookies = [
        {"name": "a", "value": "1"},
        {"name": "b", "value": "2"},
        {"name": "c", "value": None},
    ]
    result = to_flat_dict(cookies)
    assert result == {"a": "1", "b": "2"}


def test_from_flat_dict():
    flat = {"a": "1", "b": "2"}
    result = from_flat_dict(flat)
    assert len(result) == 2
    assert result[0]["name"] == "a"
    assert result[0]["value"] == "1"


def test_from_flat_dict_filters_empty():
    flat = {"a": "1", "b": "", "c": None}
    result = from_flat_dict(flat)
    assert len(result) == 1
    assert result[0]["name"] == "a"
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/test_cookie_codec.py -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add cookie_codec.py tests/test_cookie_codec.py
git commit -m "feat(browser): add cookie codec with Selenium/Playwright conversion"
```

### Task 1.8: Create Auth State Store

**Files:**
- Create: `auth_state_store.py`
- Create: `tests/test_auth_state_store.py`

- [ ] **Step 1: Create auth state store**

```python
# auth_state_store.py
"""Authentication state persistence with dual-directory design."""
import json
from pathlib import Path
from typing import Optional, List, Dict, Any

from cookie_codec import to_flat_dict


class AuthStateStore:
    """Manage browser authentication state persistence.

    Dual-directory design:
    - browser_state_dir: Browser-side state (state.json, cookies.full.json)
    - api_cookie_dir: HTTP client-side (cookies.json flat format)
    """

    def __init__(self, browser_state_dir: Path, api_cookie_dir: Path):
        self.browser_state_dir = browser_state_dir
        self.api_cookie_dir = api_cookie_dir
        self.state_path = browser_state_dir / "state.json"
        self.cookies_full_path = browser_state_dir / "cookies.full.json"
        self.api_cookies_path = api_cookie_dir / "cookies.json"

    def save_state(self, page) -> bool:
        """Save Playwright storage_state via BrowserPage.export_storage_state()."""
        try:
            self.browser_state_dir.mkdir(parents=True, exist_ok=True)
            page.export_storage_state(path=str(self.state_path))
            return True
        except Exception as e:
            print(f"[AUTH] Failed to save state: {e}")
            return False

    def save_cookies(self, cookies: list) -> bool:
        """Save cookie list in both full and flat formats."""
        try:
            self.browser_state_dir.mkdir(parents=True, exist_ok=True)
            self.api_cookie_dir.mkdir(parents=True, exist_ok=True)
            self.cookies_full_path.write_text(json.dumps(cookies, indent=2))
            flat = to_flat_dict(cookies)
            self.api_cookies_path.write_text(json.dumps(flat, indent=2))
            return True
        except Exception as e:
            print(f"[AUTH] Failed to save cookies: {e}")
            return False

    def load_state(self) -> Optional[dict]:
        """Load Playwright storage_state."""
        if self.state_path.exists():
            try:
                return json.loads(self.state_path.read_text())
            except Exception:
                return None
        return None

    def load_cookies_flat(self) -> Optional[dict]:
        """Load flat cookie dict."""
        if self.api_cookies_path.exists():
            try:
                return json.loads(self.api_cookies_path.read_text())
            except Exception:
                return None
        return None

    def load_cookies_full(self) -> Optional[list]:
        """Load full cookie list."""
        if self.cookies_full_path.exists():
            try:
                return json.loads(self.cookies_full_path.read_text())
            except Exception:
                return None
        return None
```

- [ ] **Step 2: Write tests**

```python
# tests/test_auth_state_store.py
"""Tests for auth state store."""
import json
import pytest
import tempfile
from pathlib import Path
from auth_state_store import AuthStateStore


@pytest.fixture
def store(tmp_path):
    browser_dir = tmp_path / "browser"
    api_dir = tmp_path / "api"
    return AuthStateStore(browser_dir, api_dir)


def test_save_and_load_cookies(store):
    cookies = [{"name": "test", "value": "val"}]
    assert store.save_cookies(cookies) is True

    flat = store.load_cookies_flat()
    assert flat == {"test": "val"}

    full = store.load_cookies_full()
    assert full == [{"name": "test", "value": "val"}]


def test_load_state_returns_none_when_missing(store):
    assert store.load_state() is None


def test_load_cookies_flat_returns_none_when_missing(store):
    assert store.load_cookies_flat() is None


def test_save_cookies_creates_directories(store):
    cookies = [{"name": "a", "value": "1"}]
    store.save_cookies(cookies)
    assert store.browser_state_dir.exists()
    assert store.api_cookie_dir.exists()


def test_save_state_with_mock_page(store):
    from unittest.mock import MagicMock
    page = MagicMock()
    page.export_storage_state.return_value = {"cookies": [], "origins": []}

    result = store.save_state(page)
    assert result is True
    assert store.state_path.exists()
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/test_auth_state_store.py -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add auth_state_store.py tests/test_auth_state_store.py
git commit -m "feat(browser): add auth state store with dual-directory design"
```

### Task 1.9: Create CloudflareDetector Adapter

**Files:**
- Create: `cloudflare_detector_adapter.py`

- [ ] **Step 1: Create adapter**

```python
# cloudflare_detector_adapter.py
"""Adapter to make Playwright Page compatible with CloudflareDetector."""
from typing import Any


class CloudflareDetectorAdapter:
    """Adapt Playwright Page to Selenium-style interface for CloudflareDetector.

    CloudflareDetector expects: title, current_url, page_source, execute_script()
    Playwright Page provides: title(), url, content(), evaluate()
    """

    def __init__(self, page):
        self._page = page

    @property
    def title(self) -> str:
        return self._page.title()

    @property
    def current_url(self) -> str:
        return self._page.url

    @property
    def page_source(self) -> str:
        return self._page.content()

    def execute_script(self, script: str) -> Any:
        return self._page.evaluate(script)
```

- [ ] **Step 2: Commit**

```bash
git add cloudflare_detector_adapter.py
git commit -m "feat(browser): add CloudflareDetector adapter for Playwright"
```

### Task 1.10: Create Challenge Handler

**Files:**
- Create: `challenge_handler.py`
- Create: `tests/test_challenge_handler.py`

- [ ] **Step 1: Create challenge handler**

```python
# challenge_handler.py
"""Challenge detection and auto-wait logic for CloakBrowser."""
import time
from typing import Optional, Any


class ChallengeHandler:
    """Handle Cloudflare challenges by waiting for auto-resolution.

    CloakBrowser automatically passes Turnstile challenges.
    This handler detects challenges and waits for them to clear.
    """

    def __init__(self, logger=None):
        self.logger = logger

    def handle_if_present(self, detector, wait_time: float = 4.0,
                          max_retries: int = 3) -> bool:
        """Return True only if challenge was present AND cleared.

        Returns False if no challenge was detected (nothing to handle).
        """
        if not detector.has_challenge():
            return False

        for attempt in range(max_retries):
            time.sleep(wait_time)

            if not detector.has_challenge():
                self._log("info", "Challenge auto-resolved")
                return True

            self._log("info", f"Waiting for challenge ({attempt + 1}/{max_retries})")

        self._log("warning", "Challenge handling timed out")
        return False

    def ensure_challenge_cleared(self, detector, wait_time: float = 4.0,
                                 max_retries: int = 3,
                                 allow_reload: bool = False) -> bool:
        """Return True if no challenge present OR challenge cleared.

        Always returns True when page is clean.
        """
        if not detector.has_challenge():
            return True

        for attempt in range(max_retries):
            time.sleep(wait_time)

            if not detector.has_challenge():
                return True

            if allow_reload and attempt < max_retries - 1:
                detector.page.reload()

        return False

    def _log(self, level: str, message: str) -> None:
        prefixed = "[CHALLENGE] " + message
        if self.logger and hasattr(self.logger, level):
            getattr(self.logger, level)(prefixed)
            return
        print(prefixed)
```

- [ ] **Step 2: Write tests**

```python
# tests/test_challenge_handler.py
"""Tests for challenge handler."""
import pytest
from unittest.mock import MagicMock
from challenge_handler import ChallengeHandler


def test_handle_if_present_returns_false_when_no_challenge():
    detector = MagicMock()
    detector.has_challenge.return_value = False
    handler = ChallengeHandler()
    assert handler.handle_if_present(detector) is False


def test_handle_if_present_returns_true_when_challenge_clears():
    detector = MagicMock()
    # First call: challenge present, second call: cleared
    detector.has_challenge.side_effect = [True, False]
    handler = ChallengeHandler()
    assert handler.handle_if_present(detector, wait_time=0.01) is True


def test_handle_if_present_returns_false_on_timeout():
    detector = MagicMock()
    detector.has_challenge.return_value = True
    handler = ChallengeHandler()
    assert handler.handle_if_present(detector, wait_time=0.01, max_retries=2) is False


def test_ensure_challenge_cleared_returns_true_when_no_challenge():
    detector = MagicMock()
    detector.has_challenge.return_value = False
    handler = ChallengeHandler()
    assert handler.ensure_challenge_cleared(detector) is True


def test_ensure_challenge_cleared_returns_true_when_cleared():
    detector = MagicMock()
    detector.has_challenge.side_effect = [True, False]
    handler = ChallengeHandler()
    assert handler.ensure_challenge_cleared(detector, wait_time=0.01) is True


def test_ensure_challenge_cleared_returns_false_on_timeout():
    detector = MagicMock()
    detector.has_challenge.return_value = True
    handler = ChallengeHandler()
    assert handler.ensure_challenge_cleared(detector, wait_time=0.01, max_retries=2) is False
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/test_challenge_handler.py -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add challenge_handler.py tests/test_challenge_handler.py
git commit -m "feat(browser): add challenge handler with auto-wait logic"
```

---

## Phase 2: CloakBrowser Backend + bootstrap_login_profile.py

### Task 2.1: Create CloakBrowser Backend

**Files:**
- Create: `cloakbrowser_backend.py`
- Create: `tests/test_cloakbrowser_backend.py`

- [ ] **Step 1: Create CloakBrowser backend**

```python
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
    if proxy and "://" not in proxy:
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
```

- [ ] **Step 2: Write basic tests**

```python
# tests/test_cloakbrowser_backend.py
"""Tests for CloakBrowser backend."""
import pytest
from unittest.mock import MagicMock, patch
from cloakbrowser_backend import CBElement, CBPage


def test_cb_element_clear():
    locator = MagicMock()
    page = MagicMock()
    element = CBElement(page, locator)
    result = element.clear()
    locator.fill.assert_called_once_with("")
    assert result is element


def test_cb_element_input():
    locator = MagicMock()
    page = MagicMock()
    element = CBElement(page, locator)
    result = element.input("test")
    locator.click.assert_called_once()
    locator.type.assert_called_once_with("test")
    assert result is element


def test_cb_element_click():
    locator = MagicMock()
    page = MagicMock()
    element = CBElement(page, locator)
    result = element.click()
    locator.click.assert_called_once()
    assert result is element


def test_cb_element_attr():
    locator = MagicMock()
    locator.get_attribute.return_value = "value"
    page = MagicMock()
    element = CBElement(page, locator)
    result = element.attr("name")
    locator.get_attribute.assert_called_once_with("name")
    assert result == "value"


def test_cb_page_properties():
    page = MagicMock()
    page.title.return_value = "Test"
    page.url = "https://example.com"
    page.content.return_value = "<html></html>"
    context = MagicMock()

    cb_page = CBPage(page=page, context=context)
    assert cb_page.title == "Test"
    assert cb_page.url == "https://example.com"
    assert cb_page.page_source == "<html></html>"


def test_cb_page_cookies():
    page = MagicMock()
    context = MagicMock()
    context.cookies.return_value = [{"name": "test"}]

    cb_page = CBPage(page=page, context=context)
    assert cb_page.cookies() == [{"name": "test"}]


def test_cb_page_add_cookies():
    page = MagicMock()
    context = MagicMock()

    cb_page = CBPage(page=page, context=context)
    result = cb_page.add_cookies([{"name": "test"}])
    context.add_cookies.assert_called_once_with([{"name": "test"}])
    assert result == 1


def test_cb_page_delete_cookie():
    page = MagicMock()
    context = MagicMock()

    cb_page = CBPage(page=page, context=context)
    result = cb_page.delete_cookie("test")
    context.clear_cookies.assert_called_once_with(name="test")
    assert result is True


def test_cb_page_quit_persistent():
    """Persistent context: close context only."""
    page = MagicMock()
    context = MagicMock()

    cb_page = CBPage(page=page, context=context)
    cb_page.quit()
    context.close.assert_called_once()


def test_cb_page_quit_non_persistent():
    """Non-persistent: close via close_owner."""
    page = MagicMock()
    context = MagicMock()
    close_owner = MagicMock()

    cb_page = CBPage(page=page, context=context, close_owner=close_owner)
    cb_page.quit()
    close_owner.assert_called_once()
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/test_cloakbrowser_backend.py -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add cloakbrowser_backend.py tests/test_cloakbrowser_backend.py
git commit -m "feat(browser): add CloakBrowser backend implementing BrowserPage protocol"
```

### Task 2.2: Create Legacy State Migrator

**Files:**
- Create: `legacy_state_migrator.py`
- Create: `tests/test_legacy_state_migrator.py`

- [ ] **Step 1: Create migrator**

```python
# legacy_state_migrator.py
"""One-time migration of legacy cookies/profiles to new format."""
import json
import shutil
from pathlib import Path
from typing import Optional

from cookie_codec import selenium_cookie_to_playwright, to_flat_dict


def migrate_legacy_cookies(cookies_path: Path, target_dir: Path) -> bool:
    """Migrate legacy cookies.json to new format.

    Supports both list[dict] and {name: value} formats.
    Preserves original file as .bak.
    """
    if not cookies_path.exists():
        return False

    try:
        raw = json.loads(cookies_path.read_text())

        # Parse legacy format
        if isinstance(raw, dict):
            # Flat format: {name: value}
            cookies = [
                {"name": name, "value": value, "domain": "linux.do", "path": "/"}
                for name, value in raw.items()
                if value is not None and value != ""
            ]
        elif isinstance(raw, list):
            # Full format: [{name, value, domain, ...}]
            cookies = raw
        else:
            print(f"[MIGRATE] Unsupported cookie format: {type(raw)}")
            return False

        # Convert to Playwright format
        pw_cookies = [selenium_cookie_to_playwright(c) for c in cookies]

        # Save in new format
        target_dir.mkdir(parents=True, exist_ok=True)
        full_path = target_dir / "cookies.full.json"
        full_path.write_text(json.dumps(pw_cookies, indent=2))

        # Save flat format
        flat = to_flat_dict(pw_cookies)
        flat_path = target_dir / "cookies.flat.json"
        flat_path.write_text(json.dumps(flat, indent=2))

        # Backup original
        bak_path = cookies_path.with_suffix(".json.bak")
        shutil.copy2(cookies_path, bak_path)
        print(f"[MIGRATE] Backed up original to {bak_path}")

        print(f"[MIGRATE] Migrated {len(cookies)} cookies to {target_dir}")
        return True

    except Exception as e:
        print(f"[MIGRATE] Migration failed: {e}")
        return False
```

- [ ] **Step 2: Write tests**

```python
# tests/test_legacy_state_migrator.py
"""Tests for legacy state migrator."""
import json
import pytest
from pathlib import Path
from legacy_state_migrator import migrate_legacy_cookies


def test_migrate_flat_format(tmp_path):
    cookies_path = tmp_path / "cookies.json"
    cookies_path.write_text(json.dumps({"session": "abc123", "user": "test"}))

    target_dir = tmp_path / "migrated"
    result = migrate_legacy_cookies(cookies_path, target_dir)

    assert result is True
    assert (target_dir / "cookies.full.json").exists()
    assert (target_dir / "cookies.flat.json").exists()
    assert (tmp_path / "cookies.json.bak").exists()


def test_migrate_list_format(tmp_path):
    cookies_path = tmp_path / "cookies.json"
    cookies = [
        {"name": "session", "value": "abc123", "domain": "linux.do"},
        {"name": "user", "value": "test", "domain": "linux.do"},
    ]
    cookies_path.write_text(json.dumps(cookies))

    target_dir = tmp_path / "migrated"
    result = migrate_legacy_cookies(cookies_path, target_dir)

    assert result is True
    full = json.loads((target_dir / "cookies.full.json").read_text())
    assert len(full) == 2


def test_migrate_returns_false_when_missing(tmp_path):
    result = migrate_legacy_cookies(tmp_path / "missing.json", tmp_path / "target")
    assert result is False


def test_migrate_preserves_backup(tmp_path):
    cookies_path = tmp_path / "cookies.json"
    cookies_path.write_text(json.dumps({"test": "value"}))

    migrate_legacy_cookies(cookies_path, tmp_path / "migrated")

    bak = tmp_path / "cookies.json.bak"
    assert bak.exists()
    assert bak.read_text() == '{"test": "value"}'
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/test_legacy_state_migrator.py -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add legacy_state_migrator.py tests/test_legacy_state_migrator.py
git commit -m "feat(browser): add legacy state migrator for old cookies/profiles"
```

### Task 2.3: Update bootstrap_login_profile.py

**Files:**
- Modify: `bootstrap_login_profile.py`

- [ ] **Step 1: Update imports**

Replace:
```python
from seleniumbase_uc import (
    DEFAULT_PROFILE_DIR,
    create_uc_page,
    profile_has_browser_state,
    save_cookies,
)
```

With:
```python
from browser_factory import create_browser_page
from browser_paths import DEFAULT_PROFILE_DIR
from seleniumbase_uc import profile_has_browser_state, save_cookies
```

- [ ] **Step 2: Replace create_uc_page calls**

Replace `create_uc_page(` with `create_browser_page(` throughout the file.

- [ ] **Step 3: Add legacy migration on startup**

Add after argument parsing:
```python
# Auto-migrate legacy cookies if using CloakBrowser
from browser_factory import BACKEND
if BACKEND == "cloakbrowser":
    from legacy_state_migrator import migrate_legacy_cookies
    from browser_paths import COOKIES_JSON, BROWSER_DATA_DIR
    migrate_legacy_cookies(COOKIES_JSON, BROWSER_DATA_DIR)
```

- [ ] **Step 4: Commit**

```bash
git add bootstrap_login_profile.py
git commit -m "feat(browser): migrate bootstrap_login_profile to use browser factory"
```

---

## Phase 3: Migrate linux_do_gui.py

### Task 3.1: Remove .driver Access from GUI

**Files:**
- Modify: `linux_do_gui.py`

- [ ] **Step 1: Update imports**

Replace:
```python
from seleniumbase_uc import create_uc_page
```

With:
```python
from browser_factory import create_browser_page
```

- [ ] **Step 2: Replace create_uc_page calls**

Replace `create_uc_page(` with `create_browser_page(` throughout the file.

- [ ] **Step 3: Replace .driver access patterns**

Replace:
- `s.pg.driver.get_cookies()` → `s.pg.cookies()`
- `s.pg.driver.delete_cookie(name)` → `s.pg.delete_cookie(name)`
- `load_cookies(s.pg.driver, ...)` → Use `add_cookies()` with codec

- [ ] **Step 4: Verify no .driver access remains**

Run: `grep -n "\.driver" linux_do_gui.py`
Expected: No matches

- [ ] **Step 5: Commit**

```bash
git add linux_do_gui.py
git commit -m "refactor(browser): remove .driver access from GUI"
```

### Task 3.2: Update linux_do_headless.py

**Files:**
- Modify: `linux_do_headless.py`

- [ ] **Step 1: Update imports**

Replace:
```python
from seleniumbase_uc import create_uc_page, load_cookies, profile_has_browser_state
```

With:
```python
from browser_factory import create_browser_page
from seleniumbase_uc import load_cookies, profile_has_browser_state
```

- [ ] **Step 2: Replace create_uc_page calls**

Replace `create_uc_page(` with `create_browser_page(` throughout the file.

- [ ] **Step 3: Commit**

```bash
git add linux_do_headless.py
git commit -m "refactor(browser): migrate headless script to use browser factory"
```

### Task 3.3: Update api_scraper.py

**Files:**
- Modify: `ai_comment_core/api_scraper.py`

- [ ] **Step 1: Update imports**

Replace:
```python
from seleniumbase_uc import create_uc_page, load_cookies
```

With:
```python
from browser_factory import create_browser_page
from seleniumbase_uc import load_cookies
```

- [ ] **Step 2: Replace create_uc_page calls**

Replace `create_uc_page(` with `create_browser_page(` throughout the file.

- [ ] **Step 3: Commit**

```bash
git add ai_comment_core/api_scraper.py
git commit -m "refactor(browser): migrate api_scraper to use browser factory"
```

---

## Phase 4: Update Requirements & Documentation

### Task 4.1: Update Requirements

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1: Add cloakbrowser dependency**

Add to `requirements.txt`:
```
cloakbrowser>=0.3.30
```

- [ ] **Step 2: Commit**

```bash
git add requirements.txt
git commit -m "chore(deps): add cloakbrowser dependency"
```

### Task 4.2: Update README

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Add CloakBrowser installation section**

Add to README:
```markdown
## CloakBrowser 后端（可选）

项目支持 CloakBrowser 作为浏览器后端，提供更强的反检测能力。

### 安装

```bash
pip install cloakbrowser
```

### 使用

设置环境变量：
```bash
BROWSER_BACKEND=cloakbrowser python linux_do_gui.py
```

### 系统依赖（Linux）

```bash
playwright install-deps chromium
```

### 注意事项

- CloakBrowser 要求 Python >= 3.9
- 首次运行会自动下载浏览器二进制（~200MB）
- SeleniumBase 仍为默认后端，保持 Python 3.8 兼容性
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: add CloakBrowser installation and usage instructions"
```

---

## Self-Review Checklist

- [ ] All spec sections covered by tasks
- [ ] No placeholders (TBD, TODO, etc.)
- [ ] All code blocks complete
- [ ] All file paths exact
- [ ] All commands with expected output
- [ ] Type consistency across tasks
- [ ] Commit messages follow conventions

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-05-25-cloakbrowser-migration.md`. Two execution options:

**1. Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

Which approach?
