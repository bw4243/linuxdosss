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
