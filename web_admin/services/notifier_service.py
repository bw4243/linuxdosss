"""Channel manager for /admin/notifier endpoints.

Builds :class:`content_watch.notifier.Notifier` channels from the
current settings snapshot. Exposes channel metadata + a synchronous
``test`` method that builds a fixed payload and dispatches it through
a single channel without touching the watch pipeline.

Mask policy:
* ``WECHAT_WEBHOOK``  — show last 12 chars of URL prefixed with ``***``.
* ``WECOM_CORP_SECRET`` / ``SMTP_PASSWORD`` — ``****<last4>``.
* All others — passthrough (config user can read them).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from content_watch.notifier import (
    EmailChannel,
    HitSummary,
    NotifyPayload,
    Notifier,
    NotifyResult,
    WebhookChannel,
    WecomAppChannel,
    _build_wecom_app_transport,
    render_instant_payload,
)

from .push_log import PushLog
from .settings import SettingsService, mask_value

logger = logging.getLogger(__name__)


_CHANNEL_NAMES = ("webhook", "wecom_app", "email")


@dataclass(frozen=True)
class ChannelStatus:
    name: str
    enabled: bool
    available: bool
    config_summary: Dict[str, Any]


class NotifierService:
    """Reads settings + emits Notifier instances on demand."""

    def __init__(self, settings: SettingsService, push_log: PushLog) -> None:
        self._settings = settings
        self._push_log = push_log

    # ----- introspection -----------------------------------------------

    def status(self) -> List[ChannelStatus]:
        return [self._status_for(name) for name in _CHANNEL_NAMES]

    def _status_for(self, name: str) -> ChannelStatus:
        if name == "webhook":
            webhook = self._settings.get("WECHAT_WEBHOOK")
            notify_channel = self._settings.get("NOTIFY_CHANNEL")
            return ChannelStatus(
                name=name,
                enabled=bool(webhook) and notify_channel == "webhook",
                available=bool(webhook),
                config_summary={
                    "url": _mask_url(webhook),
                    "message_type": self._settings.get("WECOM_MESSAGE_TYPE"),
                },
            )
        if name == "wecom_app":
            corp_id = self._settings.get("WECOM_CORP_ID")
            corp_secret = self._settings.get("WECOM_CORP_SECRET")
            agent_id = self._settings.get("WECOM_AGENT_ID")
            recipients = (
                self._settings.get("WECOM_TO_USER")
                or self._settings.get("WECOM_TO_PARTY")
                or self._settings.get("WECOM_TO_TAG")
            )
            available = bool(corp_id and corp_secret and agent_id and recipients)
            notify_channel = self._settings.get("NOTIFY_CHANNEL")
            return ChannelStatus(
                name=name,
                enabled=available and notify_channel == "wecom_app",
                available=available,
                config_summary={
                    "corp_id": mask_value(corp_id) if corp_id else "",
                    "agent_id": agent_id,
                    "to_user": self._settings.get("WECOM_TO_USER"),
                    "to_party": self._settings.get("WECOM_TO_PARTY"),
                    "to_tag": self._settings.get("WECOM_TO_TAG"),
                    "message_type": self._settings.get("WECOM_MESSAGE_TYPE"),
                },
            )
        if name == "email":
            enabled = bool(self._settings.get("EMAIL_ENABLED"))
            host = self._settings.get("SMTP_HOST")
            from_addr = self._settings.get("EMAIL_FROM_ADDRESS")
            available = enabled and bool(host) and bool(from_addr)
            return ChannelStatus(
                name=name,
                enabled=enabled,
                available=available,
                config_summary={
                    "host": host,
                    "port": self._settings.get("SMTP_PORT"),
                    "username": self._settings.get("SMTP_USERNAME"),
                    "use_tls": self._settings.get("SMTP_USE_TLS"),
                    "use_ssl": self._settings.get("SMTP_USE_SSL"),
                    "from_address": from_addr,
                    "from_name": self._settings.get("EMAIL_FROM_NAME"),
                },
            )
        raise ValueError(f"unknown channel: {name!r}")

    # ----- construction -----------------------------------------------

    def build_channel(
        self,
        name: str,
        *,
        webhook_transport: Optional[Callable] = None,
        wecom_transport: Optional[Callable] = None,
        email_transport: Optional[Callable] = None,
    ):
        """Return a configured channel instance for ``name``.

        Transport overrides exist so tests can inject in-memory stubs.
        """
        if name == "webhook":
            return WebhookChannel(
                url=self._settings.get("WECHAT_WEBHOOK"),
                transport=webhook_transport,
                message_type=self._settings.get("WECOM_MESSAGE_TYPE"),
            )
        if name == "wecom_app":
            corp_id = self._settings.get("WECOM_CORP_ID")
            corp_secret = self._settings.get("WECOM_CORP_SECRET")
            transport = wecom_transport
            if transport is None and corp_id and corp_secret:
                transport = _build_wecom_app_transport(corp_id, corp_secret)
            return WecomAppChannel(
                corp_id=corp_id,
                corp_secret=corp_secret,
                agent_id=self._settings.get("WECOM_AGENT_ID") or None,
                to_user=self._settings.get("WECOM_TO_USER"),
                to_party=self._settings.get("WECOM_TO_PARTY"),
                to_tag=self._settings.get("WECOM_TO_TAG"),
                message_type=self._settings.get("WECOM_MESSAGE_TYPE"),
                transport=transport,
            )
        if name == "email":
            return EmailChannel(
                enabled=bool(self._settings.get("EMAIL_ENABLED")),
                host=self._settings.get("SMTP_HOST"),
                port=int(self._settings.get("SMTP_PORT")),
                username=self._settings.get("SMTP_USERNAME"),
                password=self._settings.get("SMTP_PASSWORD"),
                use_tls=bool(self._settings.get("SMTP_USE_TLS")),
                use_ssl=bool(self._settings.get("SMTP_USE_SSL")),
                from_address=self._settings.get("EMAIL_FROM_ADDRESS"),
                from_name=self._settings.get("EMAIL_FROM_NAME"),
                to_addrs=(),  # admin test push has no recipients today; left empty
                transport=email_transport,
            )
        raise ValueError(f"unknown channel: {name!r}")

    # ----- system alerts ----------------------------------------------

    def send_system_alert(
        self,
        *,
        title: str,
        body: str,
        channels: Optional[List[Any]] = None,
    ) -> NotifyResult:
        """Send a system-level alert through configured external channels.

        Used by the watch stall / session guard alert path (events with
        ``notify_external=True``). Channels are rebuilt from the current
        settings snapshot on every call so credential updates apply
        without restart; unavailable channels are skipped. Failures are
        reflected in the returned :class:`NotifyResult` and recorded in
        the push log — this method never raises for delivery errors.

        ``channels`` exists so tests can inject fakes and never send
        real notifications.
        """
        if channels is None:
            from content_watch.notifier import build_channels_from_settings

            from .runtime_settings import build_runtime_settings

            publisher = build_runtime_settings(self._settings).publisher
            channels = build_channels_from_settings(publisher)
        available = [c for c in channels if c.is_available()]
        if not available:
            logger.debug(
                "system alert %r: no external channels configured; in-app only",
                title,
            )
            return NotifyResult()
        payload = NotifyPayload(title=title, body=body)
        notifier = Notifier(available, max_attempts=1, base_backoff_seconds=0.0)
        result = notifier.notify(payload)
        for outcome in result.outcomes:
            self._push_log.record(
                channel=outcome.name,
                status="delivered" if outcome.delivered else "failed",
                attempts=outcome.attempts,
                error=outcome.error,
                payload_title=title,
            )
        return result

    # ----- test push --------------------------------------------------

    def test_push(
        self,
        name: str,
        *,
        user: str,
        webhook_transport: Optional[Callable] = None,
        wecom_transport: Optional[Callable] = None,
        email_transport: Optional[Callable] = None,
    ) -> NotifyResult:
        from datetime import datetime, timezone
        channel = self.build_channel(
            name,
            webhook_transport=webhook_transport,
            wecom_transport=wecom_transport,
            email_transport=email_transport,
        )
        payload = render_instant_payload(
            HitSummary(
                title=f"Web Admin notifier test from {user}",
                url="https://example.com/admin/test",
                source_key="admin-test",
                score=0.0,
                reasons=(f"sent at {datetime.now(tz=timezone.utc).isoformat()}",),
            )
        )
        notifier = Notifier([channel], max_attempts=1, base_backoff_seconds=0.0)
        result = notifier.notify(payload)
        outcome = result.outcomes[0] if result.outcomes else None
        if outcome is not None:
            self._push_log.record(
                channel=name,
                status="delivered" if outcome.delivered else "failed",
                attempts=outcome.attempts,
                error=outcome.error,
                payload_title=payload.title,
            )
        return result


def _mask_url(url: str) -> str:
    if not url:
        return ""
    if len(url) <= 12:
        return "***" + url[-4:]
    return "***" + url[-12:]


__all__ = ["ChannelStatus", "NotifierService"]
