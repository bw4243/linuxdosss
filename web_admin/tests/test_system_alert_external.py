"""A2: system alert delivery — in-app broadcast + external Notifier fan-out.

External channels are always fakes here; nothing is really sent.
"""

from __future__ import annotations

import threading

from watch_runtime.system_alerts import SystemAlertEvent
from web_admin.app import _system_alert_message
from web_admin.services.notifier_service import NotifierService
from web_admin.services.settings import REGISTRY

_WAIT_SECONDS = 5.0


class _FakeMessages:
    def __init__(self) -> None:
        self.broadcasts = []

    def create_broadcast_messages(self, *, title, body, category, link):
        self.broadcasts.append(
            {"title": title, "body": body, "category": category, "link": link}
        )
        return {"admin": {"title": title, "body": body}}


class _FakeSSE:
    def __init__(self) -> None:
        self.published = []

    def publish(self, username, data):
        self.published.append((username, data))


class _FakeNotifierService:
    def __init__(self, *, raise_on_send: bool = False) -> None:
        self.calls = []
        self.called = threading.Event()
        self._raise = raise_on_send

    def send_system_alert(self, *, title, body):
        self.calls.append({"title": title, "body": body})
        self.called.set()
        if self._raise:
            raise RuntimeError("transport down")


def _event(*, notify_external: bool) -> SystemAlertEvent:
    return SystemAlertEvent(
        component="watch",
        key="stall",
        status="error",
        category="stalled",
        detail="no successful watch scan since 2026-07-16",
        consecutive_failures=1,
        notify_external=notify_external,
    )


def test_hook_delivers_in_app_and_external_for_external_events():
    messages = _FakeMessages()
    sse = _FakeSSE()
    notifier = _FakeNotifierService()

    _system_alert_message(messages, sse, _event(notify_external=True), notifier_service=notifier)

    assert len(messages.broadcasts) == 1
    assert messages.broadcasts[0]["category"] == "system"
    assert sse.published and sse.published[0][0] == "admin"
    assert notifier.called.wait(_WAIT_SECONDS)
    assert notifier.calls[0]["title"] == _event(notify_external=True).title


def test_hook_keeps_source_alerts_in_app_only():
    messages = _FakeMessages()
    sse = _FakeSSE()
    notifier = _FakeNotifierService()

    _system_alert_message(messages, sse, _event(notify_external=False), notifier_service=notifier)

    assert len(messages.broadcasts) == 1
    assert not notifier.called.wait(0.2)
    assert notifier.calls == []


def test_hook_without_notifier_service_still_delivers_in_app():
    messages = _FakeMessages()
    sse = _FakeSSE()

    _system_alert_message(messages, sse, _event(notify_external=True))

    assert len(messages.broadcasts) == 1


def test_external_send_failure_does_not_break_in_app_delivery():
    messages = _FakeMessages()
    sse = _FakeSSE()
    notifier = _FakeNotifierService(raise_on_send=True)

    _system_alert_message(messages, sse, _event(notify_external=True), notifier_service=notifier)

    assert len(messages.broadcasts) == 1
    assert notifier.called.wait(_WAIT_SECONDS)


# --- NotifierService.send_system_alert (fake channels only) ----------------


class _FakeChannel:
    def __init__(self, name: str, *, available: bool = True, fail: bool = False) -> None:
        self.name = name
        self._available = available
        self._fail = fail
        self.payloads = []

    def is_available(self) -> bool:
        return self._available

    def send(self, payload) -> None:
        if self._fail:
            raise RuntimeError("send failed")
        self.payloads.append(payload)


class _FakePushLog:
    def __init__(self) -> None:
        self.records = []

    def record(self, **kw) -> None:
        self.records.append(kw)


def _service() -> tuple[NotifierService, _FakePushLog]:
    push_log = _FakePushLog()
    # settings service is never touched when channels are injected.
    return NotifierService(object(), push_log), push_log


def test_send_system_alert_uses_available_channels_and_records_push_log():
    service, push_log = _service()
    ok = _FakeChannel("webhook")
    off = _FakeChannel("email", available=False)

    result = service.send_system_alert(
        title="Watch degraded: stall", body="detail", channels=[ok, off]
    )

    assert result.delivered_count == 1
    assert len(ok.payloads) == 1
    assert ok.payloads[0].title == "Watch degraded: stall"
    assert off.payloads == []
    assert push_log.records[0]["channel"] == "webhook"
    assert push_log.records[0]["status"] == "delivered"


def test_send_system_alert_with_no_available_channels_is_a_noop():
    service, push_log = _service()

    result = service.send_system_alert(
        title="t", body="b", channels=[_FakeChannel("email", available=False)]
    )

    assert result.attempted_count == 0
    assert push_log.records == []


def test_send_system_alert_channel_failure_is_reported_not_raised():
    service, push_log = _service()

    result = service.send_system_alert(
        title="t", body="b", channels=[_FakeChannel("webhook", fail=True)]
    )

    assert result.delivered_count == 0
    assert result.attempted_count == 1
    assert push_log.records[0]["status"] == "failed"


# --- settings registry -----------------------------------------------------


def test_watch_stall_alert_minutes_registered():
    descriptor = REGISTRY["WATCH_STALL_ALERT_MINUTES"]
    assert descriptor.value_type == "int"
    assert descriptor.default == 60
    assert descriptor.env_key == "WATCH_STALL_ALERT_MINUTES"
    assert "0" in descriptor.description  # 0 = disable semantics documented
