"""Executable entry point for the isolated browser Worker."""

from __future__ import annotations

import asyncio
import os

from .config import BrowserWorkerConfig
from .service import BrowserWorkerService


async def run() -> None:
    headless = os.getenv("WEB_ADMIN_BROWSER_WORKER_HEADLESS", "false").lower() in {"1", "true", "yes"}
    service = BrowserWorkerService(
        BrowserWorkerConfig.from_environment(headless=headless),
    )
    await service.start()
    try:
        # Blocks until the failure fallback fires. Normal stop remains a
        # signal-driven process kill (systemd SIGTERM), which never reaches
        # the SystemExit below.
        await service.shutdown_event.wait()
    finally:
        await service.close()
    # Reaching here means consecutive browser failures requested a restart:
    # exit non-zero so systemd Restart=on-failure relaunches the worker.
    raise SystemExit(1)


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
