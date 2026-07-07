"""Tests for ``content_watch.notifier`` (P2-3).

Covers DoD ≥3 unit tests; we ship more so the contract is locked:

- payload renderers include title / source / score / reasons / url
- WebhookChannel availability + transport invocation + status >=400 → error
- WecomAppChannel availability gating + transport injection
- EmailChannel availability gating + transport invocation
- Notifier retries failing transports with exponential backoff
- Notifier short-circuits unavailable channels (no attempts counted)
- ChannelOutcome / NotifyResult aggregate channel results faithfully
- ``build_channels_from_settings`` picks the right webhook vs wecom_app branch
"""

from __future__ import annotations

import os
import sys
import unittest
from dataclasses import replace
from typing import Any, Dict, List, Tuple
from unittest.mock import Mock, patch

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from ai_comment_core.settings import PublisherSettings  # noqa: E402

from content_watch.notifier import (  # noqa: E402
    ChannelOutcome,
    EmailChannel,
    HitSummary,
    Notifier,
    NotifierTransportError,
    NotifyChannel,
    NotifyPayload,
    NotifyResult,
    WebhookChannel,
    WecomAppChannel,
    _default_wecom_app_transport,
    build_channels_from_settings,
    render_batch_payload,
    render_instant_payload,
)


# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------


class _RecordingTransport:
    """Webhook/wecom transport stub: returns a configurable status, records calls."""

    def __init__(self, status: int = 200, raise_after: int = -1) -> None:
        self._status = status
        self._raise_after = raise_after  # -1 disables; otherwise raise on the Nth call (1-indexed)
        self.calls: List[Tuple[str, Dict[str, Any], Dict[str, str]]] = []

    def __call__(
        self, url: str, body: Dict[str, Any], headers: Dict[str, str]
    ) -> int:
        self.calls.append((url, body, headers))
        if self._raise_after != -1 and len(self.calls) >= self._raise_after:
            raise RuntimeError("simulated network error")
        return self._status


class _AlwaysFailingChannel(NotifyChannel):
    name = "fail"

    def __init__(self) -> None:
        self.attempt_count = 0

    def is_available(self) -> bool:
        return True

    def send(self, payload: NotifyPayload) -> None:
        self.attempt_count += 1
        raise NotifierTransportError(f"forced fail #{self.attempt_count}")


class _SucceedAfterChannel(NotifyChannel):
    """Fails until ``succeed_on`` (1-indexed attempt), then delivers."""

    name = "flaky"

    def __init__(self, succeed_on: int) -> None:
        self._succeed_on = succeed_on
        self.attempt_count = 0

    def is_available(self) -> bool:
        return True

    def send(self, payload: NotifyPayload) -> None:
        self.attempt_count += 1
        if self.attempt_count < self._succeed_on:
            raise NotifierTransportError(f"flaky attempt {self.attempt_count}")


class _UnavailableChannel(NotifyChannel):
    name = "skipped"

    def is_available(self) -> bool:
        return False

    def send(self, payload: NotifyPayload) -> None:  # pragma: no cover
        raise AssertionError("send should not be called on unavailable channel")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_publisher(**overrides) -> PublisherSettings:
    base = dict(
        wechat_webhook=None,
        notify_channel="webhook",
        wecom_corp_id=None,
        wecom_corp_secret=None,
        wecom_agent_id=None,
        wecom_to_user=None,
        wecom_to_party=None,
        wecom_to_tag=None,
        wecom_message_type="markdown",
        email_enabled=False,
        smtp_host=None,
        smtp_port=587,
        smtp_username=None,
        smtp_password=None,
        smtp_use_tls=True,
        smtp_use_ssl=False,
        email_from_address=None,
        email_from_name="watch",
        enable_summary_notification=False,
        notification_thumbnail_url=None,
        web_ui_domain="localhost",
        web_ui_port=8080,
    )
    base.update(overrides)
    return PublisherSettings(**base)


def _hit(title: str = "RCE 0day", score: float = 9.5) -> HitSummary:
    return HitSummary(
        title=title,
        url="https://forum.example/t/123",
        source_key="latest",
        score=score,
        reasons=("title:RCE", "body:exploit", "weight:2.0"),
    )


# ---------------------------------------------------------------------------
# Renderer tests
# ---------------------------------------------------------------------------


