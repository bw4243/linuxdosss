"""Async client for the local browser Worker Unix socket."""

from __future__ import annotations

import asyncio
from pathlib import Path

from .models import FailureCategory, WorkerError, WorkerRequest, WorkerResponse
from .protocol import decode_message, encode_message


class BrowserWorkerClient:
    def __init__(self, socket_path: Path) -> None:
        self._socket_path = socket_path

    async def call(self, request: WorkerRequest) -> WorkerResponse:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_unix_connection(self._socket_path), request.deadline_ms / 1000
            )
            writer.write(encode_message(request.to_dict()))
            await writer.drain()
            raw = await asyncio.wait_for(reader.readline(), request.deadline_ms / 1000)
            writer.close()
            await writer.wait_closed()
            value = decode_message(raw)
            if value["ok"]:
                return WorkerResponse(id=value["id"], ok=True, result=value["result"])
            error = value["error"]
            return WorkerResponse(
                id=value["id"], ok=False,
                error=WorkerError(FailureCategory(error["category"]), error["detail"], error.get("retry_after_seconds")),
            )
        except (OSError, asyncio.TimeoutError, ValueError) as exc:
            return WorkerResponse(
                id=request.id, ok=False,
                error=WorkerError(FailureCategory.WORKER_UNAVAILABLE, "browser worker unavailable"),
            )
