"""Shared test fixtures and safety nets.

Hard requirement: tests MUST NOT touch the live forum.
This conftest blocks any unmocked outbound socket connection to a *remote*
host so a forgotten ``mock.patch`` cannot accidentally publish a reply or
hit ``https://linux.do`` (or any other external endpoint).

Loopback connections (127.0.0.1, ::1, localhost) stay allowed because the
Windows asyncio ProactorEventLoop builds its self-pipe via
``socket.socketpair()`` which connects to 127.0.0.1, and several tests
spin up local HTTP fixtures.

Tests that legitimately need outbound access — vanishingly rare — can opt
back in with the ``allow_real_network`` fixture.
"""
from __future__ import annotations

import socket
from typing import Any

import pytest


_BLOCKED_HOSTS_HINT = (
    "linux.do / zuanke8.com / xianbao.fun / googleapis.com / "
    "modelscope.cn / wechat / generativelanguage / openai endpoints"
)

_LOOPBACK_PREFIXES = ("127.", "::1", "localhost", "0.0.0.0")


_ORIGINAL_CONNECT = socket.socket.connect
_ORIGINAL_CONNECT_EX = socket.socket.connect_ex


def _is_loopback(address: Any) -> bool:
    if not isinstance(address, tuple) or not address:
        # Unix-domain / fd-style addresses we leave alone.
        return True
    host = address[0]
    if not isinstance(host, str):
        return True
    return any(host == prefix or host.startswith(prefix) for prefix in _LOOPBACK_PREFIXES)


class _NetworkBlockedError(RuntimeError):
    """Raised when test code tries to open a real outbound socket."""


def _guarded_connect(self, address, *args, **kwargs):  # noqa: ANN001
    if _is_loopback(address):
        return _ORIGINAL_CONNECT(self, address, *args, **kwargs)
    raise _NetworkBlockedError(
        "Real outbound network call blocked in tests "
        f"(target={address!r}). "
        "Mock the HTTP client / forum API instead. "
        f"If you genuinely need a live socket, request the "
        f"'allow_real_network' fixture explicitly. "
        f"Reminder: tests must never reach {_BLOCKED_HOSTS_HINT}."
    )


def _guarded_connect_ex(self, address, *args, **kwargs):  # noqa: ANN001
    if _is_loopback(address):
        return _ORIGINAL_CONNECT_EX(self, address, *args, **kwargs)
    raise _NetworkBlockedError(
        f"Real outbound connect_ex blocked in tests (target={address!r})."
    )


@pytest.fixture(autouse=True)
def _block_outbound_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Block outbound TCP connects to non-loopback hosts."""
    monkeypatch.setattr(socket.socket, "connect", _guarded_connect, raising=True)
    monkeypatch.setattr(socket.socket, "connect_ex", _guarded_connect_ex, raising=True)


@pytest.fixture
def allow_real_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Opt back into real socket connections for the current test."""
    monkeypatch.setattr(socket.socket, "connect", _ORIGINAL_CONNECT, raising=False)
    monkeypatch.setattr(socket.socket, "connect_ex", _ORIGINAL_CONNECT_EX, raising=False)


@pytest.fixture(autouse=True)
def _force_dry_run_ai_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    """Belt-and-suspenders: force AI reply mode to dry_run during tests so any
    accidental publish path returns the dry_run branch, not the live one.

    Tests that explicitly exercise the live branch should override
    ``settings.ai_reply.mode`` themselves inside their own setup.
    """
    monkeypatch.setenv("AI_REPLY_MODE", "dry_run")