class TestRenderInstantPayload(unittest.TestCase):
    def test_payload_contains_title_url_source_score_reasons(self) -> None:
        payload = render_instant_payload(_hit())
        self.assertIn("RCE 0day", payload.body)
        self.assertIn("https://forum.example/t/123", payload.body)
        self.assertIn("latest", payload.body)
        self.assertIn("9.50", payload.body)
        for reason in ("title:RCE", "body:exploit", "weight:2.0"):
            self.assertIn(reason, payload.body)
        self.assertFalse(payload.is_batch)

    def test_payload_handles_no_reasons(self) -> None:
        payload = render_instant_payload(
            HitSummary(title="t", url="u", source_key="s", score=1.0, reasons=())
        )
        self.assertIn("(无说明)", payload.body)


class TestRenderBatchPayload(unittest.TestCase):
    def test_summary_lists_all_hits(self) -> None:
        hits = [_hit(title=f"hit-{i}", score=float(i)) for i in (1, 2, 3)]
        payload = render_batch_payload(hits)
        self.assertTrue(payload.is_batch)
        self.assertIn("命中 3 条", payload.body)
        for i in (1, 2, 3):
            self.assertIn(f"hit-{i}", payload.body)

    def test_empty_hits_rejected(self) -> None:
        with self.assertRaises(ValueError):
            render_batch_payload([])


# ---------------------------------------------------------------------------
# Channel tests
# ---------------------------------------------------------------------------


class TestWebhookChannel(unittest.TestCase):
    def test_unavailable_when_url_missing(self) -> None:
        ch = WebhookChannel(url=None)
        self.assertFalse(ch.is_available())

    def test_send_invokes_transport_and_returns_on_2xx(self) -> None:
        transport = _RecordingTransport(status=200)
        ch = WebhookChannel(url="https://wh.example/x", transport=transport)
        payload = render_instant_payload(_hit())
        ch.send(payload)  # no raise == success
        self.assertEqual(len(transport.calls), 1)
        url, body, headers = transport.calls[0]
        self.assertEqual(url, "https://wh.example/x")
        self.assertEqual(body["msgtype"], "markdown")
        self.assertIn("RCE 0day", body["markdown"]["content"])
        self.assertEqual(headers["Content-Type"], "application/json")

    def test_4xx_raises_transport_error(self) -> None:
        transport = _RecordingTransport(status=403)
        ch = WebhookChannel(url="https://wh.example/x", transport=transport)
        with self.assertRaises(NotifierTransportError):
            ch.send(render_instant_payload(_hit()))

    def test_text_message_type(self) -> None:
        transport = _RecordingTransport(status=200)
        ch = WebhookChannel(
            url="https://wh.example/x", transport=transport, message_type="text"
        )
        ch.send(render_instant_payload(_hit()))
        body = transport.calls[0][1]
        self.assertEqual(body["msgtype"], "text")
        self.assertIn("RCE 0day", body["text"]["content"])


class TestWecomAppChannel(unittest.TestCase):
    def test_unavailable_without_required_fields(self) -> None:
        ch = WecomAppChannel(
            corp_id=None, corp_secret=None, agent_id=None, to_user="u",
        )
        self.assertFalse(ch.is_available())

    def test_unavailable_without_recipient(self) -> None:
        ch = WecomAppChannel(
            corp_id="c", corp_secret="s", agent_id=1,
        )
        self.assertFalse(ch.is_available())

    def test_send_invokes_transport(self) -> None:
        transport = _RecordingTransport(status=200)
        ch = WecomAppChannel(
            corp_id="c", corp_secret="s", agent_id=42, to_user="user-a",
            transport=transport,
        )
        ch.send(render_instant_payload(_hit()))
        self.assertEqual(len(transport.calls), 1)
        body = transport.calls[0][1]
        self.assertEqual(body["agentid"], 42)
        self.assertEqual(body["touser"], "user-a")
        self.assertEqual(body["msgtype"], "markdown")

    def test_send_without_transport_raises(self) -> None:
        ch = WecomAppChannel(
            corp_id="c", corp_secret="s", agent_id=42, to_user="user-a",
        )
        with self.assertRaises(NotifierTransportError):
            ch.send(render_instant_payload(_hit()))


