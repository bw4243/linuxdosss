"""Cookie sync bus: Worker / CDP / legacy profile -> API cookies.json."""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional

from ai_comment_core.anti_cf_session import (
    AntiCFSession,
    has_auth_cookies,
    load_cookies_from_cdp,
    load_flat_cookies,
)
from browser_worker.config import resolve_browser_worker_paths

from .cookie_store import atomic_write_cookies as _atomic_write_cookies

logger = logging.getLogger(__name__)

_AUTH = ("_t", "_forum_session")
_CF = "cf_clearance"


@dataclass(frozen=True)
class SyncResult:
    success: bool
    source: str  # worker|cdp|legacy|none
    cookie_names: list[str] = field(default_factory=list)
    has_auth: bool = False
    has_cf: bool = False
    message: str = ""
    online_valid: Optional[bool] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _log_cookie_write(path: Path, names: list[str], cookies: Mapping[str, Any]) -> None:
    """Log diagnostic metadata only; cookie values never leave memory."""

    logger.info(
        "session_sync: wrote cookies count=%s has_auth=%s has_cf=%s path=%s",
        len(names),
        has_auth_cookies(cookies),
        bool(cookies.get(_CF)),
        path,
    )


def atomic_write_cookies(path: Path, cookies: Mapping[str, Any]) -> list[str]:
    """Compatibility facade for the shared private cookie writer."""

    names = _atomic_write_cookies(path, cookies)
    _log_cookie_write(Path(path), names, cookies)
    return names


def export_from_cdp(
    api_cookie_path: Path,
    *,
    cdp_endpoint: Optional[str] = None,
    require_auth: bool = True,
    require_cf: bool = True,
) -> SyncResult:
    endpoint = cdp_endpoint or os.environ.get("CDP_ENDPOINT") or "http://127.0.0.1:9222"
    try:
        cookies = load_cookies_from_cdp(endpoint)
    except Exception as exc:
        return SyncResult(
            success=False,
            source="cdp",
            message=f"CDP 导出失败: {type(exc).__name__}",
        )
    has_auth = has_auth_cookies(cookies)
    has_cf = bool(cookies.get(_CF))
    if require_auth and not has_auth:
        return SyncResult(
            success=False,
            source="cdp",
            cookie_names=sorted(cookies.keys()),
            has_auth=has_auth,
            has_cf=has_cf,
            message="CDP 会话缺少论坛登录 cookie",
        )
    if require_cf and not has_cf:
        return SyncResult(
            success=False,
            source="cdp",
            cookie_names=sorted(cookies.keys()),
            has_auth=has_auth,
            has_cf=has_cf,
            message="CDP 会话缺少 cf_clearance",
        )
    names = atomic_write_cookies(api_cookie_path, cookies)
    return SyncResult(
        success=True,
        source="cdp",
        cookie_names=names,
        has_auth=has_auth_cookies(load_flat_cookies(api_cookie_path)),
        has_cf=bool(load_flat_cookies(api_cookie_path).get(_CF)),
        message="已从 CDP 导出到 API cookies",
    )


async def export_from_worker_async(
    api_cookie_path: Path,
    worker_socket_path: Path,
    *,
    require_auth: bool = True,
) -> SyncResult:
    try:
        from browser_worker.client import BrowserWorkerClient
        from browser_worker.models import WorkerRequest
    except Exception as exc:
        return SyncResult(
            success=False,
            source="worker",
            message=f"worker client unavailable: {type(exc).__name__}",
        )

    client = BrowserWorkerClient(Path(worker_socket_path))
    resp = await client.call(
        WorkerRequest(
            id=str(uuid.uuid4()),
            method="export_cookies",
            deadline_ms=15_000,
            payload={},
        )
    )
    if not resp.ok or not resp.result:
        detail = resp.error.detail if resp.error else "worker export failed"
        category = resp.error.category.value if resp.error else "worker_unavailable"
        return SyncResult(
            success=False,
            source="worker",
            message=f"{category}: {detail}",
        )
    cookies = resp.result.get("cookies") or {}
    if not isinstance(cookies, dict):
        return SyncResult(success=False, source="worker", message="worker returned invalid cookies")
    # values allowed only over local unix socket; never log them
    has_auth = has_auth_cookies(cookies)
    has_cf = bool(cookies.get(_CF))
    names = sorted(str(k) for k in cookies.keys())
    if require_auth and not has_auth:
        return SyncResult(
            success=False,
            source="worker",
            cookie_names=names,
            has_auth=has_auth,
            has_cf=has_cf,
            message="Worker profile 缺少论坛登录 cookie",
        )
    written = atomic_write_cookies(api_cookie_path, cookies)
    return SyncResult(
        success=True,
        source="worker",
        cookie_names=written,
        has_auth=has_auth,
        has_cf=has_cf,
        message="已从 Browser Worker 导出到 API cookies",
    )


