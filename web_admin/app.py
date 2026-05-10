"""FastAPI application factory."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from watch_runtime import WatchRuntimeAssembly, WatchRuntimeConfig

from .config import WebAdminConfig, load_config
from .database import init_db
from .routers.health import router as health_router
from .routers.auth import router as auth_router
from .routers.watch import router as watch_router


def create_app(config: WebAdminConfig | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    if config is None:
        config = load_config()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        from ._log_buffer import install_log_handler
        install_log_handler()
        init_db(config)
        # Initialize watch runtime assembly with Web Admin's own profile path.
        # The watch_sources_path enables PUT /watch/sources to persist
        # across restarts; if the file exists, the assembly uses its
        # value and ignores ``sources_raw_override``.
        watch_config = WatchRuntimeConfig(
            db_path=config.db_path,
            watch_profile_path=Path(config.watch_profile_path),
            watch_sources_path=Path(config.watch_sources_path),
            sources_raw_override=config.watch_sources,
            enable_semantic_judge=False,
        )
        assembly = WatchRuntimeAssembly(watch_config)
        app.state.watch_assembly = assembly
        yield
        assembly.close()

    app = FastAPI(title="LinuxDo Web Admin", version="0.1.0", lifespan=lifespan)
    app.state.config = config
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(watch_router)
    return app
