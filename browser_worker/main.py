"""Executable entry point for the isolated browser Worker."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from .config import BrowserWorkerConfig
from .service import BrowserWorkerService


async def run() -> None:
    root = Path(os.getenv("WEB_ADMIN_BROWSER_WORKER_DATA_DIR", "user_data"))
    service = BrowserWorkerService(
        BrowserWorkerConfig.from_root(root),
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
