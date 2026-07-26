"""Local asynchronous Worker service with serialized request dispatch."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import uuid
from urllib.parse import urlparse

from .config import BrowserWorkerConfig
from .models import FailureCategory, WorkerError, WorkerRequest, WorkerResponse
from .protocol import decode_message, encode_message
from .session import BrowserSession, PersistentBrowserSession


logger = logging.getLogger(__name__)


class BrowserWorkerService:
    def __init__(self, config: BrowserWorkerConfig, *, session: object | None = None) -> None:
        self._config = config
        self._server: asyncio.AbstractServer | None = None
        self._lock = asyncio.Lock()
        self._session_revision = uuid.uuid4().hex
        self._session = session or PersistentBrowserSession(config.profile_path, headless=config.headless)
        self._consecutive_failures = 0
        # Set when consecutive browser-type failures reach the configured
        # threshold; main.run() exits non-zero so systemd restarts the worker.
        self.shutdown_event = asyncio.Event()

    async def start(self) -> None:
        self._config.socket_path.parent.mkdir(parents=True, exist_ok=True)
        self._config.socket_path.unlink(missing_ok=True)
        await self._session.close()
        self._server = await asyncio.start_unix_server(self._handle_connection, path=str(self._config.socket_path))
        os.chmod(self._config.socket_path, 0o600)

    async def close(self) -> None:
        try:
            if self._server is not None:
                self._server.close()
                await self._server.wait_closed()
                self._server = None
        except Exception as exc:  # noqa: BLE001 - shutdown must continue
            logger.warning("browser worker server close failed: %s", type(exc).__name__)
        finally:
            try:
                await self._session.close()
            except Exception as exc:  # noqa: BLE001 - remove stale socket anyway
                logger.warning("browser worker session close failed: %s", type(exc).__name__)
            finally:
                self._config.socket_path.unlink(missing_ok=True)

    async def dispatch(self, request: WorkerRequest) -> WorkerResponse:
        if request.method == "health":
            # health never touches the browser: everything below is an
            # event-loop-local in-memory field, so it must NOT wait on the
            # global dispatch lock. Otherwise a long warmup/fetch holding
            # the lock (up to hundreds of seconds) makes every health probe
            # time out exactly when observability matters most.
            return WorkerResponse(
                request.id,
                True,
                {
                    "status": "ok",
                    "session_revision": self._session_revision,
                    "browser_ok": bool(getattr(self._session, "_warmed_up", False)),
                    "consecutive_failures": self._consecutive_failures,
                },
            )
        async with self._lock:
            if request.method == "fetch_json":
                url = str(request.payload.get("url", ""))
                if not url.startswith("https://linux.do/"):
                    return WorkerResponse(
                        request.id, False,
                        error=WorkerError(FailureCategory.INVALID_REQUEST, "fetch URL must target linux.do"),
                    )
                try:
                    return WorkerResponse(request.id, True, {"data": await self._session.fetch_json(url)})
                except BrowserSession.FetchFailure as exc:
                    return WorkerResponse(request.id, False, error=WorkerError(exc.category, exc.detail))
            if request.method == "fetch_source":
                url = str(request.payload.get("url", ""))
                if not url.startswith("https://linux.do/"):
                    return WorkerResponse(
                        request.id, False,
                        error=WorkerError(FailureCategory.INVALID_REQUEST, "fetch URL must target linux.do"),
                    )
                try:
                    data = await self._session.fetch_json(url)
                except BrowserSession.FetchFailure as exc:
                    return WorkerResponse(request.id, False, error=WorkerError(exc.category, exc.detail))
                return WorkerResponse(request.id, True, {"method": "browser_json", "topics": self._normalize_topics(data, url)})
            if request.method == "fetch_topic":
                topic_id = request.payload.get("topic_id")
                if not isinstance(topic_id, int) or topic_id <= 0:
                    return WorkerResponse(request.id, False, error=WorkerError(FailureCategory.INVALID_REQUEST, "topic_id must be positive"))
                try:
                    data = await self._session.fetch_json(f"https://linux.do/t/{topic_id}.json")
                except BrowserSession.FetchFailure as exc:
                    return WorkerResponse(request.id, False, error=WorkerError(exc.category, exc.detail))
                return WorkerResponse(request.id, True, self._normalize_topic(data, topic_id, int(request.payload.get("max_replies") or 0)))
            if request.method == "export_cookies":
                try:
                    export = getattr(self._session, "export_cookies", None)
                    if export is None:
                        return WorkerResponse(
                            request.id,
                            False,
                            error=WorkerError(FailureCategory.INVALID_REQUEST, "export_cookies unsupported by session"),
                        )
                    cookies = await export()
                except BrowserSession.FetchFailure as exc:
                    return WorkerResponse(request.id, False, error=WorkerError(exc.category, exc.detail))
                if not isinstance(cookies, dict):
                    return WorkerResponse(
                        request.id,
                        False,
                        error=WorkerError(FailureCategory.INTERNAL, "export_cookies returned invalid payload"),
                    )
                names = sorted(str(k) for k in cookies.keys())
                return WorkerResponse(
                    request.id,
                    True,
                    {
                        "cookies": {str(k): str(v) for k, v in cookies.items()},
                        "cookie_names": names,
                        "has_auth": bool(cookies.get("_t") and cookies.get("_forum_session")),
                        "has_cf": bool(cookies.get("cf_clearance")),
                    },
                )
            if request.method == "ensure_cf":
                try:
                    ensure = getattr(self._session, "ensure_cf", None)
                    if ensure is None:
                        return WorkerResponse(
                            request.id,
                            False,
                            error=WorkerError(FailureCategory.INVALID_REQUEST, "ensure_cf unsupported by session"),
                        )
                    result = await ensure()
                except BrowserSession.FetchFailure as exc:
                    return WorkerResponse(request.id, False, error=WorkerError(exc.category, exc.detail))
                if not isinstance(result, dict):
                    return WorkerResponse(
                        request.id,
                        False,
                        error=WorkerError(FailureCategory.INTERNAL, "ensure_cf returned invalid payload"),
                    )
                # Never include cookie values in ensure_cf result.
                safe = {
                    "cf_ready": bool(result.get("cf_ready")),
                    "cookie_names": list(result.get("cookie_names") or []),
                    "has_cf": bool(result.get("has_cf")),
                    "has_auth": bool(result.get("has_auth")),
                }
                return WorkerResponse(request.id, True, safe)
            if request.method == "import_cookies":
                raw = request.payload.get("cookies")
                if not isinstance(raw, dict) or not raw:
                    return WorkerResponse(
                        request.id,
                        False,
                        error=WorkerError(FailureCategory.INVALID_REQUEST, "import_cookies requires cookies map"),
                    )
                try:
                    importer = getattr(self._session, "import_cookies", None)
                    if importer is None:
                        return WorkerResponse(
                            request.id,
                            False,
                            error=WorkerError(FailureCategory.INVALID_REQUEST, "import_cookies unsupported by session"),
                        )
                    # Values stay in-process; response only returns names/flags.
                    result = await importer({str(k): str(v) for k, v in raw.items() if v is not None})
                except BrowserSession.FetchFailure as exc:
                    return WorkerResponse(request.id, False, error=WorkerError(exc.category, exc.detail))
                if not isinstance(result, dict):
                    return WorkerResponse(
                        request.id,
                        False,
                        error=WorkerError(FailureCategory.INTERNAL, "import_cookies returned invalid payload"),
                    )
                return WorkerResponse(
                    request.id,
                    True,
                    {
                        "imported_names": list(result.get("imported_names") or []),
                        "has_cf": bool(result.get("has_cf")),
                        "has_auth": bool(result.get("has_auth")),
                    },
                )
            if request.method == "probe_auth":
                prober = getattr(self._session, "probe_auth", None)
                if prober is None:
                    return WorkerResponse(
                        request.id,
                        False,
                        error=WorkerError(FailureCategory.INVALID_REQUEST, "probe_auth unsupported by session"),
                    )
                try:
                    result = await prober()
                except BrowserSession.FetchFailure as exc:
                    return WorkerResponse(request.id, False, error=WorkerError(exc.category, exc.detail))
                if not isinstance(result, dict):
                    return WorkerResponse(
                        request.id,
                        False,
                        error=WorkerError(FailureCategory.INTERNAL, "probe_auth returned invalid payload"),
                    )
                user_id = result.get("user_id")
                username = result.get("username")
                # Never include cookie values or full profile payloads here.
                return WorkerResponse(
                    request.id,
                    True,
                    {
                        "logged_in": bool(result.get("logged_in")),
                        "user_id": user_id if isinstance(user_id, int) else None,
                        "username": username if isinstance(username, str) else None,
                    },
                )
            return WorkerResponse(
                request.id, False,
                error=WorkerError(FailureCategory.INVALID_REQUEST, f"unsupported worker method: {request.method}"),
            )

    def _record_dispatch_outcome(
        self, response: WorkerResponse, *, timed_out: bool, method: str | None = None
    ) -> None:
        """Track consecutive browser-type failures for the systemd exit fallback.

        Counted: dispatch timeouts and INTERNAL failures (browser unusable even
        after in-process recovery). Not counted: classified business states
        (CHALLENGE_REQUIRED / AUTH_EXPIRED / RATE_LIMITED / INVALID_REQUEST /
        UPSTREAM_UNAVAILABLE) which persist while a human resolves CF via VNC.

        Only successes of browser-touching methods reset the counter. ``health``
        never touches the browser and keeps succeeding while browser requests
        fail (dispatch lock idle between them), so its ``ok`` responses neither
        reset nor increment the streak -- otherwise periodic health probes from
        web_admin would keep the R2 fallback from ever firing. ``health`` is
        also served without the dispatch lock, so it can no longer time out;
        the method exclusion below stays as defense to keep that contract
        explicit.
        """

        if response.ok:
            if method != "health":
                self._consecutive_failures = 0
            return
        category = response.error.category if response.error else None
        if not timed_out and category is not FailureCategory.INTERNAL:
            return
        self._consecutive_failures += 1
        limit = self._config.max_consecutive_failures
        if limit <= 0 or self._consecutive_failures < limit or self.shutdown_event.is_set():
            return
        detail = response.error.detail if response.error else "unknown error"
        logger.error(
            "browser worker hit %d consecutive browser failures (last: %s); "
            "requesting process exit so systemd restarts the worker",
            self._consecutive_failures,
            detail,
        )
        self.shutdown_event.set()

    async def _handle_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        request_id = "unknown"
        method: str | None = None
        timed_out = False
        try:
            request = WorkerRequest.from_dict(decode_message(await reader.readline()))
            request_id = request.id
            method = request.method
            response = await asyncio.wait_for(self.dispatch(request), request.deadline_ms / 1000)
        except asyncio.TimeoutError:
            timed_out = True
            logger.exception("browser worker request timed out")
            response = WorkerResponse(
                request_id,
                False,
                error=WorkerError(FailureCategory.WORKER_UNAVAILABLE, "browser worker request timed out"),
            )
        except BrowserSession.FetchFailure as exc:
            response = WorkerResponse(
                request_id,
                False,
                error=WorkerError(exc.category, exc.detail),
            )
        except Exception as exc:
            # Launch/display/runtime failures are internal, not protocol errors.
            logger.exception("browser worker request failed")
            response = WorkerResponse(
                request_id,
                False,
                error=WorkerError(
                    FailureCategory.INTERNAL,
                    f"browser worker internal error: {type(exc).__name__}",
                ),
            )
        self._record_dispatch_outcome(response, timed_out=timed_out, method=method)
        if response.ok:
            payload = {"id": response.id, "ok": True, "result": dict(response.result or {})}
        else:
            payload = {"id": response.id, "ok": False, "error": response.error.to_dict() if response.error else {}}
        writer.write(encode_message(payload))
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    @staticmethod
    def _normalize_topics(data: object, source_url: str) -> list[list[object]]:
        if not isinstance(data, dict):
            return []
        records = data.get("topic_list", {}).get("topics", [])
        if not isinstance(records, list):
            records = data.get("topics", [])
        if not isinstance(records, list):
            return []
        base = "https://linux.do"
        site = urlparse(source_url).netloc or "linux.do"
        topics: list[list[object]] = []
        for item in records:
            if not isinstance(item, dict):
                continue
            topic_id = item.get("id")
            title = str(item.get("title") or "").strip()
            if not isinstance(topic_id, int) or not title:
                continue
            slug = str(item.get("slug") or "").strip()
            url = f"{base}/t/{slug}/{topic_id}" if slug else f"{base}/t/{topic_id}"
            author_id = None
            for poster in item.get("posters", []):
                if isinstance(poster, dict) and poster.get("user_id"):
                    author_id = poster["user_id"]
                    break
            topics.append([topic_id, url, title, author_id, item.get("created_at"), site])
        return topics

    @staticmethod
    def _normalize_topic(data: object, requested_id: int, max_replies: int) -> dict[str, object]:
        if not isinstance(data, dict):
            return {"topic_id": requested_id, "title": "", "content": "", "content_html": "", "replies": [], "reply_count": 0, "main_author_id": 0, "main_author_username": ""}
        posts = data.get("post_stream", {}).get("posts", [])
        if not isinstance(posts, list) or not posts:
            return {"topic_id": int(data.get("id") or requested_id), "title": str(data.get("title") or ""), "content": "", "content_html": "", "replies": [], "reply_count": 0, "main_author_id": 0, "main_author_username": ""}
        main = posts[0] if isinstance(posts[0], dict) else {}
        html = str(main.get("cooked") or "")
        replies = []
        for post in posts[1: max_replies + 1 if max_replies > 0 else None]:
            if not isinstance(post, dict):
                continue
            reply_html = str(post.get("cooked") or "")
            replies.append({"user_id": int(post.get("user_id") or 0), "username": str(post.get("username") or ""), "content": re.sub(r"<[^>]+>", "", reply_html).strip(), "created_at": str(post.get("created_at") or "")})
        return {"topic_id": int(data.get("id") or requested_id), "title": str(data.get("title") or ""), "content": re.sub(r"<[^>]+>", "", html).strip(), "content_html": html, "replies": replies, "reply_count": len(replies), "main_author_id": int(main.get("user_id") or 0), "main_author_username": str(main.get("username") or "")}