class TestEmailChannel(unittest.TestCase):
    def test_unavailable_when_disabled(self) -> None:
        ch = EmailChannel(
            enabled=False, host="smtp", port=25, username=None, password=None,
            use_tls=False, use_ssl=False, from_address="x@y", from_name="w",
            to_addrs=("to@y",),
        )
        self.assertFalse(ch.is_available())

    def test_unavailable_without_recipients(self) -> None:
        ch = EmailChannel(
            enabled=True, host="smtp", port=25, username=None, password=None,
            use_tls=False, use_ssl=False, from_address="x@y", from_name="w",
            to_addrs=(),
        )
        self.assertFalse(ch.is_available())

    def test_send_invokes_transport(self) -> None:
        recorded: List[Dict[str, Any]] = []

        def transport(envelope: Dict[str, Any]) -> None:
            recorded.append(envelope)

        ch = EmailChannel(
            enabled=True, host="smtp", port=25, username="u", password="p",
            use_tls=True, use_ssl=False, from_address="from@y", from_name="watch",
            to_addrs=("to@y",), transport=transport,
        )
        payload = render_instant_payload(_hit())
        ch.send(payload)
        self.assertEqual(len(recorded), 1)
        env = recorded[0]
        self.assertEqual(env["subject"], payload.title)
        self.assertEqual(env["to_addrs"], "to@y")
        self.assertIn("watch", env["from_addr"])
        self.assertIn("RCE 0day", env["body"])

    def test_transport_raising_propagates_as_transport_error(self) -> None:
        def bad_transport(envelope: Dict[str, Any]) -> None:
            raise OSError("smtp dead")

        ch = EmailChannel(
            enabled=True, host="smtp", port=25, username=None, password=None,
            use_tls=False, use_ssl=False, from_address="x@y", from_name="w",
            to_addrs=("to@y",), transport=bad_transport,
        )
        with self.assertRaises(NotifierTransportError):
            ch.send(render_instant_payload(_hit()))


# ---------------------------------------------------------------------------
# Orchestrator tests
# ---------------------------------------------------------------------------


class TestNotifierRetries(unittest.TestCase):
    def test_succeeds_on_first_attempt(self) -> None:
        ch = _SucceedAfterChannel(succeed_on=1)
        notifier = Notifier([ch], max_attempts=3, sleep=lambda _s: None)
        result = notifier.notify(render_instant_payload(_hit()))
        self.assertTrue(result.all_delivered)
        self.assertEqual(result.outcomes[0].attempts, 1)

    def test_retries_until_success(self) -> None:
        ch = _SucceedAfterChannel(succeed_on=3)
        sleep_calls: List[float] = []
        notifier = Notifier(
            [ch], max_attempts=3, base_backoff_seconds=0.5,
            sleep=sleep_calls.append,
        )
        result = notifier.notify(render_instant_payload(_hit()))
        self.assertTrue(result.all_delivered)
        self.assertEqual(result.outcomes[0].attempts, 3)
        # Two backoffs: 0.5 * 2^0, 0.5 * 2^1
        self.assertEqual(sleep_calls, [0.5, 1.0])

    def test_gives_up_after_max_attempts(self) -> None:
        ch = _AlwaysFailingChannel()
        notifier = Notifier([ch], max_attempts=2, sleep=lambda _s: None)
        result = notifier.notify(render_instant_payload(_hit()))
        self.assertFalse(result.all_delivered)
        self.assertEqual(result.outcomes[0].delivered, False)
        self.assertEqual(result.outcomes[0].attempts, 2)
        self.assertIsNotNone(result.outcomes[0].error)

    def test_unavailable_channel_skipped_with_zero_attempts(self) -> None:
        skipped = _UnavailableChannel()
        ok = _SucceedAfterChannel(succeed_on=1)
        notifier = Notifier([skipped, ok], max_attempts=2, sleep=lambda _s: None)
        result = notifier.notify(render_instant_payload(_hit()))
        outcomes = {o.name: o for o in result.outcomes}
        self.assertEqual(outcomes["skipped"].attempts, 0)
        self.assertFalse(outcomes["skipped"].delivered)
        self.assertTrue(outcomes["flaky"].delivered)
        # delivered_count counts only the channel that actually pushed.
        self.assertEqual(result.delivered_count, 1)

    def test_one_failing_one_succeeding_isolated(self) -> None:
        bad = _AlwaysFailingChannel()
        good = _SucceedAfterChannel(succeed_on=1)
        notifier = Notifier([bad, good], max_attempts=2, sleep=lambda _s: None)
        result = notifier.notify(render_instant_payload(_hit()))
        outcomes = {o.name: o for o in result.outcomes}
        self.assertFalse(outcomes["fail"].delivered)
        self.assertTrue(outcomes["flaky"].delivered)
        self.assertEqual(result.delivered_count, 1)
        self.assertEqual(result.attempted_count, 2)

    def test_max_attempts_validation(self) -> None:
        with self.assertRaises(ValueError):
            Notifier([], max_attempts=0)


