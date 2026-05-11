"""Tests for extra notify channels (Telegram, Discord, Bark) and per-rule routing."""

from __future__ import annotations

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from content_watch.notifier import (
    BarkChannel,
    DiscordChannel,
    Notifier,
    NotifierTransportError,
    NotifyPayload,
    TelegramChannel,
    WebhookChannel,
)


def _payload(**kwargs) -> NotifyPayload:
    defaults = {"title": "Test Title", "body": "Test Body", "url": "https://example.com"}
    defaults.update(kwargs)
    return NotifyPayload(**defaults)


# ---------------------------------------------------------------------------
# TelegramChannel
# ---------------------------------------------------------------------------


class TestTelegramChannel(unittest.TestCase):
    def test_is_available_true(self):
        ch = TelegramChannel(bot_token="tok", chat_id="123")
        self.assertTrue(ch.is_available())

    def test_is_available_false_missing_token(self):
        ch = TelegramChannel(bot_token="", chat_id="123")
        self.assertFalse(ch.is_available())

    def test_is_available_false_missing_chat(self):
        ch = TelegramChannel(bot_token="tok", chat_id="")
        self.assertFalse(ch.is_available())

    @patch("urllib.request.urlopen")
    def test_send_posts_correctly(self, mock_urlopen):
        resp = MagicMock()
        resp.status = 200
        resp.__enter__ = lambda s: s
        resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = resp

        ch = TelegramChannel(bot_token="BOT", chat_id="CHAT")
        ch.send(_payload())

        mock_urlopen.assert_called_once()
        req = mock_urlopen.call_args[0][0]
        self.assertIn("/botBOT/sendMessage", req.full_url)

    @patch("urllib.request.urlopen")
    def test_send_raises_on_http_error(self, mock_urlopen):
        resp = MagicMock()
        resp.status = 403
        resp.__enter__ = lambda s: s
        resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = resp

        ch = TelegramChannel(bot_token="BOT", chat_id="CHAT")
        with self.assertRaises(NotifierTransportError):
            ch.send(_payload())


# ---------------------------------------------------------------------------
# DiscordChannel
# ---------------------------------------------------------------------------


class TestDiscordChannel(unittest.TestCase):
    def test_is_available_true(self):
        ch = DiscordChannel(webhook_url="https://discord.com/api/webhooks/x/y")
        self.assertTrue(ch.is_available())

    def test_is_available_false(self):
        ch = DiscordChannel(webhook_url="")
        self.assertFalse(ch.is_available())

    @patch("urllib.request.urlopen")
    def test_send_posts_correctly(self, mock_urlopen):
        resp = MagicMock()
        resp.status = 204
        resp.__enter__ = lambda s: s
        resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = resp

        ch = DiscordChannel(webhook_url="https://discord.com/api/webhooks/x/y")
        ch.send(_payload())

        mock_urlopen.assert_called_once()
        req = mock_urlopen.call_args[0][0]
        self.assertEqual(req.full_url, "https://discord.com/api/webhooks/x/y")


# ---------------------------------------------------------------------------
# BarkChannel
# ---------------------------------------------------------------------------


class TestBarkChannel(unittest.TestCase):
    def test_is_available_true(self):
        ch = BarkChannel(server_url="https://bark.example.com", device_key="KEY")
        self.assertTrue(ch.is_available())

    def test_is_available_false_missing_server(self):
        ch = BarkChannel(server_url="", device_key="KEY")
        self.assertFalse(ch.is_available())

    def test_is_available_false_missing_key(self):
        ch = BarkChannel(server_url="https://bark.example.com", device_key="")
        self.assertFalse(ch.is_available())

    @patch("urllib.request.urlopen")
    def test_send_constructs_url(self, mock_urlopen):
        resp = MagicMock()
        resp.status = 200
        resp.__enter__ = lambda s: s
        resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = resp

        ch = BarkChannel(server_url="https://bark.example.com", device_key="DEVKEY")
        ch.send(_payload())

        mock_urlopen.assert_called_once()
        req = mock_urlopen.call_args[0][0]
        self.assertIn("bark.example.com/DEVKEY/", req.full_url)


# ---------------------------------------------------------------------------
# Per-rule channel routing
# ---------------------------------------------------------------------------


class TestPerRuleRouting(unittest.TestCase):
    """Test that Notifier.notify respects channel_filter."""

    def _make_channel(self, name: str):
        ch = MagicMock()
        ch.name = name
        ch.is_available.return_value = True
        return ch

    def test_channel_filter_restricts_channels(self):
        ch_a = self._make_channel("telegram")
        ch_b = self._make_channel("discord")
        ch_c = self._make_channel("webhook")
        notifier = Notifier([ch_a, ch_b, ch_c], max_attempts=1, sleep=lambda _: None)

        result = notifier.notify(_payload(), channel_filter={"telegram"})

        ch_a.send.assert_called_once()
        ch_b.send.assert_not_called()
        ch_c.send.assert_not_called()
        self.assertEqual(result.delivered_count, 1)

    def test_empty_filter_sends_to_all(self):
        ch_a = self._make_channel("telegram")
        ch_b = self._make_channel("discord")
        notifier = Notifier([ch_a, ch_b], max_attempts=1, sleep=lambda _: None)

        result = notifier.notify(_payload(), channel_filter=None)

        ch_a.send.assert_called_once()
        ch_b.send.assert_called_once()
        self.assertEqual(result.delivered_count, 2)

    def test_empty_notify_channels_means_all(self):
        """Empty notify_channels on a rule means send to all channels."""
        ch_a = self._make_channel("telegram")
        ch_b = self._make_channel("discord")
        notifier = Notifier([ch_a, ch_b], max_attempts=1, sleep=lambda _: None)

        # Simulating what dispatch_one does: empty tuple → None filter
        notify_channels: tuple = ()
        channel_filter = set(notify_channels) if notify_channels else None
        result = notifier.notify(_payload(), channel_filter=channel_filter)

        ch_a.send.assert_called_once()
        ch_b.send.assert_called_once()
        self.assertEqual(result.delivered_count, 2)


if __name__ == "__main__":
    unittest.main()