def export_from_worker(
    api_cookie_path: Path,
    worker_socket_path: Path,
    *,
    require_auth: bool = True,
) -> SyncResult:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        return SyncResult(
            success=False,
            source="worker",
            message="同步 Worker 导出不能在活动事件循环中执行；请使用 export_from_worker_async",
        )
    try:
        return asyncio.run(
            export_from_worker_async(
                api_cookie_path,
                worker_socket_path,
                require_auth=require_auth,
            )
        )
    except Exception as exc:  # noqa: BLE001 - sync boundary must not leak loop errors
        return SyncResult(
            success=False,
            source="worker",
            message=f"worker export error: {type(exc).__name__}",
        )


def _flaresolverr_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    source = os.environ if env is None else env
    return str(source.get("FLARESOLVERR_ENABLED", "")).lower() in {"1", "true", "yes"}


def _flaresolverr_url(env: Optional[Mapping[str, str]] = None) -> str:
    source = os.environ if env is None else env
    return str(source.get("FLARESOLVERR_URL", "http://127.0.0.1:8191/v1")).rstrip("/")


def _flaresolverr_timeout(env: Optional[Mapping[str, str]] = None, default: int = 90) -> int:
    source = os.environ if env is None else env
    raw = source.get("FLARESOLVERR_TIMEOUT", str(default))
    try:
        return max(15, int(raw))
    except (TypeError, ValueError):
        return default


def _flaresolverr_proxy(env: Optional[Mapping[str, str]] = None) -> Optional[str]:
    source = os.environ if env is None else env
    proxy = str(source.get("FLARESOLVERR_PROXY") or "").strip()
    return proxy or None


def _flaresolverr_fallback_worker(env: Optional[Mapping[str, str]] = None) -> bool:
    source = os.environ if env is None else env
    # Default ON: linux.do currently defeats stock FlareSolverr; Worker is the real solver.
    raw = source.get("FLARESOLVERR_FALLBACK_WORKER")
    if raw is None or str(raw).strip() == "":
        return True
    return str(raw).lower() in {"1", "true", "yes"}


def _parse_flaresolverr_cookies(solution: Mapping[str, Any]) -> dict[str, str]:
    raw_cookies = solution.get("cookies") or []
    flat: dict[str, str] = {}
    if isinstance(raw_cookies, list):
        for item in raw_cookies:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            value = item.get("value")
            if name and value is not None and str(value) != "":
                flat[str(name)] = str(value)
    elif isinstance(raw_cookies, dict):
        for name, value in raw_cookies.items():
            if value is not None and str(value) != "":
                flat[str(name)] = str(value)
    return flat


def _call_flaresolverr(
    *,
    endpoint: str,
    target_url: str,
    timeout: int,
    proxy: Optional[str] = None,
    cookies: Optional[list[dict[str, str]]] = None,
) -> tuple[Optional[dict[str, Any]], str]:
    """Return (body, error_message). body is set only on HTTP-level success with JSON."""
    payload: dict[str, Any] = {
        "cmd": "request.get",
        "url": target_url,
        "maxTimeout": max(1000, int(timeout) * 1000),
    }
    if proxy:
        payload["proxy"] = {"url": proxy}
    if cookies:
        payload["cookies"] = cookies
    try:
        import httpx

        resp = httpx.post(endpoint, json=payload, timeout=timeout + 20)
    except Exception as exc:
        return None, f"FlareSolverr 请求失败: {type(exc).__name__}"
    try:
        body = resp.json()
    except Exception:
        return None, f"FlareSolverr HTTP {resp.status_code} 非 JSON"
    if not isinstance(body, dict):
        return None, "FlareSolverr 返回无效 JSON"
    if resp.status_code != 200 or str(body.get("status") or "").lower() not in {
        "ok",
        "success",
    }:
        msg = str(body.get("message") or body.get("status") or f"HTTP {resp.status_code}")
        return body, f"FlareSolverr 失败: {msg[:240]}"
    return body, ""


DEFAULT_CF_RECOVERY_DEADLINE_MS = 600_000


