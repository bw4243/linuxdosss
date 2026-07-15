"""Web Admin configuration via environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from browser_worker.config import resolve_browser_worker_paths


def _env(key: str, default: str = "") -> str:
    return os.getenv(f"WEB_ADMIN_{key}", default)


class ConfigError(RuntimeError):
    """Raised when required configuration is missing."""


@dataclass(frozen=True)
class WebAdminConfig:
    db_path: str = field(default_factory=lambda: _env("DB_PATH", "user_data/web_admin.db"))
    secret_key: str = field(default_factory=lambda: _env("SECRET_KEY", ""))
    host: str = field(default_factory=lambda: _env("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(_env("PORT", "8100")))
    migrations_dir: str = field(
        default_factory=lambda: _env(
            "MIGRATIONS_DIR",
            str(Path(__file__).resolve().parent.parent / "ai_comment_core" / "migrations"),
        )
    )
    watch_profile_path: str = field(
        default_factory=lambda: _env("WATCH_PROFILE_PATH", "user_data/web_admin_watch_profile.json")
    )
    watch_sources_path: str = field(
        default_factory=lambda: _env("WATCH_SOURCES_PATH", "user_data/web_admin_watch_sources.json")
    )
    watch_sources: str = field(
        default_factory=lambda: _env("WATCH_SOURCES", "latest")
    )
    browser_worker_enabled: bool = field(
        default_factory=lambda: _env("BROWSER_WORKER_ENABLED", "true").lower() in ("1", "true", "yes")
    )
    browser_worker_socket_path: str = field(
        default_factory=lambda: str(resolve_browser_worker_paths().socket_path)
    )
    browser_worker_profile_path: str = field(
        default_factory=lambda: str(resolve_browser_worker_paths().profile_path)
    )
    dev_mode: bool = field(
        default_factory=lambda: _env("DEV_MODE", "").lower() in ("1", "true", "yes")
    )

    def validate(self) -> None:
        """Raise ConfigError if required secrets are missing in non-dev mode."""
        if not self.dev_mode and not self.secret_key:
            raise ConfigError(
                "WEB_ADMIN_SECRET_KEY must be set (or set WEB_ADMIN_DEV_MODE=1 for development)"
            )
        if not self.dev_mode and len(self.secret_key.encode("utf-8")) < 32:
            raise ConfigError(
                "WEB_ADMIN_SECRET_KEY must be at least 32 bytes in production"
            )


def load_config() -> WebAdminConfig:
    """Load config from environment (WEB_ADMIN_ prefix) and validate."""
    config = WebAdminConfig()
    config.validate()
    return config
