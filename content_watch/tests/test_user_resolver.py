from __future__ import annotations

import pytest

from content_watch.user_resolver import (
    LinuxDoUserResolver,
    ResolveUserError,
    ResolvedUser,
)


class _Response:
    def __init__(self, status_code: int, payload=None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if isinstance(self._payload, BaseException):
            raise self._payload
        return self._payload


class _Client:
    base_url = "https://linux.do"

    def __init__(self, response) -> None:
        self.response = response
        self.calls = []

    def _make_request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.response


def test_resolve_username_success() -> None:
    client = _Client(_Response(200, {"user": {"id": 42, "username": "Alice"}}))
    resolver = LinuxDoUserResolver(client)

    result = resolver.resolve(username="alice")

    assert result == ResolvedUser(username="Alice", user_id=42)
    assert client.calls[0][0] == "GET"
    assert client.calls[0][1] == "https://linux.do/u/alice.json"


def test_resolve_username_and_id_mismatch_fails() -> None:
    client = _Client(_Response(200, {"user": {"id": 42, "username": "Alice"}}))
    resolver = LinuxDoUserResolver(client)

    with pytest.raises(ResolveUserError, match="does not match"):
        resolver.resolve(username="alice", user_id=43)


def test_resolve_nonexistent_user_fails() -> None:
    resolver = LinuxDoUserResolver(_Client(_Response(404, {"errors": ["not found"]})))

    with pytest.raises(ResolveUserError, match="not found"):
        resolver.resolve(username="missing")


def test_resolve_cloudflare_or_auth_failure_fails_closed() -> None:
    resolver = LinuxDoUserResolver(_Client(_Response(403, text="challenge")))

    with pytest.raises(ResolveUserError, match="Unable to verify"):
        resolver.resolve(username="alice")


def test_resolve_user_id_only_requires_username() -> None:
    resolver = LinuxDoUserResolver(_Client(_Response(200, {"user": {"id": 42}})))

    with pytest.raises(ResolveUserError, match="username is required"):
        resolver.resolve(user_id=42)


def test_resolve_malformed_response_fails_closed() -> None:
    resolver = LinuxDoUserResolver(_Client(_Response(200, {"user": {"id": 0}})))

    with pytest.raises(ResolveUserError, match="incomplete"):
        resolver.resolve(username="alice")
