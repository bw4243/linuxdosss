"""Typed, credential-safe browser Worker protocol values."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


_SENSITIVE_KEYS = {"authorization", "cookie", "set-cookie", "token", "access_token", "refresh_token"}


def _ensure_safe(value: Any) -> None:
    if isinstance(value, Mapping):
        for key, nested_value in value.items():
            if str(key).lower() in _SENSITIVE_KEYS:
                raise ValueError("sensitive protocol value is not allowed")
            _ensure_safe(nested_value)
    elif isinstance(value, (list, tuple)):
        for nested_value in value:
            _ensure_safe(nested_value)
    elif isinstance(value, str) and any(f"{key}=" in value.lower() for key in _SENSITIVE_KEYS):
        raise ValueError("sensitive protocol value is not allowed")


class FailureCategory(str, Enum):
    AUTH_EXPIRED = "auth_expired"
    CHALLENGE_REQUIRED = "challenge_required"
    RATE_LIMITED = "rate_limited"
    UPSTREAM_UNAVAILABLE = "upstream_unavailable"
    WORKER_UNAVAILABLE = "worker_unavailable"
    INVALID_REQUEST = "invalid_request"
    INTERNAL = "internal"


@dataclass(frozen=True)
class WorkerRequest:
    id: str
    method: str
    deadline_ms: int
    payload: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id or self.deadline_ms <= 0:
            raise ValueError("request id and positive deadline_ms are required")
        _ensure_safe(self.payload)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "method": self.method, "deadline_ms": self.deadline_ms, "payload": dict(self.payload)}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "WorkerRequest":
        return cls(str(value["id"]), str(value["method"]), int(value["deadline_ms"]), value.get("payload", {}))


@dataclass(frozen=True)
class WorkerError:
    category: FailureCategory
    detail: str
    retry_after_seconds: int | None = None

    def __post_init__(self) -> None:
        _ensure_safe(self.detail)

    def to_dict(self) -> dict[str, Any]:
        return {"category": self.category.value, "detail": self.detail, "retry_after_seconds": self.retry_after_seconds}


@dataclass(frozen=True)
class WorkerResponse:
    id: str
    ok: bool
    result: Mapping[str, Any] | None = None
    error: WorkerError | None = None

    def __post_init__(self) -> None:
        if self.ok == (self.error is not None):
            raise ValueError("successful response needs result and failed response needs error")
        _ensure_safe(self.result or {})
