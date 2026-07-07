"""Watch-mode notifier adapter (P2-3).

Thin presentation/transport layer over the existing notify config:

- ``WECHAT_WEBHOOK`` — generic HTTP webhook (企业微信 markdown / 自建 webhook)
- ``NOTIFY_CHANNEL=wecom_app`` — 企业微信自建应用 (corp/agent push)
- ``EMAIL_ENABLED=true``      — SMTP

Design constraints from Plans.md §3 / §6 / P2-3 DoD:

- **薄适配，不重写配置**: read ``PublisherSettings`` and dispatch. The
  watch path never adds new env vars beyond what the publisher already
  knows about.
- **失败可重试**: exponential backoff, capped retries per channel,
  failures land in the structured log so the operator can debug.
- **解耦传输**: each channel takes a ``transport`` callable so tests
  can pass an in-memory stub. Production constructs the default
  HTTP / SMTP transports at module import time.
- **无侧效IO**: rendering ``NotifyPayload`` is pure; channels do IO.

The notifier is *not* a GUI dependency. The runner / batch-push layer
(P2-4) calls ``Notifier.notify(payload)`` and pairs the boolean result
with ``WatchStore.mark_hit_notified`` for state-machine bookkeeping.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from ai_comment_core.settings import PublisherSettings

logger = logging.getLogger(__name__)

_WECOM_TOKEN_URL = "https://qyapi.weixin.qq.com/cgi-bin/gettoken"
_WECOM_SEND_URL = "https://qyapi.weixin.qq.com/cgi-bin/message/send"

_BATCH_TITLE_LIMIT = 80
_BATCH_REASON_LIMIT = 160
_INSTANT_TITLE_LIMIT = 120
_INSTANT_REASON_LIMIT = 180


# ---------------------------------------------------------------------------
# Payload / rendering
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NotifyPayload:
    """Channel-agnostic content for one notification.

    A single payload can carry one hit (instant push) or a list of
    hits (batch summary); the renderer decides which template to use
    based on whether ``hits`` has more than one entry.
    """

    title: str
    body: str
    url: Optional[str] = None
    score: Optional[float] = None
    source_key: Optional[str] = None
    reasons: Sequence[str] = ()
    is_batch: bool = False


@dataclass(frozen=True)
class HitSummary:
    """Lightweight hit shape for the batch-summary path (P2-4)."""

    title: str
    url: str
    source_key: str
    score: float
    reasons: Tuple[str, ...] = ()


def render_instant_payload(hit: HitSummary) -> NotifyPayload:
    """Render a single hit as an instant-push payload.

    Push body layout (markdown-friendly, also works in plain-text fallbacks):

        🔥 [title](url)
        来源: <source_key>
        评分: <score>
        命中原因:
          - reason1
          - reason2
    """
    title = _truncate_text(hit.title, _INSTANT_TITLE_LIMIT)
    reason_lines = "\n".join(
        f"  - {_truncate_text(r, _INSTANT_REASON_LIMIT)}"
        for r in hit.reasons[:5]
    ) or "  - (无说明)"
    body = (
        f"🔥 [{title}]({hit.url})\n"
        f"来源: {hit.source_key}\n"
        f"评分: {hit.score:.2f}\n"
        f"命中原因:\n{reason_lines}"
    )
    return NotifyPayload(
        title=_truncate_text(f"[watch] {title}", _INSTANT_TITLE_LIMIT),
        body=body,
        url=hit.url,
        score=hit.score,
        source_key=hit.source_key,
        reasons=hit.reasons,
        is_batch=False,
    )


def render_batch_payload(hits: Sequence[HitSummary]) -> NotifyPayload:
    """Render multiple hits as a batch summary.

    Layout: a header line plus one bullet per hit, each bullet showing
    title link + score + (truncated) reasons. Designed to stay below the
    typical Webhook / WeCom message length cap (~2KB).
    """
    if not hits:
        raise ValueError("render_batch_payload requires at least one hit")

    lines: List[str] = [f"📨 命中 {len(hits)} 条 (watch 批量推送)"]
    for hit in hits:
        title = _truncate_text(hit.title, _BATCH_TITLE_LIMIT)
        reason_excerpt = ", ".join(hit.reasons[:3]) if hit.reasons else "无说明"
        reason_excerpt = _truncate_text(reason_excerpt, _BATCH_REASON_LIMIT)
        lines.append(
            f"- [{title}]({hit.url}) "
            f"[源={hit.source_key}, 分={hit.score:.2f}] {reason_excerpt}"
        )
    body = "\n".join(lines)
    return NotifyPayload(
        title=f"[watch] {len(hits)} new hits",
        body=body,
        is_batch=True,
    )


def render_cdkey_detection_payload(
    *,
    topic_title: str,
    topic_url: str,
    receive_url: str,
    source_key: str,
    found_at: str,
    is_repeat: bool,
) -> NotifyPayload:
    title = _truncate_text(topic_title, _INSTANT_TITLE_LIMIT)
    repeat_label = "再次发现" if is_repeat else "新发现"
    body = (
        f"🔑 CDKey {repeat_label}\n"
        f"原帖: [{title}]({topic_url})\n"
        f"领取链接: {receive_url}\n"
        f"来源: {source_key}\n"
        f"发现时间: {found_at}"
    )
    return NotifyPayload(
        title=_truncate_text(f"[cdkey] {title}", _INSTANT_TITLE_LIMIT),
        body=body,
        url=receive_url,
        source_key=source_key,
        reasons=("cdkey_receive_link",),
        is_batch=False,
    )


def render_cdkey_claim_payload(
    *,
    topic_title: str,
    topic_url: str,
    receive_url: str,
    claim_status: str,
    result_summary: str,
) -> NotifyPayload:
    title = _truncate_text(topic_title, _INSTANT_TITLE_LIMIT)
    body = (
        f"🔑 CDKey 领取结果\n"
        f"状态: {claim_status}\n"
        f"结果: {result_summary or '无详情'}\n"
        f"领取链接: {receive_url}\n"
        f"原帖: [{title}]({topic_url})"
    )
    return NotifyPayload(
        title=_truncate_text(f"[cdkey] {claim_status}", _INSTANT_TITLE_LIMIT),
        body=body,
        url=receive_url,
        reasons=(claim_status,),
        is_batch=False,
    )


# ---------------------------------------------------------------------------
# Channels
# ---------------------------------------------------------------------------


class NotifyChannel:
    """Base class — child classes own (a) availability check + (b) send."""

    name: str = "abstract"

    def is_available(self) -> bool:
        return False

    def send(self, payload: NotifyPayload) -> None:  # pragma: no cover - abstract
        raise NotImplementedError


# Default HTTP/SMTP transports are imported lazily so tests don't need
# the network packages installed.

WebhookTransport = Callable[[str, Dict[str, Any], Dict[str, str]], int]
"""Signature: (url, json_body, headers) -> http_status."""


def _truncate_text(value: str, limit: int) -> str:
    value = (value or "").strip()
    if limit <= 0:
        return ""
    if len(value) <= limit:
        return value
    if limit == 1:
        return "…"
    return value[: limit - 1].rstrip() + "…"


def _default_webhook_transport(url: str, body: Dict[str, Any], headers: Dict[str, str]) -> int:
    import requests  # type: ignore

    response = requests.post(url, json=body, headers=headers, timeout=10)
    return int(response.status_code)


class WebhookChannel(NotifyChannel):
    """Generic JSON webhook (works with 企业微信群机器人 markdown messages)."""

    name = "webhook"

    def __init__(
        self,
        url: Optional[str],
        *,
        transport: Optional[WebhookTransport] = None,
        message_type: str = "markdown",
    ) -> None:
        self._url = (url or "").strip() or None
        self._transport = transport or _default_webhook_transport
        self._message_type = message_type if message_type in ("markdown", "text") else "markdown"

    def is_available(self) -> bool:
        return self._url is not None

    def send(self, payload: NotifyPayload) -> None:
        if not self._url:
            raise NotifierTransportError("webhook url is not configured")
        if self._message_type == "markdown":
            body = {"msgtype": "markdown", "markdown": {"content": f"**{payload.title}**\n\n{payload.body}"}}
        else:
            body = {"msgtype": "text", "text": {"content": f"{payload.title}\n\n{payload.body}"}}
        status = self._transport(self._url, body, {"Content-Type": "application/json"})
        if status >= 400:
            raise NotifierTransportError(f"webhook HTTP {status}")


WecomAppTransport = Callable[[str, Dict[str, Any], Dict[str, str]], int]


def _default_wecom_app_transport(
    url: str, body: Dict[str, Any], headers: Dict[str, str]
) -> int:
    import requests  # type: ignore

    response = requests.post(url, json=body, headers=headers, timeout=10)
    if response.status_code >= 400:
        raise NotifierTransportError(f"wecom_app HTTP {response.status_code}")
    try:
        data = response.json()
    except Exception as exc:  # noqa: BLE001 - defensive: upstream body is untrusted
        raise NotifierTransportError(f"wecom_app send response is not JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise NotifierTransportError("wecom_app send response is not an object")
    try:
        errcode = int(data.get("errcode", 0) or 0)
    except (TypeError, ValueError) as exc:
        raise NotifierTransportError(
            f"wecom_app send response invalid errcode: {data.get('errcode')!r}"
        ) from exc
    if errcode != 0:
        raise NotifierTransportError(f"wecom_app send error {errcode}: {data.get('errmsg', '')}")
    return response.status_code


def _fetch_wecom_access_token(corp_id: str, corp_secret: str) -> str:
    import requests  # type: ignore

    response = requests.get(
        _WECOM_TOKEN_URL,
        params={"corpid": corp_id, "corpsecret": corp_secret},
        timeout=10,
    )
    if response.status_code >= 400:
        raise NotifierTransportError(f"wecom_app token HTTP {response.status_code}")
    try:
        data = response.json()
    except Exception as exc:  # noqa: BLE001 - defensive: upstream body is untrusted
        raise NotifierTransportError(f"wecom_app token response is not JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise NotifierTransportError("wecom_app token response is not an object")
    if int(data.get("errcode", 0) or 0) != 0:
        raise NotifierTransportError(
            f"wecom_app token error {data.get('errcode')}: {data.get('errmsg')}"
        )
    token = str(data.get("access_token") or "").strip()
    if not token:
        raise NotifierTransportError("wecom_app token response missing access_token")
    return token


def _build_wecom_app_transport(corp_id: str, corp_secret: str) -> WecomAppTransport:
    def _transport(_url: str, body: Dict[str, Any], headers: Dict[str, str]) -> int:
        access_token = _fetch_wecom_access_token(corp_id, corp_secret)
        send_url = f"{_WECOM_SEND_URL}?access_token={access_token}"
        status = _default_wecom_app_transport(send_url, body, headers)
        if status >= 400:
            raise NotifierTransportError(f"wecom_app HTTP {status}")
        return status

    return _transport


class WecomAppChannel(NotifyChannel):
    """企业微信自建应用 push.

    Requires ``corp_id`` / ``corp_secret`` / ``agent_id`` plus at least
    one of ``to_user`` / ``to_party`` / ``to_tag``. Token acquisition is
    delegated to the transport so tests can stub it; production injects
    a transport that obtains an access token first and POSTs the message
    afterwards.
    """

    name = "wecom_app"

    def __init__(
        self,
        *,
        corp_id: Optional[str],
        corp_secret: Optional[str],
        agent_id: Optional[int],
        to_user: Optional[str] = None,
        to_party: Optional[str] = None,
        to_tag: Optional[str] = None,
        message_type: str = "markdown",
        transport: Optional[WecomAppTransport] = None,
    ) -> None:
        self._corp_id = (corp_id or "").strip() or None
        self._corp_secret = (corp_secret or "").strip() or None
        self._agent_id = agent_id
        self._to_user = (to_user or "").strip() or None
        self._to_party = (to_party or "").strip() or None
        self._to_tag = (to_tag or "").strip() or None
        self._message_type = message_type if message_type in ("markdown", "text") else "markdown"
        self._transport = transport

    def is_available(self) -> bool:
        return bool(
            self._corp_id
            and self._corp_secret
            and self._agent_id is not None
            and (self._to_user or self._to_party or self._to_tag)
        )

    def send(self, payload: NotifyPayload) -> None:
        if not self.is_available():
            raise NotifierTransportError("wecom_app channel not fully configured")
        if self._transport is None:
            raise NotifierTransportError(
                "wecom_app channel needs a transport (production wires one in default_notifier_from_settings)"
            )
        body: Dict[str, Any] = {
            "agentid": self._agent_id,
            "msgtype": self._message_type,
        }
        if self._to_user:
            body["touser"] = self._to_user
        if self._to_party:
            body["toparty"] = self._to_party
        if self._to_tag:
            body["totag"] = self._to_tag
        if self._message_type == "markdown":
            body["markdown"] = {"content": f"**{payload.title}**\n\n{payload.body}"}
        else:
            body["text"] = {"content": f"{payload.title}\n\n{payload.body}"}

        # The transport handles access-token acquisition + the actual POST;
        # we only care about the final HTTP-style status.
        status = self._transport(
            f"wecom://{self._corp_id}/{self._agent_id}",  # informational target
            body,
            {"Content-Type": "application/json"},
        )
        if status >= 400:
            raise NotifierTransportError(f"wecom_app HTTP {status}")


EmailTransport = Callable[[Dict[str, Any]], None]
"""Signature: (envelope) -> None. Raises NotifierTransportError on failure."""


def _default_email_transport(envelope: Dict[str, Any]) -> None:  # pragma: no cover
    import smtplib
    from email.message import EmailMessage

    msg = EmailMessage()
    msg["Subject"] = envelope["subject"]
    msg["From"] = envelope["from_addr"]
    msg["To"] = envelope["to_addrs"]
    msg.set_content(envelope["body"])

    if envelope.get("use_ssl"):
        smtp_cls = smtplib.SMTP_SSL
    else:
        smtp_cls = smtplib.SMTP
    with smtp_cls(envelope["host"], envelope["port"], timeout=15) as smtp:
        if envelope.get("use_tls") and not envelope.get("use_ssl"):
            smtp.starttls()
        if envelope.get("username"):
            smtp.login(envelope["username"], envelope["password"] or "")
        smtp.send_message(msg)


class EmailChannel(NotifyChannel):
    """SMTP push via the existing email config block."""

    name = "email"

    def __init__(
        self,
        *,
        enabled: bool,
        host: Optional[str],
        port: int,
        username: Optional[str],
        password: Optional[str],
        use_tls: bool,
        use_ssl: bool,
        from_address: Optional[str],
        from_name: str,
        to_addrs: Sequence[str] = (),
        transport: Optional[EmailTransport] = None,
    ) -> None:
        self._enabled = enabled
        self._host = (host or "").strip() or None
        self._port = port
        self._username = username
        self._password = password
        self._use_tls = use_tls
        self._use_ssl = use_ssl
        self._from_address = (from_address or "").strip() or None
        self._from_name = from_name or "watch"
        self._to_addrs = tuple(addr for addr in to_addrs if addr)
        self._transport = transport or _default_email_transport

    def is_available(self) -> bool:
        return bool(
            self._enabled
            and self._host
            and self._from_address
            and self._to_addrs
        )

    def send(self, payload: NotifyPayload) -> None:
        if not self.is_available():
            raise NotifierTransportError("email channel not fully configured")
        envelope = {
            "subject": payload.title,
            "from_addr": f"{self._from_name} <{self._from_address}>",
            "to_addrs": ", ".join(self._to_addrs),
            "body": payload.body,
            "host": self._host,
            "port": self._port,
            "username": self._username,
            "password": self._password,
            "use_tls": self._use_tls,
            "use_ssl": self._use_ssl,
        }
        try:
            self._transport(envelope)
        except NotifierTransportError:
            raise
        except Exception as exc:  # pragma: no cover - defensive
            raise NotifierTransportError(f"email transport failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Extra channels (urllib-based, no new deps)
# ---------------------------------------------------------------------------


def _urllib_post_json(url: str, body: Dict[str, Any], *, headers: Optional[Dict[str, str]] = None) -> int:
    """POST JSON using urllib.request — shared by Telegram/Discord/Bark."""
    import urllib.request

    data = json.dumps(body, ensure_ascii=False).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return int(resp.status)


class TelegramChannel(NotifyChannel):
    """Telegram Bot API push."""

    name = "telegram"

    def __init__(self, bot_token: str, chat_id: str) -> None:
        self._bot_token = (bot_token or "").strip()
        self._chat_id = (chat_id or "").strip()

    def is_available(self) -> bool:
        return bool(self._bot_token and self._chat_id)

    def send(self, payload: NotifyPayload) -> None:
        url = f"https://api.telegram.org/bot{self._bot_token}/sendMessage"
        text = f"{payload.title}\n{payload.body}"
        if payload.url:
            text += f"\n{payload.url}"
        body = {"chat_id": self._chat_id, "text": text, "parse_mode": "HTML"}
        status = _urllib_post_json(url, body)
        if status >= 400:
            raise NotifierTransportError(f"telegram HTTP {status}")


class DiscordChannel(NotifyChannel):
    """Discord webhook push."""

    name = "discord"

    def __init__(self, webhook_url: str) -> None:
        self._webhook_url = (webhook_url or "").strip()

    def is_available(self) -> bool:
        return bool(self._webhook_url)

    def send(self, payload: NotifyPayload) -> None:
        content = f"**{payload.title}**\n{payload.body}"
        if payload.url:
            content += f"\n{payload.url}"
        body = {"content": content}
        status = _urllib_post_json(self._webhook_url, body)
        if status >= 400:
            raise NotifierTransportError(f"discord HTTP {status}")


class BarkChannel(NotifyChannel):
    """Bark (iOS) push."""

    name = "bark"

    def __init__(self, server_url: str, device_key: str) -> None:
        self._server_url = (server_url or "").strip().rstrip("/")
        self._device_key = (device_key or "").strip()

    def is_available(self) -> bool:
        return bool(self._server_url and self._device_key)

    def send(self, payload: NotifyPayload) -> None:
        import urllib.parse

        url = f"{self._server_url}/{self._device_key}/{urllib.parse.quote(payload.title)}/{urllib.parse.quote(payload.body)}"
        if payload.url:
            url += f"?url={urllib.parse.quote(payload.url, safe='')}"
        import urllib.request

        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status >= 400:
                raise NotifierTransportError(f"bark HTTP {resp.status}")


# ---------------------------------------------------------------------------
# Errors / orchestration
# ---------------------------------------------------------------------------


class NotifierTransportError(RuntimeError):
    """Raised by a channel when its transport fails (HTTP error, SMTP, ...)."""


@dataclass
class ChannelOutcome:
    name: str
    delivered: bool
    attempts: int
    error: Optional[str] = None


@dataclass
class NotifyResult:
    outcomes: List[ChannelOutcome] = field(default_factory=list)

    @property
    def delivered_count(self) -> int:
        return sum(1 for o in self.outcomes if o.delivered)

    @property
    def attempted_count(self) -> int:
        return len(self.outcomes)

    @property
    def all_delivered(self) -> bool:
        return self.outcomes != [] and all(o.delivered for o in self.outcomes)


# Defaults: 3 attempts, 0.2s base backoff (exp). Production keeps this
# bounded — the runner already has its own scan cadence so a missed push
# is recoverable on the next batch.
_DEFAULT_MAX_ATTEMPTS = 3
_DEFAULT_BASE_BACKOFF_SECONDS = 0.2


class Notifier:
    """Orchestrates a list of channels with per-channel retry + logging."""

    def __init__(
        self,
        channels: Sequence[NotifyChannel],
        *,
        max_attempts: int = _DEFAULT_MAX_ATTEMPTS,
        base_backoff_seconds: float = _DEFAULT_BASE_BACKOFF_SECONDS,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self._channels = list(channels)
        self._max_attempts = max_attempts
        self._base_backoff = base_backoff_seconds
        self._sleep = sleep

    @property
    def channels(self) -> List[NotifyChannel]:
        return list(self._channels)

    def update_channels(self, channels: Sequence[NotifyChannel]) -> None:
        """Replace channel instances used by subsequent notifications."""
        self._channels = list(channels)

    def notify(self, payload: NotifyPayload, *, channel_filter: Optional[set] = None) -> NotifyResult:
        result = NotifyResult()
        for channel in self._channels:
            if channel_filter and channel.name not in channel_filter:
                continue
            outcome = self._send_one(channel, payload)
            result.outcomes.append(outcome)
        if result.attempted_count and not result.delivered_count:
            logger.warning(
                "Notifier: payload %r failed across all %d channel(s)",
                payload.title,
                result.attempted_count,
            )
        return result

    def _send_one(
        self, channel: NotifyChannel, payload: NotifyPayload
    ) -> ChannelOutcome:
        if not channel.is_available():
            logger.debug("Notifier: channel %r not available, skipping", channel.name)
            return ChannelOutcome(
                name=channel.name,
                delivered=False,
                attempts=0,
                error="channel not available",
            )

        last_error: Optional[str] = None
        for attempt in range(1, self._max_attempts + 1):
            try:
                channel.send(payload)
                logger.info(
                    "Notifier: %s delivered on attempt %d (title=%r)",
                    channel.name,
                    attempt,
                    payload.title,
                )
                return ChannelOutcome(
                    name=channel.name, delivered=True, attempts=attempt
                )
            except NotifierTransportError as exc:
                last_error = str(exc)
                logger.warning(
                    "Notifier: %s attempt %d/%d failed: %s",
                    channel.name,
                    attempt,
                    self._max_attempts,
                    exc,
                )
            except Exception as exc:  # noqa: BLE001 - defensive: unexpected error
                last_error = f"{type(exc).__name__}: {exc}"
                logger.exception(
                    "Notifier: %s attempt %d/%d raised unexpectedly",
                    channel.name,
                    attempt,
                    self._max_attempts,
                )
            if attempt < self._max_attempts:
                self._sleep(self._base_backoff * (2 ** (attempt - 1)))

        return ChannelOutcome(
            name=channel.name,
            delivered=False,
            attempts=self._max_attempts,
            error=last_error,
        )


# ---------------------------------------------------------------------------
# Settings glue
# ---------------------------------------------------------------------------


def build_channels_from_settings(
    publisher: PublisherSettings,
    *,
    email_to_addrs: Sequence[str] = (),
    webhook_transport: Optional[WebhookTransport] = None,
    wecom_transport: Optional[WecomAppTransport] = None,
    email_transport: Optional[EmailTransport] = None,
) -> List[NotifyChannel]:
    """Materialize channel instances from existing publisher config.

    Each channel auto-skips itself via ``is_available`` if its config
    block is incomplete — caller is expected to keep the full list and
    pass it to :class:`Notifier`.
    """
    channels: List[NotifyChannel] = []

    if publisher.notify_channel == "wecom_app":
        wecom_transport = wecom_transport or (
            _build_wecom_app_transport(
                publisher.wecom_corp_id or "",
                publisher.wecom_corp_secret or "",
            )
            if publisher.wecom_corp_id and publisher.wecom_corp_secret
            else None
        )
        channels.append(
            WecomAppChannel(
                corp_id=publisher.wecom_corp_id,
                corp_secret=publisher.wecom_corp_secret,
                agent_id=publisher.wecom_agent_id,
                to_user=publisher.wecom_to_user,
                to_party=publisher.wecom_to_party,
                to_tag=publisher.wecom_to_tag,
                message_type=publisher.wecom_message_type,
                transport=wecom_transport,
            )
        )
    else:
        channels.append(
            WebhookChannel(
                url=publisher.wechat_webhook,
                transport=webhook_transport,
                message_type=publisher.wecom_message_type,
            )
        )

    channels.append(
        EmailChannel(
            enabled=publisher.email_enabled,
            host=publisher.smtp_host,
            port=publisher.smtp_port,
            username=publisher.smtp_username,
            password=publisher.smtp_password,
            use_tls=publisher.smtp_use_tls,
            use_ssl=publisher.smtp_use_ssl,
            from_address=publisher.email_from_address,
            from_name=publisher.email_from_name,
            to_addrs=email_to_addrs,
            transport=email_transport,
        )
    )

    # --- Extra channels (configured via settings attrs) ---
    telegram_token = getattr(publisher, "telegram_bot_token", "") or ""
    telegram_chat = getattr(publisher, "telegram_chat_id", "") or ""
    if telegram_token or telegram_chat:
        channels.append(TelegramChannel(bot_token=telegram_token, chat_id=telegram_chat))

    discord_url = getattr(publisher, "discord_webhook_url", "") or ""
    if discord_url:
        channels.append(DiscordChannel(webhook_url=discord_url))

    bark_server = getattr(publisher, "bark_server_url", "") or ""
    bark_key = getattr(publisher, "bark_device_key", "") or ""
    if bark_server or bark_key:
        channels.append(BarkChannel(server_url=bark_server, device_key=bark_key))

    return channels


__all__ = [
    "BarkChannel",
    "ChannelOutcome",
    "DiscordChannel",
    "EmailChannel",
    "HitSummary",
    "Notifier",
    "NotifierTransportError",
    "NotifyChannel",
    "NotifyPayload",
    "NotifyResult",
    "TelegramChannel",
    "WebhookChannel",
    "WecomAppChannel",
    "build_channels_from_settings",
    "render_batch_payload",
    "render_cdkey_claim_payload",
    "render_cdkey_detection_payload",
    "render_instant_payload",
]