async def export_cf_via_worker_async(
    api_cookie_path: Path,
    worker_socket_path: Path,
    *,
    deadline_ms: int = DEFAULT_CF_RECOVERY_DEADLINE_MS,
) -> SyncResult:
    """Use Browser Worker ensure_cf + export as a CF solver for linux.do."""
    try:
        from watch_runtime.session_guard import run_cf_recovery
    except Exception as exc:
        return SyncResult(
            success=False,
            source="worker_cf",
            message=f"worker CF recovery unavailable: {type(exc).__name__}",
        )

    try:
        result = await run_cf_recovery(
            worker_socket_path=Path(worker_socket_path),
            api_cookie_path=Path(api_cookie_path),
            deadline_ms=deadline_ms,
        )
    except Exception as exc:
        return SyncResult(
            success=False,
            source="worker_cf",
            message=f"worker CF recovery error: {type(exc).__name__}",
        )

    if not result.get("success"):
        return SyncResult(
            success=False,
            source="worker_cf",
            message=str(result.get("detail") or result.get("stage") or "worker CF recovery failed"),
            cookie_names=list(result.get("cookie_names") or []),
            has_auth=bool(result.get("has_auth")),
            has_cf=bool(result.get("has_cf")),
        )
    cookies = load_flat_cookies(api_cookie_path)
    if not cookies.get(_CF):
        return SyncResult(
            success=False,
            source="worker_cf",
            cookie_names=sorted(cookies.keys()),
            has_auth=has_auth_cookies(cookies),
            has_cf=False,
            message="Worker CF recovery completed without cf_clearance",
        )
    return SyncResult(
        success=True,
        source="worker_cf",
        cookie_names=sorted(cookies.keys()),
        has_auth=has_auth_cookies(cookies),
        has_cf=bool(cookies.get(_CF)),
        message="已通过 Browser Worker ensure_cf 导出 cookie",
    )


def export_cf_via_worker(
    api_cookie_path: Path,
    worker_socket_path: Path,
    *,
    deadline_ms: int = DEFAULT_CF_RECOVERY_DEADLINE_MS,
) -> SyncResult:
    """Synchronous wrapper for worker CF recovery outside an event loop."""

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        return SyncResult(
            success=False,
            source="worker_cf",
            message="同步 Worker CF 恢复不能在活动事件循环中执行；请使用 export_cf_via_worker_async",
        )
    try:
        return asyncio.run(
            export_cf_via_worker_async(
                api_cookie_path,
                worker_socket_path,
                deadline_ms=deadline_ms,
            )
        )
    except Exception as exc:  # noqa: BLE001 - sync boundary must not leak loop errors
        return SyncResult(
            success=False,
            source="worker_cf",
            message=f"worker CF recovery error: {type(exc).__name__}",
        )


