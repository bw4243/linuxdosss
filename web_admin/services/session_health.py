"""Unified Linux.do session health model for Web Admin."""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Optional

from ai_comment_core.anti_cf_session import AntiCFSession, has_auth_cookies, load_flat_cookies
from browser_worker.config import resolve_browser_worker_paths

_AUTH_NAMES = frozenset({"_t", "_forum_session"})
_CF_NAME = "cf_clearance"
DEFAULT_BASE_URL = "https://linux.do"
# ``fetch_source`` + notification + probe_auth + optional current-user lookup
# have bounded Worker deadlines of 45s + 30s + 20s + 20s.  Keep the
# nested-loop bridge above that total so a healthy-but-cold Worker is not
# incorrectly discarded mid-probe.
WORKER_HEALTH_PROBE_TIMEOUT_SECONDS = 130


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _response_json(resp: Any) -> Optional[dict[str, Any]]:
    try:
        data = resp.json()
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _is_not_logged_in(resp: Any, data: Optional[dict[str, Any]]) -> bool:
    if getattr(resp, "status_code", None) not in (401, 403):
        return False
    if not data:
        return True
    error_type = str(data.get("error_type") or "").lower()
    if error_type in {"not_logged_in", "invalid_access"}:
        return True
    errors = data.get("errors") or []
    if isinstance(errors, list):
        joined = " ".join(str(item) for item in errors).lower()
        if "logged in" in joined or "log in" in joined or "登录" in joined:
            return True
    return True


def cookie_names_from_flat(cookies: Mapping[str, Any]) -> set[str]:
    return {str(k) for k, v in cookies.items() if v is not None and str(v) != ""}


def profile_cookie_names(profile_path: Path) -> set[str]:
    """Read linux.do cookie *names* from a Chromium profile DB (no values)."""
    candidates = [
        profile_path / "Default" / "Network" / "Cookies",
        profile_path / "Default" / "Cookies",
    ]
    db_path = next((p for p in candidates if p.exists()), None)
    if db_path is None:
        return set()
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT name, host_key FROM cookies "
                "WHERE host_key LIKE '%linux.do%'"
            ).fetchall()
        finally:
            con.close()
    except Exception:
        return set()
    names: set[str] = set()
    for name, host in rows:
        if isinstance(name, str) and name:
            names.add(name)
    return names


@dataclass(frozen=True)
class LocalHealth:
    has_auth_cookies: bool
    has_cf_clearance: bool
    sources: dict[str, bool] = field(default_factory=dict)
    api_cookie_mtime: Optional[str] = None
    cookie_names: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class OnlineHealth:
    cf_ready: bool
    forum_auth_ready: bool
    category: str
    detail: str
    username: Optional[str] = None
    user_id: Optional[int] = None
    checked_at: str = field(default_factory=_utc_now)


@dataclass(frozen=True)
class WorkerHealth:
    socket_ok: bool
    profile_has_cf: bool
    profile_has_auth: bool
    profile_cookie_names: list[str] = field(default_factory=list)
    detail: str = ""


