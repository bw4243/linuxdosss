"""Executable entry point for the isolated browser Worker."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from .config import BrowserWorkerConfig
from .service import BrowserWorkerService


async def run() -> None:
    root = Path(os.getenv("WEB_ADMIN_BROWSER_WORKER_DATA_DIR", "user_data"))
    headless = os.getenv("WEB_ADMIN_BROWSER_WORKER_HEADLESS", "false").lower() in {"1", "true", "yes"}
    service = BrowserWorkerService(
        BrowserWorkerConfig(
            socket_path=root / "browser_worker.sock",
            profile_path=root / "browser_profile",
            headless=headless,
        ),
    )
    await service.start()
    try:
        await asyncio.Event().wait()
    finally:
        await service.close()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
