"""Configuration for the local browser Worker process."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


DEFAULT_BROWSER_WORKER_DATA_DIR = Path("user_data")


@dataclass(frozen=True)
class BrowserWorkerPaths:
    """Filesystem locations shared by the Worker, Web Admin and watch runtime.

    Keeping this resolver in the lightweight Worker config module prevents the
    three processes from silently choosing different sockets when no explicit
    environment variable is set.  The ``WEB_ADMIN_*`` names are the documented
    deployment contract; the shorter aliases are accepted for standalone
    Worker use.
    """

    data_dir: Path
    socket_path: Path
    profile_path: Path


def _first_env(environ: Mapping[str, str], *names: str) -> str | None:
    for name in names:
        value = environ.get(name)
        if value and str(value).strip():
            return str(value).strip()
    return None


def resolve_browser_worker_paths(
    environ: Mapping[str, str] | None = None,
) -> BrowserWorkerPaths:
    """Resolve the one canonical Worker data/profile/socket location.

    An explicit socket path wins over the data-dir-derived default.  This is
    useful for systemd deployments while still keeping the profile beside the
    configured data directory.
    """

    env = os.environ if environ is None else environ
    data_dir = Path(
        _first_env(
            env,
            "WEB_ADMIN_BROWSER_WORKER_DATA_DIR",
            "BROWSER_WORKER_DATA_DIR",
        )
        or DEFAULT_BROWSER_WORKER_DATA_DIR
    )
    socket_value = _first_env(
        env,
        "WEB_ADMIN_BROWSER_WORKER_SOCKET_PATH",
        "BROWSER_WORKER_SOCKET_PATH",
    )
    profile_value = _first_env(
        env,
        "WEB_ADMIN_BROWSER_WORKER_PROFILE_PATH",
        "BROWSER_WORKER_PROFILE_PATH",
    )
    socket_path = Path(socket_value) if socket_value else data_dir / "browser_worker.sock"
    return BrowserWorkerPaths(
        data_dir=data_dir,
        socket_path=socket_path,
        profile_path=Path(profile_value) if profile_value else data_dir / "browser_profile",
    )


DEFAULT_MAX_CONSECUTIVE_FAILURES = 5


def _resolve_max_consecutive_failures(environ: Mapping[str, str]) -> int:
    """Parse the consecutive-failure exit threshold (0 disables the fallback).

    Invalid values fall back to the default so a bad unit file cannot silently
    disable the systemd restart safety net.
    """

    raw = _first_env(environ, "WEB_ADMIN_BROWSER_WORKER_MAX_CONSECUTIVE_FAILURES")
    if raw is None:
        return DEFAULT_MAX_CONSECUTIVE_FAILURES
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_MAX_CONSECUTIVE_FAILURES
    if value < 0:
        return DEFAULT_MAX_CONSECUTIVE_FAILURES
    return value


@dataclass(frozen=True)
class BrowserWorkerConfig:
    socket_path: Path
    profile_path: Path
    request_timeout_ms: int = 15_000
    headless: bool = False
    max_consecutive_failures: int = DEFAULT_MAX_CONSECUTIVE_FAILURES

    @classmethod
    def from_root(cls, root: Path) -> "BrowserWorkerConfig":
        return cls(socket_path=root / "browser_worker.sock", profile_path=root / "browser_profile")

    @classmethod
    def from_environment(
        cls,
        environ: Mapping[str, str] | None = None,
        *,
        headless: bool = False,
    ) -> "BrowserWorkerConfig":
        """Build a config using :func:`resolve_browser_worker_paths`."""

        env = os.environ if environ is None else environ
        paths = resolve_browser_worker_paths(env)
        return cls(
            socket_path=paths.socket_path,
            profile_path=paths.profile_path,
            headless=headless,
            max_consecutive_failures=_resolve_max_consecutive_failures(env),
        )