def export_from_flaresolverr(
    api_cookie_path: Path,
    *,
    base_url: str = "https://linux.do",
    timeout: Optional[int] = None,
    env: Optional[Mapping[str, str]] = None,
    worker_socket_path: Optional[Path] = None,
) -> SyncResult:
    """Optional CF clearance helper.

    1. Prefer Browser Worker ensure_cf when its configured socket is present.
    2. Try stock FlareSolverr only when Worker recovery is unavailable/fails.
    3. Retry FlareSolverr with proxy / existing cookies when configured.

    Controlled by FLARESOLVERR_ENABLED. Worker fallback:
    FLARESOLVERR_FALLBACK_WORKER (default true).
    """
    if not _flaresolverr_enabled(env):
        return SyncResult(
            success=False,
            source="flaresolverr",
            message="FlareSolverr disabled",
        )
    worker_fallback = _flaresolverr_fallback_worker(env)
    worker_socket = Path(worker_socket_path) if worker_socket_path else resolve_browser_worker_paths(env).socket_path
    attempts: list[str] = []
    if worker_fallback and worker_socket.exists():
        worker_result = export_cf_via_worker(api_cookie_path, worker_socket)
        if worker_result.success:
            return worker_result
        attempts.append(f"worker_cf:{worker_result.message[:120]}")

    endpoint = _flaresolverr_url(env)
    timeout = int(timeout if timeout is not None else _flaresolverr_timeout(env))
    proxy = _flaresolverr_proxy(env)
    target_urls = [
        f"{base_url.rstrip('/')}/",
        f"{base_url.rstrip('/')}/latest.json",
    ]

    existing = load_flat_cookies(api_cookie_path)
    primed = [
        {"name": str(k), "value": str(v)}
        for k, v in existing.items()
        if v is not None and str(v) != ""
    ]

    for target_url in target_urls:
        for label, extra in (
            ("plain", {}),
            ("proxy", {"proxy": proxy} if proxy else None),
            ("primed_cookies", {"cookies": primed} if primed else None),
        ):
            if extra is None:
                continue
            body, err = _call_flaresolverr(
                endpoint=endpoint,
                target_url=target_url,
                timeout=timeout,
                proxy=extra.get("proxy"),
                cookies=extra.get("cookies"),
            )
            if err:
                attempts.append(f"{label}:{err[:120]}")
                continue
            assert body is not None
            solution = body.get("solution") or {}
            if not isinstance(solution, dict):
                attempts.append(f"{label}:missing solution")
                continue
            flat = _parse_flaresolverr_cookies(solution)
            if not flat.get(_CF):
                attempts.append(f"{label}:no cf_clearance")
                continue
            merged = dict(existing)
            merged.update(flat)
            names = atomic_write_cookies(api_cookie_path, merged)
            return SyncResult(
                success=True,
                source="flaresolverr",
                cookie_names=names,
                has_auth=has_auth_cookies(merged),
                has_cf=True,
                message=f"已从 FlareSolverr 合并 cookie（{label}）",
            )

    summary = attempts[-1] if attempts else "unknown failure"
    return SyncResult(
        success=False,
        source="flaresolverr",
        message=(
            "FlareSolverr 无法通过 linux.do Cloudflare 挑战"
            f"（{summary}）。请依赖 Browser Worker，或为 FS 配置可用代理/host 网络。"
        )[:400],
    )