# ---------------------------------------------------------------------------
# Settings glue
# ---------------------------------------------------------------------------


class TestBuildChannelsFromSettings(unittest.TestCase):
    def test_webhook_channel_when_notify_channel_is_webhook(self) -> None:
        settings = _make_publisher(
            wechat_webhook="https://wh.example/x",
            notify_channel="webhook",
        )
        channels = build_channels_from_settings(settings)
        names = [c.name for c in channels]
        self.assertEqual(names, ["webhook", "email"])
        self.assertTrue(channels[0].is_available())
        self.assertFalse(channels[1].is_available())  # email disabled

    def test_wecom_app_channel_when_selected(self) -> None:
        settings = _make_publisher(
            notify_channel="wecom_app",
            wecom_corp_id="corp",
            wecom_corp_secret="secret",
            wecom_agent_id=42,
            wecom_to_user="user-a",
        )
        # Inject a stub transport so the wecom channel reports available.
        transport = _RecordingTransport(status=200)
        channels = build_channels_from_settings(
            settings, wecom_transport=transport,
        )
        names = [c.name for c in channels]
        self.assertEqual(names, ["wecom_app", "email"])
        self.assertTrue(channels[0].is_available())

    def test_wecom_app_channel_uses_default_transport_when_selected(self) -> None:
        settings = _make_publisher(
            notify_channel="wecom_app",
            wecom_corp_id="corp",
            wecom_corp_secret="secret",
            wecom_agent_id=42,
            wecom_to_user="user-a",
        )
        token_response = Mock(status_code=200)
        token_response.json.return_value = {
            "errcode": 0,
            "errmsg": "ok",
            "access_token": "token-123",
        }
        send_response = Mock(status_code=200)
        send_response.json.return_value = {"errcode": 0, "errmsg": "ok"}

        with patch("requests.get", return_value=token_response) as mock_get, patch(
            "requests.post", return_value=send_response
        ) as mock_post:
            channels = build_channels_from_settings(settings)
            wecom = channels[0]
            self.assertTrue(wecom.is_available())
            wecom.send(render_instant_payload(_hit()))

        mock_get.assert_called_once()
        mock_post.assert_called_once()
        self.assertIn(
            "access_token=token-123",
            mock_post.call_args.args[0],
        )

    def test_wecom_app_default_transport_rejects_business_error(self) -> None:
        response = Mock(status_code=200)
        response.json.return_value = {"errcode": 81013, "errmsg": "userid invalid"}

        with patch("requests.post", return_value=response), self.assertRaisesRegex(
            NotifierTransportError,
            "wecom_app send error 81013: userid invalid",
        ):
            _default_wecom_app_transport(
                "https://qyapi.weixin.qq.com/cgi-bin/message/send",
                {"msgtype": "text"},
                {"Content-Type": "application/json"},
            )

    def test_wecom_app_default_transport_rejects_non_object_response(self) -> None:
        response = Mock(status_code=200)
        response.json.return_value = ["not", "an", "object"]

        with patch("requests.post", return_value=response), self.assertRaisesRegex(
            NotifierTransportError,
            "wecom_app send response is not an object",
        ):
            _default_wecom_app_transport(
                "https://qyapi.weixin.qq.com/cgi-bin/message/send",
                {"msgtype": "text"},
                {"Content-Type": "application/json"},
            )

    def test_wecom_app_default_transport_rejects_invalid_errcode(self) -> None:
        response = Mock(status_code=200)
        response.json.return_value = {"errcode": "not-a-number", "errmsg": "bad"}

        with patch("requests.post", return_value=response), self.assertRaisesRegex(
            NotifierTransportError,
            "wecom_app send response invalid errcode: 'not-a-number'",
        ):
            _default_wecom_app_transport(
                "https://qyapi.weixin.qq.com/cgi-bin/message/send",
                {"msgtype": "text"},
                {"Content-Type": "application/json"},
            )

    def test_email_channel_uses_provided_to_addrs(self) -> None:
        settings = _make_publisher(
            email_enabled=True,
            smtp_host="smtp.example",
            smtp_port=587,
            email_from_address="from@example",
        )
        channels = build_channels_from_settings(
            settings,
            email_to_addrs=("to@example",),
            email_transport=lambda env: None,
        )
        email = next(c for c in channels if c.name == "email")
        self.assertTrue(email.is_available())


if __name__ == "__main__":
    unittest.main()
