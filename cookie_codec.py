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
    return {c["name"]: c["value"] for c in cookies if c.get("name") and c["value"] is not None}


def from_flat_dict(flat: Dict[str, str], domain: str = "linux.do") -> List[Dict[str, Any]]:
    """Convert flat {name: value} dict to cookie list."""
    return [
        {"name": name, "value": value, "domain": domain, "path": "/"}
        for name, value in flat.items()
        if value is not None and value != ""
    ]
