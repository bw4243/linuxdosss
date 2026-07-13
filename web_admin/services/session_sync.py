"""Cookie sync bus: Worker / CDP / legacy profile -> API cookies.json."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Optional

from ai_comment_core.anti_cf_session import (
    AntiCFSession,
    has_auth_cookies,
    load_cookies_from_cdp,
    load_flat_cookies,
)

logger = logging.getLogger(__name__)

_AUTH = ("_t", "_forum_session")
_CF = "cf_clearance"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def atomic_write_cookies(path: Path, cookies: Mapping[str, Any]) -> list[str]:
    """Write flat cookies atomically. Returns sorted cookie names."""
    clean = {
        str(k): str(v)
        for k, v in cookies.items()
        if v is not None and str(v) != ""
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    payload = json.dumps(clean, ensure_ascii=False, indent=2)
    tmp.write_text(payload, encoding="utf-8")
    tmp.replace(path)
    # meta without values
    meta = {
        "exported_at": _utc_now(),
        "cookie_names": sorted(clean.keys()),
        "has_auth": has_auth_cookies(clean),
        "has_cf": bool(clean.get(_CF)),
    }
    meta_path = Path(str(path) + ".meta.json")
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(
        "session_sync: wrote cookies names=%s has_auth=%s has_cf=%s path=%s",
        sorted(clean.keys()),
        meta["has_auth"],
        meta["has_cf"],
        path,
    )
    return sorted(clean.keys())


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
        return asyncio.run(
            export_from_worker_async(
                api_cookie_path,
                worker_socket_path,
                require_auth=require_auth,
            )
        )
    except RuntimeError:
        # nested event loop
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(
                export_from_worker_async(
                    api_cookie_path,
                    worker_socket_path,
                    require_auth=require_auth,
                )
            )
        finally:
            loop.close()


def _flaresolverr_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    source = os.environ if env is None else env
    return str(source.get("FLARESOLVERR_ENABLED", "")).lower() in {"1", "true", "yes"}


def _flaresolverr_url(env: Optional[Mapping[str, str]] = None) -> str:
    source = os.environ if env is None else env
    return str(source.get("FLARESOLVERR_URL", "http://127.0.0.1:8191/v1")).rstrip("/")


def export_from_flaresolverr(
    api_cookie_path: Path,
    *,
    base_url: str = "https://linux.do",
    timeout: int = 60,
    env: Optional[Mapping[str, str]] = None,
) -> SyncResult:
    """Optional FlareSolverr bypass to obtain/update cf_clearance.

    Controlled by FLARESOLVERR_ENABLED. Merges returned cookies into the
    existing API cookie file so forum auth cookies are preserved when present.
    """
    if not _flaresolverr_enabled(env):
        return SyncResult(
            success=False,
            source="flaresolverr",
            message="FlareSolverr disabled",
        )
    endpoint = _flaresolverr_url(env)
    target_url = f"{base_url.rstrip('/')}/"
    payload = {
        "cmd": "request.get",
        "url": target_url,
        "maxTimeout": max(1000, int(timeout) * 1000),
    }
    try:
        import httpx

        resp = httpx.post(endpoint, json=payload, timeout=timeout + 5)
    except Exception as exc:
        return SyncResult(
            success=False,
            source="flaresolverr",
            message=f"FlareSolverr 请求失败: {type(exc).__name__}",
        )
    if resp.status_code != 200:
        return SyncResult(
            success=False,
            source="flaresolverr",
            message=f"FlareSolverr HTTP {resp.status_code}",
        )
    try:
        body = resp.json()
    except Exception:
        return SyncResult(
            success=False,
            source="flaresolverr",
            message="FlareSolverr 返回非 JSON",
        )
    if str(body.get("status") or "").lower() not in {"ok", "success"}:
        msg = str(body.get("message") or body.get("status") or "flaresolverr failed")
        return SyncResult(success=False, source="flaresolverr", message=msg[:300])

    solution = body.get("solution") or {}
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

    if not flat.get(_CF):
        return SyncResult(
            success=False,
            source="flaresolverr",
            cookie_names=sorted(flat.keys()),
            has_auth=has_auth_cookies(flat),
            has_cf=False,
            message="FlareSolverr 未返回 cf_clearance",
        )

    # Merge with existing API cookies so login session is not wiped.
    merged = dict(load_flat_cookies(api_cookie_path))
    merged.update(flat)
    names = atomic_write_cookies(api_cookie_path, merged)
    return SyncResult(
        success=True,
        source="flaresolverr",
        cookie_names=names,
        has_auth=has_auth_cookies(merged),
        has_cf=bool(merged.get(_CF)),
        message="已从 FlareSolverr 合并 cookie 到 API 路径",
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
            return _maybe_verify(result, api_cookie_path, verify_online, base_url)

    # Optional CF clearance helper. Does not replace worker as primary scrape path.
    if _flaresolverr_enabled():
        fs_result = export_from_flaresolverr(api_cookie_path, base_url=base_url)
        attempts.append(fs_result)
        # FlareSolverr may only refresh CF; accept if cf present even without auth,
        # but online verify may still fail until forum cookies exist.
        if fs_result.success and fs_result.has_cf:
            return _maybe_verify(fs_result, api_cookie_path, verify_online, base_url)

    cdp_result = export_from_cdp(api_cookie_path, cdp_endpoint=cdp_endpoint, require_auth=True)
    attempts.append(cdp_result)
    if cdp_result.success:
        return _maybe_verify(cdp_result, api_cookie_path, verify_online, base_url)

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
            return _maybe_verify(legacy, api_cookie_path, verify_online, base_url)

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
) -> SyncResult:
    if not verify_online or not result.success:
        return result
    # Prefer SessionHealth worker-first probe when available.
    try:
        from web_admin.services.session_health import SessionHealthService

        online = SessionHealthService(
            api_cookie_path=api_cookie_path,
            browser_cookie_path=Path("/nonexistent/browser_cookies.json"),
            worker_socket_path=Path(
                os.environ.get(
                    "WEB_ADMIN_BROWSER_WORKER_SOCKET_PATH",
                    str(Path.home() / ".local/share/linuxdo-web-admin/browser_worker.sock"),
                )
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
