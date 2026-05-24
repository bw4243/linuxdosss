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