@dataclass(frozen=True)
class SessionHealth:
    local: LocalHealth
    online: OnlineHealth
    worker: WorkerHealth
    checked_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SessionHealthService:
    def __init__(
        self,
        *,
        api_cookie_path: Path,
        browser_cookie_path: Path,
        worker_socket_path: Optional[Path] = None,
        worker_profile_path: Optional[Path] = None,
        base_url: str = DEFAULT_BASE_URL,
        include_online_by_default: bool = True,
    ) -> None:
        self.api_cookie_path = Path(api_cookie_path)
        self.browser_cookie_path = Path(browser_cookie_path)
        self.worker_socket_path = Path(worker_socket_path) if worker_socket_path else None
        self.worker_profile_path = Path(worker_profile_path) if worker_profile_path else None
        self.base_url = base_url.rstrip("/")
        self.include_online_by_default = include_online_by_default

    def build_local(self) -> LocalHealth:
        api = load_flat_cookies(self.api_cookie_path)
        browser = load_flat_cookies(self.browser_cookie_path)
        worker_names: set[str] = set()
        if self.worker_profile_path is not None:
            worker_names = profile_cookie_names(self.worker_profile_path)
        merged_names = sorted(cookie_names_from_flat({**browser, **api}) | worker_names)
        mtime = None
        if self.api_cookie_path.exists():
            mtime = datetime.fromtimestamp(
                self.api_cookie_path.stat().st_mtime, tz=timezone.utc
            ).isoformat()
        return LocalHealth(
            has_auth_cookies=has_auth_cookies({**browser, **api})
            or (_AUTH_NAMES <= worker_names),
            has_cf_clearance=bool(
                ({**browser, **api}.get(_CF_NAME)) or (_CF_NAME in worker_names)
            ),
            sources={
                "api": has_auth_cookies(api),
                "browser_file": has_auth_cookies(browser),
                "worker_profile": _AUTH_NAMES <= worker_names,
            },
            api_cookie_mtime=mtime,
            cookie_names=merged_names,
        )

    def build_worker(self) -> WorkerHealth:
        socket_ok = bool(
            self.worker_socket_path and self.worker_socket_path.exists()
        )
        names: set[str] = set()
        detail = ""
        if self.worker_profile_path is not None:
            names = profile_cookie_names(self.worker_profile_path)
        if not socket_ok:
            detail = "browser worker socket missing"
        return WorkerHealth(
            socket_ok=socket_ok,
            profile_has_cf=_CF_NAME in names,
            profile_has_auth=_AUTH_NAMES <= names,
            profile_cookie_names=sorted(names),
            detail=detail,
        )

    def probe_online(self, *, anti_cf: Optional[AntiCFSession] = None) -> OnlineHealth:
        """Probe online session health.

        Prefer Browser Worker when its socket exists: that is the real watch
        scrape path. API/curl probes are a secondary signal and often hit the
        5s Cloudflare shield even with valid cookies.
        """
        checked = _utc_now()

        # 1) Worker-first (primary automation path).
        worker_health = self._probe_online_via_worker(checked_at=checked)
        if worker_health is not None:
            return worker_health

        # 2) API/curl fallback when worker is unavailable.
        anti = anti_cf or AntiCFSession(self.api_cookie_path, base_url=self.base_url)
        cookies = anti.load_cookies()
        if not has_auth_cookies(cookies):
            sync = getattr(anti, "sync_cookies_from_cdp", None)
            if callable(sync):
                try:
                    if sync():
                        cookies = anti.load_cookies()
                except Exception:
                    pass
        if not has_auth_cookies(cookies):
            cf_ready = self._probe_cf_ready(anti)
            return OnlineHealth(
                cf_ready=cf_ready,
                forum_auth_ready=False,
                category="auth_expired",
                detail="无有效 cookie" if not cookies else "本地缺少论坛登录 cookie",
                checked_at=checked,
            )

        try:
            resp = anti.get(f"{self.base_url}/notifications.json?limit=1", timeout=10)
        except Exception as exc:
            return OnlineHealth(
                cf_ready=self._probe_cf_ready(anti),
                forum_auth_ready=False,
                category="network",
                detail=f"验证请求失败: {exc}",
                checked_at=checked,
            )

        data = _response_json(resp)
        try:
            from ai_comment_core.cloudflare import is_cloudflare_challenge_response

            is_challenge = is_cloudflare_challenge_response(resp)
        except Exception:
            is_challenge = False

        if is_challenge:
            return OnlineHealth(
                cf_ready=False,
                forum_auth_ready=False,
                category="challenge_required",
                detail="Cloudflare 验证拦截（API/curl 旁路；Browser Worker 不可用）",
                checked_at=checked,
            )

        if resp.status_code == 200:
            if data is None:
                return OnlineHealth(
                    cf_ready=False,
                    forum_auth_ready=False,
                    category="unknown",
                    detail="API 返回了非 JSON 响应",
                    checked_at=checked,
                )
            username, user_id, logged_in = self._optional_profile(anti)
            if logged_in is False:
                # R1 contract flip (task 07-26-watch): a 200 JSON dict from
                # session/current.json without a user is the ghost-login
                # signature — the server logged us out while local cookies
                # remained. Inconclusive lookups (logged_in None) still pass.
                return OnlineHealth(
                    cf_ready=True,
                    forum_auth_ready=False,
                    category="auth_expired",
                    detail="server session expired (no current_user)",
                    checked_at=checked,
                )
            return OnlineHealth(
                cf_ready=True,
                forum_auth_ready=True,
                category="ok",
                detail="在线会话有效（API/curl 旁路）",
                username=username,
                user_id=user_id,
                checked_at=checked,
            )

        if _is_not_logged_in(resp, data):
            return OnlineHealth(
                cf_ready=bool(cookies.get(_CF_NAME)),
                forum_auth_ready=False,
                category="auth_expired",
                detail="cookie 已过期，请重新登录",
                checked_at=checked,
            )

        return OnlineHealth(
            cf_ready=self._probe_cf_ready(anti),
            forum_auth_ready=False,
            category="unknown",
            detail=f"在线验证失败 (HTTP {resp.status_code})",
            checked_at=checked,
        )

    def _probe_online_via_worker(self, *, checked_at: Optional[str] = None) -> Optional[OnlineHealth]:
        """Probe CF/auth using Browser Worker page-context fetches.

        Returns None when the worker socket is unavailable or the client cannot
        be imported. Never logs cookie values.
        """
        checked = checked_at or _utc_now()
        if not self.worker_socket_path or not Path(self.worker_socket_path).exists():
            return None
        try:
            import asyncio
            import uuid

            from browser_worker.client import BrowserWorkerClient
            from browser_worker.models import WorkerRequest
        except Exception:
            return None

        async def _run() -> OnlineHealth:
            client = BrowserWorkerClient(Path(self.worker_socket_path))
            latest = await client.call(
                WorkerRequest(
                    id=str(uuid.uuid4()),
                    method="fetch_source",
                    deadline_ms=45_000,
                    payload={"url": f"{self.base_url}/latest.json"},
                )
            )
            if not latest.ok:
                category = (
                    latest.error.category.value
                    if latest.error is not None
                    else "challenge_required"
                )
                detail = (
                    latest.error.detail
                    if latest.error is not None
                    else "worker latest fetch failed"
                )
                return OnlineHealth(
                    cf_ready=False,
                    forum_auth_ready=False,
                    category=category if category != "ok" else "challenge_required",
                    detail=f"Worker 探针失败: {detail}",
                    checked_at=checked,
                )

            topics = (latest.result or {}).get("topics") or []
            cf_ready = isinstance(topics, list)

            notif = await client.call(
                WorkerRequest(
                    id=str(uuid.uuid4()),
                    method="fetch_json",
                    deadline_ms=30_000,
                    payload={"url": f"{self.base_url}/notifications.json?limit=1"},
                )
            )
            if notif.ok and isinstance((notif.result or {}).get("data"), dict):
                # 07-26 ghost-login incident (task 07-26-watch): a 2xx dict
                # from notifications.json alone is NOT proof of a live login —
                # an anonymous CF-passed response has the same shape. Verify
                # current_user via the worker's probe_auth when available.
                probe = await self._worker_probe_auth(client)
                if probe is not None and probe.ok:
                    result = probe.result or {}
                    if not result.get("logged_in"):
                        return OnlineHealth(
                            cf_ready=True,
                            forum_auth_ready=False,
                            category="auth_expired",
                            detail="server session expired (no current_user)",
                            checked_at=checked,
                        )
                    username = result.get("username")
                    user_id = result.get("user_id")
                    return OnlineHealth(
                        cf_ready=True,
                        forum_auth_ready=True,
                        category="ok",
                        detail="在线会话有效（经 Browser Worker 探针；API/curl 路径仍可能被 CF 拦截）",
                        username=username if isinstance(username, str) else None,
                        user_id=user_id if isinstance(user_id, int) else None,
                        checked_at=checked,
                    )
                if (
                    probe is not None
                    and probe.error is not None
                    and probe.error.category.value != "invalid_request"
                ):
                    # probe_auth failed with a classified error (CF / network /
                    # timeout). Keep that category — never misread it as a
                    # logout.
                    return OnlineHealth(
                        cf_ready=True,
                        forum_auth_ready=False,
                        category=probe.error.category.value,
                        detail=f"Worker probe_auth: {probe.error.detail}",
                        checked_at=checked,
                    )
                # Old worker without probe_auth (invalid_request) or transport
                # hiccup: skip the verification gracefully so web_admin and
                # worker deploy order does not matter.
                username, user_id = await self._worker_profile(client)
                return OnlineHealth(
                    cf_ready=True,
                    forum_auth_ready=True,
                    category="ok",
                    detail="在线会话有效（经 Browser Worker 探针；API/curl 路径仍可能被 CF 拦截）",
                    username=username,
                    user_id=user_id,
                    checked_at=checked,
                )

            if notif.error is not None:
                category = notif.error.category.value
                detail = notif.error.detail
                if category in {"auth_expired", "challenge_required"}:
                    # Worker has CF if latest worked; auth may still be bad.
                    if category == "auth_expired":
                        return OnlineHealth(
                            cf_ready=cf_ready,
                            forum_auth_ready=False,
                            category="auth_expired",
                            detail=f"Worker 探针: {detail}",
                            checked_at=checked,
                        )
                    # challenge on notifications while latest worked is uncommon;
                    # treat as auth ambiguity but CF ready.
                    return OnlineHealth(
                        cf_ready=cf_ready,
                        forum_auth_ready=False,
                        category="auth_expired",
                        detail=(
                            "公开源可用（Worker），但登录探针未通过；"
                            f"{detail}"
                        ),
                        checked_at=checked,
                    )

            # latest OK is enough to clear pure CF-down state for watch.
            return OnlineHealth(
                cf_ready=True,
                forum_auth_ready=False,
                category="auth_expired",
                detail="公开源可用（Worker），登录态未确认",
                checked_at=checked,
            )

        try:
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                return asyncio.run(_run())
            # Already inside an event loop (e.g. some ASGI paths): run in a thread.
            import concurrent.futures

            pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
            future = pool.submit(lambda: asyncio.run(_run()))
            try:
                return future.result(timeout=WORKER_HEALTH_PROBE_TIMEOUT_SECONDS)
            except concurrent.futures.TimeoutError:
                # Do not use the context-manager form here: it waits for the
                # timed-out thread during __exit__, defeating the deadline.
                return OnlineHealth(
                    cf_ready=False,
                    forum_auth_ready=False,
                    category="worker_unavailable",
                    detail="Worker 探针超时",
                    checked_at=checked,
                )
            finally:
                # An in-flight local socket call has its own request deadline.
                # We cannot kill that thread safely, but must not block the
                # synchronous caller while it unwinds.
                pool.shutdown(wait=False, cancel_futures=True)
        except Exception as exc:
            return OnlineHealth(
                cf_ready=False,
                forum_auth_ready=False,
                category="worker_unavailable",
                detail=f"Worker 探针异常: {type(exc).__name__}",
                checked_at=checked,
            )

    def _probe_cf_ready(self, anti: AntiCFSession) -> bool:
        try:
            resp = anti.get(f"{self.base_url}/latest.json", timeout=10)
        except Exception:
            return False
        try:
            from ai_comment_core.cloudflare import is_cloudflare_challenge_response

            if is_cloudflare_challenge_response(resp):
                return False
        except Exception:
            pass
        return resp.status_code == 200

    @staticmethod
    def _optional_profile(
        anti: AntiCFSession,
    ) -> tuple[Optional[str], Optional[int], Optional[bool]]:
        """Return ``(username, user_id, logged_in)`` from session/current.json.

        ``logged_in`` is a tri-state (R1, task 07-26-watch ghost login):
        ``True`` when the response shows a user, ``False`` when a 200 JSON
        dict explicitly lacks one (server-side logout with local cookies
        still present), and ``None`` when nothing can be concluded (network
        error / non-200 / non-JSON) — the inconclusive cases must never be
        judged as a logout.
        """
        try:
            resp = anti.get(f"{anti.base_url}/session/current.json", timeout=10)
        except Exception:
            return None, None, None
        if resp.status_code != 200:
            return None, None, None
        data = _response_json(resp)
        if data is None:
            return None, None, None
        username, user_id = SessionHealthService._extract_profile(data)
        return username, user_id, user_id is not None

    @staticmethod
    def _extract_profile(data: Optional[dict[str, Any]]) -> tuple[Optional[str], Optional[int]]:
        if not data:
            return None, None
        user_info = data.get("current_user") or data.get("user") or {}
        if not isinstance(user_info, dict):
            user_info = {}
        user_id = data.get("current_user_id") or user_info.get("id")
        username = user_info.get("username")
        if username is not None and not isinstance(username, str):
            username = None
        if user_id is not None and not isinstance(user_id, int):
            try:
                user_id = int(user_id)
            except (TypeError, ValueError):
                user_id = None
        return username, user_id

    async def _worker_probe_auth(self, client: Any) -> Optional[Any]:
        """Call the worker ``probe_auth`` method (R1, task 07-26-watch).

        Returns the raw :class:`WorkerResponse` (ok or classified error) or
        ``None`` on a transport-level failure, which callers treat like an
        old worker without the method: skip verification, never guess.
        """
        import uuid

        from browser_worker.models import WorkerRequest

        try:
            return await client.call(
                WorkerRequest(
                    id=str(uuid.uuid4()),
                    method="probe_auth",
                    deadline_ms=20_000,
                    payload={},
                )
            )
        except Exception:
            return None

    async def _worker_profile(self, client: Any) -> tuple[Optional[str], Optional[int]]:
        """Best-effort username lookup via Worker (session/current.json)."""
        import uuid

        from browser_worker.models import WorkerRequest

        try:
            resp = await client.call(
                WorkerRequest(
                    id=str(uuid.uuid4()),
                    method="fetch_json",
                    deadline_ms=20_000,
                    payload={"url": f"{self.base_url}/session/current.json"},
                )
            )
        except Exception:
            return None, None
        if not resp.ok:
            return None, None
        data = (resp.result or {}).get("data")
        if not isinstance(data, dict):
            return None, None
        return self._extract_profile(data)

    def build(self, *, include_online: Optional[bool] = None) -> SessionHealth:
        local = self.build_local()
        worker = self.build_worker()
        do_online = self.include_online_by_default if include_online is None else include_online
        if do_online:
            online = self.probe_online()
        else:
            online = OnlineHealth(
                cf_ready=local.has_cf_clearance,
                forum_auth_ready=False,
                category="unknown",
                detail="online probe skipped",
            )
        if worker.socket_ok and online.category == "worker_unavailable":
            # A leftover Unix-socket inode is not proof the Worker process is
            # alive.  Reflect a failed Worker RPC in the local health model so
            # operators are not told that a stale socket is healthy.
            worker = replace(
                worker,
                socket_ok=False,
                detail=online.detail or "browser worker unavailable",
            )
        # worker socket failure should surface even if cookies look fine
        if not worker.socket_ok and online.category == "ok":
            # keep online ok but worker detail separate
            pass
        if not worker.socket_ok and online.category in {"unknown", "network"}:
            online = OnlineHealth(
                cf_ready=online.cf_ready,
                forum_auth_ready=online.forum_auth_ready,
                category="worker_unavailable",
                detail=worker.detail or "browser worker unavailable",
                username=online.username,
                user_id=online.user_id,
                checked_at=online.checked_at,
            )
        return SessionHealth(local=local, online=online, worker=worker)


def default_paths(project_root: Path) -> dict[str, Path]:
    worker_paths = resolve_browser_worker_paths()
    user_data = Path(
        os.environ.get("USER_DATA_DIR_PATH", str(project_root / "dev_data" / "user_data"))
    )
    return {
        "api_cookie_path": user_data / "cookies.json",
        "browser_cookie_path": project_root / "browser_data" / "cookies.json",
        "worker_socket_path": worker_paths.socket_path,
        "worker_profile_path": worker_paths.profile_path,
    }
