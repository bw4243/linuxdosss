"""Health check endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/health")
def health(request: Request) -> dict:
    from ..database import check_db

    config = request.app.state.config
    return {"status": "ok", "db_initialized": check_db(config)}
