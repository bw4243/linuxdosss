"""Audit middleware.

Captures non-readonly requests against ``/admin/*`` and ``/watch/*``
and persists them to :class:`web_admin.services.audit_log.AuditLog`.

The middleware intentionally does **not** attempt to compute
``before / after`` snapshots — that would require running every
endpoint twice (or hooking each router) and double the write
amplification. We capture the request payload (truncated) instead,
which combined with ``method + path + status_code`` is enough to
reconstruct what the operator did. PRD §5 explicitly approves this
precision / performance trade-off.

User identity is extracted from the JWT bearer header without
re-validating the signature — the underlying request still goes
through ``get_current_user`` for real auth; we just need the
username for audit attribution. If JWT decode fails or the header
is missing, ``user / role`` stay null.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from dataclasses import asdict, is_dataclass
from typing import Awaitable, Callable, Optional

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from ..services.audit_log import AuditLog

logger = logging.getLogger(__name__)


_READONLY_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_AUDITED_PREFIXES = ("/admin", "/watch", "/auth/login")
_PAYLOAD_MAX = 2000
_SENSITIVE_KEYS = {
    "password",
    "new_password",
    "old_password",
    "api_key",
    "token",
    "secret",
    "corp_secret",
    "smtp_password",
    "webhook",
    "url",
}

_RULE_TARGET = re.compile(r"^/watch/rules(?:/([^/]+))?")
_HIT_TARGET = re.compile(r"^/watch/hits/(\d+)")
_SETTINGS_TARGET = re.compile(r"^/admin/settings/([^/]+)")
_NOTIFIER_TARGET = re.compile(r"^/admin/notifier/([^/]+)")
_LIFECYCLE_TARGET = re.compile(r"^/watch/(start|stop|restart|scan-now)$")


class AuditMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, audit_log: AuditLog) -> None:
        super().__init__(app)
        self._audit_log = audit_log

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        method = request.method.upper()
        path = request.url.path

        # Skip readonly methods + endpoints outside the audited surface.
        if method in _READONLY_METHODS or not any(
            path.startswith(prefix) for prefix in _AUDITED_PREFIXES
        ):
            return await call_next(request)

        # Capture body before forwarding, then re-inject so the route
        # handler still sees it.
        body = await request.body()
        payload_excerpt = self._extract_payload(
            body,
            request.headers.get("content-type", ""),
            path,
        )
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        target_kind, target_id, action = self._classify(path, method)
        before = self._snapshot(request, path, body, after=False)

        async def _replay() -> dict:
            return {"type": "http.request", "body": body, "more_body": False}

        request._receive = _replay  # type: ignore[attr-defined]

        # User / role from JWT (best-effort decode; do NOT re-validate).
        user, role = self._extract_identity(request, body, request.headers.get("content-type", ""))

        response = await call_next(request)

        after = self._snapshot(request, path, body, after=True)

        try:
            self._audit_log.record(
                user=user,
                role=role,
                method=method,
                path=path,
                target_kind=target_kind,
                target_id=target_id,
                action=action,
                status_code=response.status_code,
                before=before,
                after=after if response.status_code < 500 else None,
                payload=payload_excerpt,
                request_id=request_id,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Audit middleware: record failed")

        # Surface request_id for clients to correlate.
        response.headers["X-Request-ID"] = request_id
        return response

    @staticmethod
    def _extract_payload(body: bytes, content_type: str, path: str = "") -> Optional[str]:
        if not body:
            return None
        try:
            text = body.decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            return None
        # Mask password fields in known auth bodies before logging.
        if "json" in content_type.lower():
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    parsed = AuditMiddleware._mask_payload_dict(parsed, path)
                    text = json.dumps(parsed, ensure_ascii=False)
            except Exception:  # noqa: BLE001
                pass
        if len(text) > _PAYLOAD_MAX:
            return text[:_PAYLOAD_MAX] + "[truncated]"
        return text

    @staticmethod
    def _extract_identity(
        request: Request,
        body: bytes = b"",
        content_type: str = "",
    ) -> tuple[Optional[str], Optional[str]]:
        auth = request.headers.get("Authorization", "")
        if not auth.lower().startswith("bearer "):
            if request.url.path == "/auth/login" and "json" in content_type.lower():
                try:
                    payload = json.loads(body.decode("utf-8", errors="replace"))
                    username = payload.get("username") if isinstance(payload, dict) else None
                    return (str(username) if username is not None else None), None
                except Exception:  # noqa: BLE001
                    return None, None
            return None, None
        token = auth.split(None, 1)[1].strip()
        try:
            import jwt
            # Decode without verifying — purely for attribution.
            payload = jwt.decode(token, options={"verify_signature": False})
            user = payload.get("sub")
            role = payload.get("role")
            return (
                str(user) if user is not None else None,
                str(role) if role is not None else None,
            )
        except Exception:  # noqa: BLE001
            return None, None

    @staticmethod
    def _mask_payload_dict(payload: dict, path: str) -> dict:
        masked = dict(payload)
        force_value_mask = any(
            token in path.upper()
            for token in ("PASSWORD", "SECRET", "API_KEY", "WEBHOOK", "TOKEN")
        )
        for key in list(masked):
            lowered = str(key).lower()
            if force_value_mask and key == "value":
                masked[key] = "****"
                continue
            if any(sensitive in lowered for sensitive in _SENSITIVE_KEYS):
                masked[key] = "****"
        return masked

    @staticmethod
    def _snapshot(request: Request, path: str, body: bytes, *, after: bool) -> Optional[str]:
        try:
            obj = AuditMiddleware._snapshot_object(request, path, body, after=after)
            if obj is None:
                return None
            text = json.dumps(obj, ensure_ascii=False, default=str)
            if len(text) > _PAYLOAD_MAX:
                return text[:_PAYLOAD_MAX] + "[truncated]"
            return text
        except Exception:  # noqa: BLE001
            logger.debug("Audit middleware: snapshot failed", exc_info=True)
            return None

    @staticmethod
    def _snapshot_object(request: Request, path: str, body: bytes, *, after: bool):
        app = request.app
        if path.startswith("/watch/rules"):
            m = _RULE_TARGET.match(path)
            name = m.group(1) if m else None
            if after and request.method.upper() == "DELETE":
                return None
            store = getattr(getattr(app.state, "watch_assembly", None), "store", lambda: None)()
            if _is_mock(store):
                return None
            if path == "/watch/rules" and request.method.upper() == "POST":
                payload = _json_body(body)
                name = payload.get("name") if isinstance(payload, dict) else None
            elif after and request.method.upper() == "PATCH":
                payload = _json_body(body)
                if isinstance(payload, dict) and payload.get("new_name"):
                    name = str(payload["new_name"])
            if not name or store is None:
                return None
            rule = store.get_rule_by_name(str(name))
            return _jsonable(rule)
        if path == "/watch/schedule":
            assembly = getattr(app.state, "watch_assembly", None)
            return _jsonable(assembly.schedule_load().schedule) if assembly else None
        if path == "/watch/sources":
            assembly = getattr(app.state, "watch_assembly", None)
            return {"raw": getattr(assembly.config, "sources_raw_override", None)} if assembly else None
        m = _HIT_TARGET.match(path)
        if m:
            assembly = getattr(app.state, "watch_assembly", None)
            return assembly.store().get_hit_detail(int(m.group(1))) if assembly else None
        m = _SETTINGS_TARGET.match(path)
        if m:
            service = getattr(app.state, "settings", None)
            if service is None:
                return None
            resolved = service.get_resolved(m.group(1))
            value = "****" if resolved.sensitive else resolved.value
            return {"key": resolved.key, "value": value, "source": resolved.source}
        m = _NOTIFIER_TARGET.match(path)
        if m:
            svc = getattr(app.state, "notifier_service", None)
            if svc is None:
                return None
            channel = m.group(1)
            return next(
                (status.__dict__ for status in svc.status() if status.name == channel),
                None,
            )
        return None

    @staticmethod
    def _classify(path: str, method: str) -> tuple[Optional[str], Optional[str], Optional[str]]:
        """Best-effort tagging — ``(target_kind, target_id, action)``.

        Unknown shapes fall through to ``(None, None, method.lower())``
        which still keeps the audit row useful for free-text search.
        """
        if path == "/auth/login":
            return "auth", None, "login"
        if path.startswith("/auth/"):
            return "auth", None, path.rsplit("/", 1)[-1] or method.lower()

        m = _RULE_TARGET.match(path)
        if m:
            name = m.group(1)
            if path.endswith("/rollback"):
                return "rule", name, "rollback"
            if "/versions/" in path:
                return "rule_version", name, method.lower()
            if path.endswith("/feedback"):
                return "hit_feedback", None, method.lower()
            if path.endswith("/skip"):
                return "hit", None, "skip"
            if path.endswith("/repush"):
                return "hit", None, "repush"
            if method == "POST":
                return "rule", name, "create"
            if method == "PUT":
                return "rule", name, "update"
            if method == "PATCH":
                return "rule", name, "patch"
            if method == "DELETE":
                return "rule", name, "delete"
            return "rule", name, method.lower()

        m = _HIT_TARGET.match(path)
        if m:
            hid = m.group(1)
            if path.endswith("/feedback"):
                return "hit_feedback", hid, method.lower()
            if path.endswith("/skip"):
                return "hit", hid, "skip"
            if path.endswith("/repush"):
                return "hit", hid, "repush"
            return "hit", hid, method.lower()

        m = _SETTINGS_TARGET.match(path)
        if m:
            return "setting", m.group(1), method.lower()

        m = _NOTIFIER_TARGET.match(path)
        if m:
            channel = m.group(1)
            if path.endswith("/test"):
                return "notifier", channel, "test"
            if path.endswith("/enable"):
                return "notifier", channel, "enable"
            if path.endswith("/disable"):
                return "notifier", channel, "disable"
            return "notifier", channel, method.lower()

        m = _LIFECYCLE_TARGET.match(path)
        if m:
            return "service", None, m.group(1)

        if path == "/watch/sources":
            return "sources", None, method.lower()
        if path == "/watch/schedule":
            return "schedule", None, method.lower()
        if path == "/admin/llm-config":
            return "llm_config", None, method.lower()
        if path == "/watch/export":
            return "rules", None, "export"
        if path == "/watch/import":
            return "rules", None, "import"

        return None, None, method.lower()


def _json_body(body: bytes):
    if not body:
        return None
    try:
        return json.loads(body.decode("utf-8", errors="replace"))
    except Exception:  # noqa: BLE001
        return None


def _jsonable(value):
    if value is None:
        return None
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, dict):
        return value
    if hasattr(value, "__dict__"):
        return dict(value.__dict__)
    return value


def _is_mock(value) -> bool:
    return type(value).__module__.startswith("unittest.mock")


__all__ = ["AuditMiddleware"]