def export_from_legacy_script(
    project_root: Path,
    *,
    timeout: int = 75,
) -> SyncResult:
    script = Path(project_root) / "refresh_api_cookies.py"
    if not script.is_file():
        return SyncResult(success=False, source="legacy", message="刷新脚本不存在")
    try:
        result = subprocess.run(
            [
                "python3",
                str(script),
                "--once",
                "--open-browser-on-failure",
                "--manual-timeout",
                "45",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(project_root),
        )
    except subprocess.TimeoutExpired:
        return SyncResult(success=False, source="legacy", message="刷新超时")
    except (subprocess.SubprocessError, OSError) as exc:
        return SyncResult(success=False, source="legacy", message=str(exc))

    if result.returncode == 0:
        return SyncResult(
            success=True,
            source="legacy",
            message="遗留脚本刷新成功",
        )
    message = (result.stdout or result.stderr or "刷新失败").strip()
    # avoid dumping secrets if script printed any values (best-effort redaction)
    if "cookie" in message.lower() and "=" in message:
        message = message.splitlines()[0][:200]
    return SyncResult(
        success=False,
        source="legacy",
        message=message[:500] or "刷新失败",
    )


def sync_cookies(
    *,
    api_cookie_path: Path,
    worker_socket_path: Optional[Path] = None,
    project_root: Optional[Path] = None,
    cdp_endpoint: Optional[str] = None,
    verify_online: bool = True,
    base_url: str = "https://linux.do",
) -> SyncResult:
    """Try worker → FlareSolverr(opt) → CDP → legacy. Optionally online-verify."""
    attempts: list[SyncResult] = []

    if worker_socket_path and Path(worker_socket_path).exists():
        result = export_from_worker(api_cookie_path, Path(worker_socket_path), require_auth=True)
        attempts.append(result)
        if result.success:
            return _maybe_verify(
                result,
                api_cookie_path,
                verify_online,
                base_url,
                worker_socket_path=Path(worker_socket_path),
            )

    # Optional CF clearance helper. Does not replace worker as primary scrape path.
    # On linux.do, stock FlareSolverr often times out; export_from_flaresolverr
    # falls back to Browser Worker ensure_cf by default.
    if _flaresolverr_enabled():
        fs_result = export_from_flaresolverr(
            api_cookie_path,
            base_url=base_url,
            worker_socket_path=Path(worker_socket_path) if worker_socket_path else None,
        )
        attempts.append(fs_result)
        # Accept CF refresh even without forum auth; verify may still fail.
        if fs_result.success and (fs_result.has_cf or fs_result.has_auth):
            return _maybe_verify(
                fs_result,
                api_cookie_path,
                verify_online,
                base_url,
                worker_socket_path=worker_socket_path,
            )

    cdp_result = export_from_cdp(api_cookie_path, cdp_endpoint=cdp_endpoint, require_auth=True)
    attempts.append(cdp_result)
    if cdp_result.success:
        return _maybe_verify(
            cdp_result,
            api_cookie_path,
            verify_online,
            base_url,
            worker_socket_path=worker_socket_path,
        )

    if project_root is not None:
        legacy = export_from_legacy_script(project_root)
        attempts.append(legacy)
        if legacy.success:
            cookies = load_flat_cookies(api_cookie_path)
            legacy = SyncResult(
                success=True,
                source="legacy",
                cookie_names=sorted(cookies.keys()),
                has_auth=has_auth_cookies(cookies),
                has_cf=bool(cookies.get(_CF)),
                message=legacy.message,
            )
            return _maybe_verify(
                legacy,
                api_cookie_path,
                verify_online,
                base_url,
                worker_socket_path=worker_socket_path,
            )

    # Prefer the most specific failure message
    for item in attempts:
        if item.message and item.source != "flaresolverr":
            return SyncResult(
                success=False,
                source=item.source,
                cookie_names=item.cookie_names,
                has_auth=item.has_auth,
                has_cf=item.has_cf,
                message=item.message,
                online_valid=False,
            )
    for item in attempts:
        if item.message:
            return SyncResult(
                success=False,
                source=item.source,
                cookie_names=item.cookie_names,
                has_auth=item.has_auth,
                has_cf=item.has_cf,
                message=item.message,
                online_valid=False,
            )
    return SyncResult(success=False, source="none", message="无可用 cookie 源")


def _maybe_verify(
    result: SyncResult,
    api_cookie_path: Path,
    verify_online: bool,
    base_url: str,
    *,
    worker_socket_path: Optional[Path] = None,
) -> SyncResult:
    if not verify_online or not result.success:
        return result
    # Prefer SessionHealth worker-first probe when available.
    try:
        from web_admin.services.session_health import SessionHealthService

        online = SessionHealthService(
            api_cookie_path=api_cookie_path,
            browser_cookie_path=Path("/nonexistent/browser_cookies.json"),
            worker_socket_path=(
                Path(worker_socket_path)
                if worker_socket_path is not None
                else resolve_browser_worker_paths().socket_path
            ),
            worker_profile_path=None,
            base_url=base_url,
        ).probe_online()
        online_valid = bool(online.forum_auth_ready or online.cf_ready)
        detail = result.message
        if online.forum_auth_ready:
            detail = f"{result.message}; 在线验证通过（{online.detail}）"
            return SyncResult(
                success=True,
                source=result.source,
                cookie_names=result.cookie_names,
                has_auth=result.has_auth,
                has_cf=result.has_cf,
                message=detail,
                online_valid=True,
            )
        if online.cf_ready and result.source == "flaresolverr":
            # CF-only refresh is still useful even without forum auth.
            return SyncResult(
                success=True,
                source=result.source,
                cookie_names=result.cookie_names,
                has_auth=result.has_auth,
                has_cf=result.has_cf,
                message=f"{result.message}; CF 就绪但论坛登录未确认（{online.detail}）",
                online_valid=False,
            )
        return SyncResult(
            success=False if not online.forum_auth_ready else True,
            source=result.source,
            cookie_names=result.cookie_names,
            has_auth=result.has_auth,
            has_cf=result.has_cf,
            message=f"{result.message}; {online.detail}",
            online_valid=bool(online.forum_auth_ready),
        )
    except Exception:
        pass

    anti = AntiCFSession(api_cookie_path, base_url=base_url)
    try:
        resp = anti.get(f"{base_url.rstrip('/')}/notifications.json?limit=1", timeout=10)
    except Exception as exc:
        return SyncResult(
            success=result.success,
            source=result.source,
            cookie_names=result.cookie_names,
            has_auth=result.has_auth,
            has_cf=result.has_cf,
            message=f"{result.message}; 在线验证失败: {type(exc).__name__}",
            online_valid=False,
        )
    online_valid = resp.status_code == 200
    detail = result.message
    if not online_valid:
        detail = f"{result.message}; 导出成功但在线仍未登录 (HTTP {resp.status_code})"
    return SyncResult(
        success=result.success and online_valid,
        source=result.source,
        cookie_names=result.cookie_names,
        has_auth=result.has_auth,
        has_cf=result.has_cf,
        message=detail,
        online_valid=online_valid,
    )
