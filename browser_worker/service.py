"""Local asynchronous Worker service with serialized request dispatch."""

from __future__ import annotations

import asyncio
import os

from .config import BrowserWorkerConfig
from .models import FailureCategory, WorkerError, WorkerRequest, WorkerResponse
from .protocol import decode_message, encode_message


class BrowserWorkerService:
    def __init__(self, config: BrowserWorkerConfig) -> None:
        self._config = config
        self._server: asyncio.AbstractServer | None = None
        self._lock = asyncio.Lock()
        self._session_revision = 0

    async def start(self) -> None:
        self._config.socket_path.parent.mkdir(parents=True, exist_ok=True)
        self._config.socket_path.unlink(missing_ok=True)
        self._server = await asyncio.start_unix_server(self._handle_connection, path=str(self._config.socket_path))
        os.chmod(self._config.socket_path, 0o600)

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        self._config.socket_path.unlink(missing_ok=True)

    async def dispatch(self, request: WorkerRequest) -> WorkerResponse:
        async with self._lock:
            if request.method == "health":
                return WorkerResponse(request.id, True, {"status": "ok", "session_revision": self._session_revision})
            return WorkerResponse(
                request.id, False,
                error=WorkerError(FailureCategory.INVALID_REQUEST, f"unsupported worker method: {request.method}"),
            )

    async def _handle_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request = WorkerRequest.from_dict(decode_message(await reader.readline()))
            response = await asyncio.wait_for(self.dispatch(request), request.deadline_ms / 1000)
        except Exception:
            response = WorkerResponse("unknown", False, error=WorkerError(FailureCategory.INVALID_REQUEST, "invalid worker request"))
        if response.ok:
            payload = {"id": response.id, "ok": True, "result": dict(response.result or {})}
        else:
            payload = {"id": response.id, "ok": False, "error": response.error.to_dict() if response.error else {}}
        writer.write(encode_message(payload))
        await writer.drain()
        writer.close()
        await writer.wait_closed()
