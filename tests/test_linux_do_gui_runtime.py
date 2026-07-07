from __future__ import annotations

import asyncio

import linux_do_gui_runtime


def _sanitize_browser_proxy():
    helper = getattr(linux_do_gui_runtime, "sanitize_browser_proxy", None)
    assert callable(helper), "sanitize_browser_proxy helper is missing"
    return helper


def _run_coroutine_blocking():
    helper = getattr(linux_do_gui_runtime, "run_coroutine_blocking", None)
    assert callable(helper), "run_coroutine_blocking helper is missing"
    return helper


def test_sanitize_browser_proxy_disables_unreachable_loopback_proxy():
    calls = []

    def fake_connect(host: str, port: int, timeout: float) -> bool:
        calls.append((host, port, timeout))
        return False

    proxy, warning = _sanitize_browser_proxy()(
        "127.0.0.1:7897",
        connect_check=fake_connect,
    )

    assert proxy == ""
    assert "127.0.0.1:7897" in warning
    assert "已临时禁用代理" in warning
    assert calls == [("127.0.0.1", 7897, 0.25)]


def test_sanitize_browser_proxy_keeps_reachable_loopback_proxy():
    proxy, warning = _sanitize_browser_proxy()(
        "127.0.0.1:7890",
        connect_check=lambda _host, _port, _timeout: True,
    )

    assert proxy == "127.0.0.1:7890"
    assert warning is None


def test_sanitize_browser_proxy_does_not_probe_remote_proxy():
    calls = []

    proxy, warning = _sanitize_browser_proxy()(
        "proxy.example.test:8080",
        connect_check=lambda host, port, timeout: calls.append((host, port, timeout)) or False,
    )

    assert proxy == "proxy.example.test:8080"
    assert warning is None
    assert calls == []


def test_run_coroutine_blocking_works_when_caller_loop_is_running():
    async def outer():
        return _run_coroutine_blocking()(asyncio.sleep(0, result="ok"), timeout=1)

    assert asyncio.run(outer()) == "ok"
