"""Centralized browser-related path constants."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
BROWSER_DATA_DIR = PROJECT_ROOT / "browser_data"
DEFAULT_PROFILE_DIR = BROWSER_DATA_DIR / "uc_profile"
COOKIES_JSON = BROWSER_DATA_DIR / "cookies.json"
COOKIES_FULL_JSON = BROWSER_DATA_DIR / "cookies.full.json"
CLOAK_STATE_JSON = BROWSER_DATA_DIR / "cloak_state.json"
