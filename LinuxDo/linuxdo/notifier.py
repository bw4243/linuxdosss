import logging
import os
import threading
from typing import Optional, Tuple
import time

import requests
from requests.exceptions import RequestException, ConnectionError, Timeout, HTTPError

from .config import cfg
from .utils import retry_with_backoff


try:
    from .structured_logging import get_logger, log_notification_result, log_api_call
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)
    log_notification_result = None
    log_api_call = None


@retry_with_backoff(
    retries=cfg.max_retries,
    base_delay=cfg.base_backoff_seconds,
    exceptions=(ConnectionError, Timeout, HTTPError),
    logger=log,
)
def _send_wechat_request(webhook_url: str, payload: dict) -> dict:
    """Send WeChat request with retry logic."""
    timeout = int(os.getenv('WEBHOOK_TIMEOUT_SECONDS', '10'))
    r = requests.post(webhook_url, json=payload, timeout=timeout)
    r.raise_for_status()
    return r.json()


# Thread-safe token cache with lock
_wecom_token_cache: Tuple[Optional[str], float] = (None, 0.0)
_wecom_token_lock = threading.Lock()


def _clear_wecom_token_cache():
    """Clear WeCom access token cache (for token invalidation)."""
    global _wecom_token_cache
    with _wecom_token_lock:
        _wecom_token_cache = (None, 0.0)
        log.info("WeCom token cache cleared due to invalidation")


