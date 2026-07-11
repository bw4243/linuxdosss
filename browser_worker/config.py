"""Configuration for the local browser Worker process."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BrowserWorkerConfig:
    socket_path: Path
    profile_path: Path
    request_timeout_ms: int = 15_000
    headless: bool = False

    @classmethod
    def from_root(cls, root: Path) -> "BrowserWorkerConfig":
        return cls(socket_path=root / "browser_worker.sock", profile_path=root / "browser_profile")
