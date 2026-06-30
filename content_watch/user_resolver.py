"""Linux.do user identity resolution for watch author allowlist."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from urllib.parse import quote


class ResolveUserError(ValueError):
    """Raised when a Linux.do user identity cannot be verified."""


@dataclass(frozen=True)
class ResolvedUser:
    username: str
    user_id: int


class LinuxDoUserResolver:
    """Resolve and validate Linux.do username/user_id pairs."""

    def __init__(self, api_client) -> None:
        self._api_client = api_client

    def resolve(
        self,
        *,
        username: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> ResolvedUser:
        clean_username = (username or "").strip()
        clean_user_id = int(user_id) if user_id is not None else None

        if not clean_username:
            raise ResolveUserError("username is required for Linux.do user verification")
        if clean_user_id is not None and clean_user_id <= 0:
            raise ResolveUserError("user_id must be positive")

        resolved = self._resolve_by_username(clean_username)
        if clean_user_id is not None and resolved.user_id != clean_user_id:
            raise ResolveUserError(
                f"username {resolved.username!r} resolves to user_id={resolved.user_id}, "
                f"which does not match supplied user_id={clean_user_id}"
            )
        return resolved

    def _resolve_by_username(self, username: str) -> ResolvedUser:
        base = str(getattr(self._api_client, "base_url", "https://linux.do")).rstrip("/")
        url = f"{base}/u/{quote(username, safe='')}.json"
        try:
            response = self._api_client._make_request(
                "GET",
                url,
                header_flow="api_json",
                headers={"Referer": base, "Origin": base},
            )
        except Exception as exc:  # noqa: BLE001 - trusted allowlist must fail closed.
            raise ResolveUserError(f"Unable to verify Linux.do user: {exc}") from exc

        status_code = int(getattr(response, "status_code", 0) or 0)
        if status_code == 404:
            raise ResolveUserError(f"Linux.do user {username!r} was not found")
        if status_code in {401, 403, 429} or status_code >= 500:
            raise ResolveUserError(
                f"Unable to verify Linux.do user {username!r}; status={status_code}"
            )
        if status_code != 200:
            raise ResolveUserError(
                f"Unable to verify Linux.do user {username!r}; status={status_code}"
            )

        try:
            payload = response.json()
        except Exception as exc:  # noqa: BLE001
            raise ResolveUserError(
                "Unable to parse Linux.do user verification response"
            ) from exc

        user = payload.get("user") if isinstance(payload, dict) else None
        if not isinstance(user, dict):
            raise ResolveUserError(
                "Linux.do user verification response missing user object"
            )
        resolved_username = str(user.get("username") or "").strip()
        try:
            resolved_user_id = int(user.get("id") or 0)
        except (TypeError, ValueError) as exc:
            raise ResolveUserError(
                "Linux.do user verification response has invalid user id"
            ) from exc
        if not resolved_username or resolved_user_id <= 0:
            raise ResolveUserError(
                "Linux.do user verification response is incomplete"
            )
        return ResolvedUser(username=resolved_username, user_id=resolved_user_id)


__all__ = ["ResolveUserError", "ResolvedUser", "LinuxDoUserResolver"]