def _get_wecom_access_token(force_refresh: bool = False) -> Optional[str]:
    """Get WeCom access token with automatic refresh and invalidation handling.
    
    Args:
        force_refresh: Force refresh token even if cached token is valid
    
    Returns:
        Access token or None if failed
    """
    global _wecom_token_cache
    if not (cfg.wecom_corp_id and cfg.wecom_corp_secret):
        return None

    # Thread-safe token cache check
    if not force_refresh:
        with _wecom_token_lock:
            token, exp = _wecom_token_cache
            now = time.time()
            if token and now < exp - 60:
                return token

    # Token expired or not available, fetch new one
    try:
        resp = requests.get(
            "https://qyapi.weixin.qq.com/cgi-bin/gettoken",
            params={"corpid": cfg.wecom_corp_id, "corpsecret": cfg.wecom_corp_secret},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        errcode = data.get("errcode", 0)
        
        if errcode != 0:
            log.error("WeCom gettoken error", errcode=errcode, errmsg=data.get("errmsg"))
            # Clear cache on error
            _clear_wecom_token_cache()
            return None
            
        access_token = data.get("access_token")
        expires_in = int(data.get("expires_in", 7200))
        
        # Thread-safe cache update
        with _wecom_token_lock:
            _wecom_token_cache = (access_token, time.time() + expires_in)
        
        return access_token
    except Exception as e:
        log.exception(f"Failed to obtain WeCom access token: {e}")
        _clear_wecom_token_cache()
        return None


def _send_wecom_app_message(content: str, msgtype: str = "markdown", retry_count: int = 0) -> bool:
    """Send message via WeCom app with automatic token refresh on invalidation.
    
    Args:
        content: Message content
        msgtype: Message type ('markdown' or 'text')
        retry_count: Internal retry counter for token refresh
    
    Returns:
        True if message sent successfully
    """
    if not (cfg.wecom_corp_id and cfg.wecom_corp_secret and cfg.wecom_agent_id):
        log.warning("WeCom app credentials not configured; skipping app push")
        return False

    # Force refresh token if this is a retry
    token = _get_wecom_access_token(force_refresh=(retry_count > 0))
    if not token:
        return False

    api = f"https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token={token}"
    
    # Construct recipient fields with clearer logic
    # If touser is specified, use it; otherwise default to @all only if no other recipients
    touser = cfg.wecom_to_user or ""
    toparty = cfg.wecom_to_party or ""
    totag = cfg.wecom_to_tag or ""
    
    # If no specific recipients, default to @all
    if not (touser or toparty or totag):
        touser = "@all"
    
    payload = {
        "touser": touser,
        "toparty": toparty,
        "totag": totag,
        "msgtype": msgtype,
        "agentid": cfg.wecom_agent_id,
        "safe": 0,
    }
    if msgtype == "markdown":
        payload["markdown"] = {"content": content}
    else:
        payload["text"] = {"content": content}

    try:
        r = requests.post(api, json=payload, timeout=10)
        r.raise_for_status()
        data = r.json()
        errcode = data.get("errcode", 0)
        
        if errcode == 0:
            log.info("WeCom app message sent successfully")
            return True
        
        # Handle token invalidation errors (40014, 42001, etc.)
        if errcode in (40014, 42001, 42007, 42009):
            log.warning(f"WeCom token invalid (errcode={errcode}), clearing cache and retrying")
            _clear_wecom_token_cache()
            
            # Retry once with fresh token
            if retry_count < 1:
                time.sleep(0.5)  # Small backoff before retry
                return _send_wecom_app_message(content, msgtype, retry_count + 1)
        
        log.error("WeCom app API error", errcode=errcode, errmsg=data.get("errmsg"))
        return False
        
    except Exception as e:
        log.exception(f"Failed to send WeCom app message: {e}")
        return False


def send_wechat_markdown(title: str, url: str, score: float, reason: str, matched_at: str, site_name: str = "linux.do") -> bool:
    """Send WeChat markdown notification with improved error handling."""
    text = (
        f"**[{site_name} 命中]**\n> 标题：{title}\n> 分数：{score:.2f}\n> 理由：{reason}\n"
        f"> 时间：{matched_at}\n> 链接：{url}"
    )

    # Route based on channel
    if getattr(cfg, 'notify_channel', 'webhook') == 'wecom_app':
        msgtype = getattr(cfg, 'wecom_message_type', 'markdown')
        return _send_wecom_app_message(text, msgtype=msgtype)

    if not cfg.wechat_webhook:
        log.warning("WECHAT_WEBHOOK not configured; skipping webhook push")
        return False
    payload = {"msgtype": "markdown", "markdown": {"content": text}}

    try:
        response_data = _send_wechat_request(cfg.wechat_webhook, payload)

        if response_data.get("errcode", 0) == 0:
            log.info("WeChat notification sent successfully")
            return True
        else:
            log.error("WeChat API error", errmsg=response_data.get('errmsg', 'Unknown error'), errcode=response_data.get("errcode"))
            return False

    except ValueError as e:  # JSON decode error
        log.error(f"Invalid JSON response from WeChat API: {e}")
        return False
    except Exception as e:
        log.exception(f"Failed to send WeChat notification: {type(e).__name__}: {e}")
        return False


def send_wechat_alert(message: str) -> None:
    """Send WeChat alert notification with retry logic."""
    # Try app channel first if selected
    if getattr(cfg, 'notify_channel', 'webhook') == 'wecom_app':
        content = f"[linux.do 监控告警] {message}"
        ok = _send_wecom_app_message(content, msgtype="text")
        if ok:
            return
        # fall through to webhook if app push failed

    payload = {"msgtype": "text", "text": {"content": f"[linux.do 监控告警] {message}"}}

    try:
        if not cfg.wechat_webhook:
            log.warning("WeChat webhook not configured, skipping alert")
            return
        response_data = _send_wechat_request(cfg.wechat_webhook, payload)

        if response_data.get("errcode", 0) != 0:
            log.error(f"WeChat alert API error: {response_data.get('errmsg', 'Unknown error')}")
        else:
            log.info("WeChat alert sent successfully")

    except ValueError as e:
        log.error(f"Invalid JSON response in alert: {e}")
    except Exception as e:
        log.exception(f"Failed to send WeChat alert: {type(e).__name__}: {e}")


def send_summary_notification(matched_count: int, filtered_count: int, total_count: int, site_names: list = None) -> bool:
    """Send a summary notification with link to Web UI.

    This sends a single notification per run instead of one per matched post.
    Uses link message format for WeChat Work (企业微信).

    Args:
        matched_count: Number of matched/notified posts
        filtered_count: Number of filtered posts
        total_count: Total number of posts processed
        site_names: List of site names that had matches

    Returns:
        bool: True if notification sent successfully
    """
    if not cfg.enable_summary_notification:
        log.debug("Summary notification disabled, skipping")
        return False

    if matched_count == 0:
        log.debug("No matched posts, skipping summary notification")
        return False

    # Build title and description
    site_str = ", ".join(site_names) if site_names else "LinuxDo"
    title = f"发现 {matched_count} 条新消息"

    description = f"📊 本次监控结果\n"
    description += f"✅ 匹配: {matched_count} 条\n"
    description += f"⏭️ 过滤: {filtered_count} 条\n"
    description += f"📝 总计: {total_count} 条\n"
    description += f"🌐 站点: {site_str}"

    # Build web UI link with port
    # Parse domain and ensure port is included
    from urllib.parse import urlparse, urlunparse
    parsed = urlparse(cfg.web_ui_domain)
    
    # If no port specified in domain, use cfg.web_ui_port
    if not parsed.port:
        if parsed.scheme == 'https' and cfg.web_ui_port == 443:
            # Don't add port for default HTTPS port
            web_ui_url = f"{cfg.web_ui_domain}/"
        elif parsed.scheme == 'http' and cfg.web_ui_port == 80:
            # Don't add port for default HTTP port
            web_ui_url = f"{cfg.web_ui_domain}/"
        else:
            # Add port to netloc
            netloc_with_port = f"{parsed.hostname}:{cfg.web_ui_port}"
            parsed_with_port = parsed._replace(netloc=netloc_with_port)
            web_ui_url = urlunparse(parsed_with_port) + "/"
    else:
        # Port already specified in domain
        web_ui_url = f"{cfg.web_ui_domain}/"

    # Use link message for WeChat Work app
    if getattr(cfg, 'notify_channel', 'webhook') == 'wecom_app':
        return _send_wecom_link_message(
            title=title,
            description=description,
            url=web_ui_url,
            picurl=cfg.notification_thumbnail_url or ""
        )

    # Fall back to markdown for webhook
    return _send_webhook_summary(title, description, web_ui_url)


def _send_wecom_link_message(title: str, description: str, url: str, picurl: str = "", retry_count: int = 0) -> bool:
    """Send link message via WeChat Work app API with token refresh.

    Note: Link messages are typically sent as news/textcard type in WeChat Work API.
    We'll use textcard which is similar to link format.
    
    Args:
        title: Message title
        description: Message description
        url: Link URL
        picurl: Optional thumbnail URL
        retry_count: Internal retry counter for token refresh
    
    Returns:
        True if message sent successfully
    """
    # Force refresh token if this is a retry
    token = _get_wecom_access_token(force_refresh=(retry_count > 0))
    if not token:
        log.error("Failed to get WeChat Work access token")
        return False

    api = f"https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token={token}"

    # Construct recipient fields
    touser = cfg.wecom_to_user or "@all"
    toparty = cfg.wecom_to_party or ""
    totag = cfg.wecom_to_tag or ""

    # Use textcard message type (similar to link message)
    payload = {
        "touser": touser,
        "toparty": toparty,
        "totag": totag,
        "msgtype": "textcard",
        "agentid": cfg.wecom_agent_id,
        "textcard": {
            "title": title,
            "description": description,
            "url": url,
            "btntxt": "查看详情"
        }
    }

    try:
        r = requests.post(api, json=payload, timeout=10)
        r.raise_for_status()
        data = r.json()
        errcode = data.get("errcode", 0)

        if errcode == 0:
            log.info("Summary link notification sent successfully via WeChat Work")
            return True
        
        # Handle token invalidation errors
        if errcode in (40014, 42001, 42007, 42009):
            log.warning(f"WeCom token invalid (errcode={errcode}), clearing cache and retrying")
            _clear_wecom_token_cache()
            
            # Retry once with fresh token
            if retry_count < 1:
                time.sleep(0.5)
                return _send_wecom_link_message(title, description, url, picurl, retry_count + 1)
        
        log.error("WeChat Work link message API error",
                 errcode=errcode,
                 errmsg=data.get("errmsg"))
        return False
        
    except Exception as e:
        log.exception(f"Failed to send WeChat Work link message: {e}")
        return False


def _send_webhook_summary(title: str, description: str, url: str) -> bool:
    """Send summary via webhook (markdown format)."""
    if not cfg.wechat_webhook:
        log.warning("WECHAT_WEBHOOK not configured; skipping summary notification")
        return False

    # Format as markdown with link
    text = f"**{title}**\n\n{description}\n\n[点击查看详情]({url})"

    payload = {
        "msgtype": "markdown",
        "markdown": {
            "content": text
        }
    }

    try:
        response_data = _send_wechat_request(cfg.wechat_webhook, payload)

        if response_data.get("errcode", 0) == 0:
            log.info("Summary notification sent successfully via webhook")
            return True
        else:
            log.error("WeChat webhook summary error",
                     errmsg=response_data.get('errmsg', 'Unknown error'),
                     errcode=response_data.get("errcode"))
            return False
    except Exception as e:
        log.exception(f"Failed to send webhook summary: {e}")
        return False
