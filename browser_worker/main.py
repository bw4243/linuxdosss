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
        await asyncio.Event().wait()
    finally:
        await service.close()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
