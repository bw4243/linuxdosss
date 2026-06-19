"""Linux.do session / login status endpoints."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..auth.dependencies import require_role
from ..auth.models import Role

router = APIRouter(prefix="/session", tags=["session"])

_read_dep = require_role(Role.viewer, Role.operator, Role.admin)

# Project root (two levels up from this file)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# Cookie file locations
_BROWSER_COOKIES = _PROJECT_ROOT / "browser_data" / "cookies.json"
_API_COOKIES = _PROJECT_ROOT / "dev_data" / "user_data" / "cookies.json"

# Auth cookie names (from GUI's _clear_stale_auth_cookies)
_AUTH_COOKIES = ("_t", "_forum_session")
_CF_COOKIE = "cf_clearance"


# ── Response models ──────────────────────────────────────────────

class SessionStatus(BaseModel):
    logged_in: bool
    has_cf_clearance: bool
    cookie_sources: Dict[str, bool]
    checked_at: str


# ── Helpers ──────────────────────────────────────────────────────

def _load_cookies(path: Path) -> Dict[str, Any]:
    """Load a flat {name: value} cookie file, return {} on any error."""
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except (json.JSONDecodeError, OSError):
        pass
    return {}


def _has_auth(cookies: Dict[str, Any]) -> bool:
    """True when both _t and _forum_session are present and non-empty."""
    return bool(cookies.get("_t")) and bool(cookies.get("_forum_session"))


# ── Endpoints ────────────────────────────────────────────────────

@router.get("/status", response_model=SessionStatus)
def session_status(user=Depends(_read_dep)) -> SessionStatus:
    """Fast local-only cookie presence check (no network)."""
    browser = _load_cookies(_BROWSER_COOKIES)
    api = _load_cookies(_API_COOKIES)

    # Merge for the main check -- API cookies take priority
    merged = {**browser, **api}

    return SessionStatus(
        logged_in=_has_auth(merged),
        has_cf_clearance=bool(merged.get(_CF_COOKIE)),
        cookie_sources={
            "browser": _has_auth(browser),
            "api": _has_auth(api),
        },
        checked_at=datetime.now(timezone.utc).isoformat(),
    )
