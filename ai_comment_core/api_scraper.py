import asyncio
import json
import logging
import os
import random
import re
import threading
import time
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple, Dict, Any, Optional
from urllib.parse import urljoin, urlparse

try:
    from curl_cffi import requests
    HAS_CURL_CFFI = True
except ImportError:  # GUI / SeleniumBase UC 路径不应被 curl_cffi 缺失卡死
    import requests
    HAS_CURL_CFFI = False
try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

from .config import cfg
from .validators import sanitize_title, validate_url, ValidationError, validate_batch_size
from .cookie_manager import CookieManager
from .monitor_source_parser import MonitorSource, EndpointCandidate, build_candidate_urls
from .ai_reply_errors import CloudflareChallengeError
from .cloudflare import is_cloudflare_challenge_response
from .anti_cf_session import choose_impersonate
from .fetch_failures import (
    FetchFailure,
    classify_exception,
    classify_http_response,
)

try:
    from .structured_logging import get_logger, log_scraping_result
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)
    log_scraping_result = None


CF_DIAGNOSTIC_DIR = Path("reports/cloudflare")


@dataclass
class Reply:
    """Represents a reply/post in a topic."""
    user_id: int
    username: str
    content: str
    created_at: str


@dataclass
class TopicContent:
    """Represents the complete content of a topic including replies.

    ``main_author_id`` / ``main_author_username`` enrich the payload with
    the original poster's identity so downstream consumers (watch-mode
    blacklist rules, reply generation filters) do not have to infer it
    from the reply list.

    ``content_html`` preserves the raw cooked HTML so callers that need
    link structure (e.g. CDKey receive-URL extraction) can work against
    it instead of the plain-text ``content`` which strips ``<a href>``
    attributes.
    """
    topic_id: int
    title: str
    content: str
    replies: List[Reply]
    reply_count: int
    main_author_id: int = 0
    main_author_username: str = ""
    content_html: str = ""


class LinuxDoAPIClient:
    """Linux.do API client.

    Prefers ``curl_cffi`` for its impersonation support. When that optional
    dependency is absent, falls back to standard ``requests`` so SeleniumBase
    UC / browser-session call paths can still import and run.
    """
    
    def __init__(self):
        self.session = None
        self.base_url = cfg.base_url.rstrip('/')
        self.base_headers = {
            'User-Agent': cfg.user_agent,
            'Accept-Language': cfg.accept_language or 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
        }
        self.cookie_manager = CookieManager()
        self.cookies = self.cookie_manager.load_cookies()
        self.csrf_token = None
        self._browser_topic_page = None
        self._browser_topic_page_thread_id: Optional[int] = None
        self._browser_topic_page_cookie_ready = False
        self._browser_fallback_health: Dict[str, Any] = {
            "available": None,
            "reason": None,
            "detail": None,
        }
        self._last_request_blueprint: Dict[str, Any] = {}
        self._last_fetch_failure: Optional[FetchFailure] = None
        self._cookie_file_mtime_ns = self._cookie_mtime_ns()
        self._last_cookie_probe: Dict[str, Any] = {
            "ok": None,
            "category": None,
            "detail": None,
            "status_code": None,
        }
        
        # Circuit breaker state for rate limiting (CF-8: thresholds from cfg).
        self._circuit_breaker_failures = 0
        self._circuit_breaker_opened_at = None
        self._circuit_breaker_threshold = cfg.circuit_breaker_threshold
        self._circuit_breaker_timeout = cfg.circuit_breaker_timeout_seconds

    def last_fetch_failure(self) -> Optional[FetchFailure]:
        """Return the last typed source-fetch failure, if any."""
        return self._last_fetch_failure

    def _clear_last_fetch_failure(self) -> None:
        self._last_fetch_failure = None

    def _record_fetch_failure(self, failure: FetchFailure) -> None:
        self._last_fetch_failure = failure

    def _cookie_mtime_ns(self) -> Optional[int]:
        path = getattr(self.cookie_manager, "cookie_file", None)
        try:
            if path is not None and Path(path).exists():
                return Path(path).stat().st_mtime_ns
        except OSError:
            return None
        return None

    def reload_cookies_if_changed(self) -> bool:
        """Reload cookies.json when another process refreshed it."""
        current_mtime = self._cookie_mtime_ns()
        if current_mtime is None:
            return False
        if self._cookie_file_mtime_ns == current_mtime:
            return False
        self.cookies = self.cookie_manager.load_cookies()
        self._cookie_file_mtime_ns = current_mtime
        log.info("Reloaded API cookies after file change")
        return True

    def cookie_health_snapshot(self) -> Dict[str, Any]:
        summary = self.cookie_manager.get_cookie_summary()
        cookies = self.cookies or {}
        return {
            **summary,
            "has_cf_clearance": bool(cookies.get("cf_clearance")),
            "has_auth_cookies": bool(cookies.get("_t") and cookies.get("_forum_session")),
            "cf_clearance_age_seconds": self.cookie_manager.get_cf_clearance_age_seconds(),
            "last_probe": dict(self._last_cookie_probe),
        }

    def probe_cookie_health(self) -> Dict[str, Any]:
        """Probe a cheap JSON endpoint and cache the cookie health result."""
        url = f"{self.base_url}/latest.json"
        try:
            response = self._make_request("GET", url, header_flow="api_json")
            failure = classify_http_response(response, url=url)
            if failure is None:
                self._last_cookie_probe = {
                    "ok": True,
                    "category": None,
                    "detail": None,
                    "status_code": int(getattr(response, "status_code", 0) or 0),
                }
            else:
                self._last_cookie_probe = {
                    "ok": False,
                    "category": failure.category,
                    "detail": failure.detail,
                    "status_code": failure.status_code,
                }
        except Exception as exc:  # noqa: BLE001
            failure = classify_exception(exc, url=url)
            self._last_cookie_probe = {
                "ok": False,
                "category": failure.category,
                "detail": failure.detail,
                "status_code": failure.status_code,
            }
        return dict(self._last_cookie_probe)

    def _build_http2_pseudo_headers(self, method: str, url: str) -> Dict[str, str]:
        """构造仅用于对齐语义的 HTTP/2 pseudo-header 蓝图。"""
        parsed = urlparse(url)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        return {
            ":method": method.upper(),
            ":authority": parsed.netloc or urlparse(self.base_url).netloc,
            ":scheme": parsed.scheme or urlparse(self.base_url).scheme or "https",
            ":path": path,
        }

    def build_request_headers(
        self,
        *,
        flow: str,
        method: str,
        url: str,
        referer: Optional[str] = None,
        origin: Optional[str] = None,
        content_type: Optional[str] = None,
        accept: Optional[str] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, str]:
        """统一构造浏览器风格 headers，按 HTTP/2 语义顺序对齐。"""
        target_origin = origin or self.base_url
        flow = (flow or "document").strip().lower()
        headers: Dict[str, str] = dict(self.base_headers)

        if flow == "api_json":
            headers.update({
                "Accept": accept or "application/json, text/plain, */*",
                "X-Requested-With": "XMLHttpRequest",
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-origin",
                "Pragma": "no-cache",
                "Cache-Control": "no-cache",
            })
            if referer:
                headers["Referer"] = referer
            headers["Origin"] = target_origin
        elif flow == "form_post":
            headers.update({
                "Accept": accept or "application/json, text/javascript, */*; q=0.01",
                "Content-Type": content_type or "application/x-www-form-urlencoded; charset=UTF-8",
                "X-Requested-With": "XMLHttpRequest",
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-origin",
                "Origin": target_origin,
            })
            if referer:
                headers["Referer"] = referer
        else:
            headers.update({
                "Accept": accept or "application/json, text/html, */*",
                "Upgrade-Insecure-Requests": "1",
                "Sec-Fetch-Dest": "document",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Site": "same-origin" if referer else "none",
                "Cache-Control": "max-age=0",
            })
            if referer:
                headers["Referer"] = referer

        for key, value in (extra or {}).items():
            if value is None or value == "":
                continue
            headers[key] = str(value)

        self._last_request_blueprint = {
            "flow": flow,
            "pseudo_headers": self._build_http2_pseudo_headers(method, url),
            "header_names": list(headers.keys()),
        }
        return headers

    @staticmethod
    def _parse_html(html: str):
        """Parse HTML only when BeautifulSoup is available.

        GUI + SeleniumBase UC 的浏览器会话路径不依赖这里的 HTML 解析；因此
        缺少 ``bs4`` 时允许模块导入成功，把错误延后到真正调用 HTML 抓取路径。
        """
        if BeautifulSoup is None:
            raise RuntimeError("BeautifulSoup (bs4) is required for HTML parsing paths")
        try:
            return BeautifulSoup(html, 'lxml')
        except Exception:
            return BeautifulSoup(html, 'html.parser')
        
    def _create_session(self) -> requests.Session:
        """Create an HTTP session with proper configuration."""
        session = requests.Session()
        
        # Configure proxy if provided
        if cfg.proxy_server:
            proxies = {
                'http': cfg.proxy_server,
                'https': cfg.proxy_server
            }
            session.proxies.update(proxies)
            
        return session
    
    async def _human_pause(self, min_ms: int = 200, max_ms: int = 600) -> None:
        """Simulate human-like delays."""
        await asyncio.sleep(random.uniform(min_ms / 1000.0, max_ms / 1000.0))
    
    def _check_circuit_breaker(self) -> bool:
        """Check if circuit breaker is open (cooldown period active)."""
        if self._circuit_breaker_opened_at is None:
            return False
        
        # Check if cooldown period has elapsed
        elapsed = time.time() - self._circuit_breaker_opened_at
        if elapsed >= self._circuit_breaker_timeout:
            # Reset circuit breaker
            log.info("Circuit breaker cooldown elapsed, resetting", 
                    failures=self._circuit_breaker_failures,
                    cooldown_seconds=self._circuit_breaker_timeout)
            self._circuit_breaker_failures = 0
            self._circuit_breaker_opened_at = None
            return False
        
        # Still in cooldown
        remaining = self._circuit_breaker_timeout - elapsed
        log.warning("Circuit breaker is open (cooldown active)", 
                   remaining_seconds=int(remaining),
                   failures=self._circuit_breaker_failures)
        return True
    
    def _record_failure(self, status_code: int) -> None:
        """Record a failure and potentially open circuit breaker."""
        self._circuit_breaker_failures += 1
        
        if self._circuit_breaker_failures >= self._circuit_breaker_threshold:
            self._circuit_breaker_opened_at = time.time()
            log.error("Circuit breaker opened due to repeated failures",
                     failures=self._circuit_breaker_failures,
                     status_code=status_code,
                     cooldown_seconds=self._circuit_breaker_timeout)
    
    def _record_success(self) -> None:
        """Record a successful request and reset failure counter."""
        if self._circuit_breaker_failures > 0:
            log.info("Request succeeded, resetting failure counter",
                    previous_failures=self._circuit_breaker_failures)
            self._circuit_breaker_failures = 0
            self._circuit_breaker_opened_at = None

    def _maybe_proactive_refresh(self) -> None:
        """CF-7: proactive cf_clearance refresh (CDP path removed)."""
        pass

    @staticmethod
    def _derive_impersonate_from_ua(user_agent: str) -> str:
        """Pick a curl_cffi impersonate token that matches the User-Agent.

        Parses ``Chrome/<N>`` out of the UA and returns ``f"chrome{N}"``. Falls
        back to ``chrome120`` when the UA lacks a Chrome version (e.g. Firefox,
        blank string). Unsupported versions are handled downstream by the
        existing exception-handler fallback loop.
        """
        return choose_impersonate(user_agent)
    
    def _make_request(self, method: str, url: str, **kwargs) -> requests.Response:
        """Make HTTP request with curl_cffi and proper error handling."""
        # Check circuit breaker before making request
        if self._check_circuit_breaker():
            # Return a synthetic 503 response to indicate service unavailable
            class CircuitBreakerResponse:
                status_code = 503
                text = "Circuit breaker is open - too many recent failures"
                content = b""
                def raise_for_status(self):
                    pass
            return CircuitBreakerResponse()

        # CF-7: proactively refresh cf_clearance before it expires so daemons
        # don't discover the expiry via a 403 mid-operation. Guarded by
        # CF_CLEARANCE_TTL_SECONDS (0 disables), AUTO_REFRESH_COOKIES (master
        # switch from CF-4), and the circuit breaker.
        self._maybe_proactive_refresh()
        self.reload_cookies_if_changed()

        if not self.session:
            self.session = self._create_session()

        header_flow = kwargs.pop('header_flow', None)
        request_headers = kwargs.pop('headers', {}) or {}
        if not header_flow:
            header_flow = 'form_post' if method.upper() in ['POST', 'PUT', 'PATCH', 'DELETE'] else 'document'

        headers = self.build_request_headers(
            flow=header_flow,
            method=method,
            url=url,
            referer=request_headers.get('Referer'),
            origin=request_headers.get('Origin'),
            content_type=request_headers.get('Content-Type'),
            accept=request_headers.get('Accept'),
            extra=request_headers,
        )
        
        # Add CSRF token if available
        if self.csrf_token and method.upper() in ['POST', 'PUT', 'PATCH', 'DELETE']:
            headers['X-CSRF-Token'] = self.csrf_token
            
        kwargs['headers'] = headers
        kwargs['cookies'] = self.cookies
        kwargs['timeout'] = cfg.nav_timeout_ms / 1000
        # ``impersonate`` 仅由 curl_cffi 支持；requests fallback 不注入该参数，
        # 避免 GUI/浏览器会话仅做导入或本地构造时被 TypeError 卡死。
        if HAS_CURL_CFFI:
            env_imp = os.getenv('CURL_IMPERSONATE')
            if env_imp:
                imp = env_imp
            else:
                imp = self._derive_impersonate_from_ua(headers.get('User-Agent', ''))
            if imp:
                kwargs['impersonate'] = imp
        
        try:
            response = self.session.request(method, url, **kwargs)
            
            # Update cookies with proper type conversion
            if response.cookies:
                # Convert to dict to ensure compatibility across different implementations
                if hasattr(response.cookies, 'get_dict'):
                    # RequestsCookieJar has get_dict method
                    cookies_dict = response.cookies.get_dict()
                elif hasattr(response.cookies, 'items'):
                    # Convert to dict if it has items() method
                    cookies_dict = dict(response.cookies.items())
                else:
                    # Fallback: try direct dict conversion
                    cookies_dict = dict(response.cookies)
                
                self.cookies.update(cookies_dict)
                # Save updated cookies
                self.cookie_manager.save_cookies(self.cookies)

            # CF-4: on 401/403, surface CloudflareChallengeError with
            # actionable guidance instead of returning an opaque 403.
            if response.status_code in (401, 403):
                self._record_failure(response.status_code)

                if self.is_cloudflare_challenge(response):
                    base = self.base_url.rstrip('/')
                    raise CloudflareChallengeError(
                        f"Cloudflare challenge detected at {url}. "
                        f"Open {base}/challenge in a browser to clear it, "
                        f"then retry the operation.",
                        status_code=response.status_code,
                    )
            elif response.status_code == 429:
                # Rate limited
                self._record_failure(429)
                log.warning("Rate limited by API", status_code=429, url=url)
            elif response.status_code < 400:
                # Successful request
                self._record_success()
            
            return response
            
        except Exception as e:
            msg = str(e)
            # Fallbacks for curl_cffi option errors (e.g., unsupported impersonate)
            if HAS_CURL_CFFI and (('CurlOpt.URL' in msg) or ('Failed to set error buffer' in msg) or ('impersonat' in msg.lower())):
                for fallback in ('chrome120', None):
                    try:
                        alt_kwargs = dict(kwargs)
                        if fallback:
                            alt_kwargs['impersonate'] = fallback
                        else:
                            alt_kwargs.pop('impersonate', None)
                        response = self.session.request(method, url, **alt_kwargs)
                        if response.cookies:
                            if hasattr(response.cookies, 'get_dict'):
                                cookies_dict = response.cookies.get_dict()
                            elif hasattr(response.cookies, 'items'):
                                cookies_dict = dict(response.cookies.items())
                            else:
                                cookies_dict = dict(response.cookies)
                            self.cookies.update(cookies_dict)
                            self.cookie_manager.save_cookies(self.cookies)
                        return response
                    except Exception:
                        continue
            log.error(f"Request failed: {e}")
            raise


    def get_csrf_token(self, url: Optional[str] = None) -> Optional[str]:
        """Obtain CSRF token using Discourse-friendly methods.

        Strategy:
        1) Try JSON endpoints with XHR headers: /session/csrf.json then /session/csrf
        2) Fallback to parsing meta[name="csrf-token"] from provided URL
        3) Final fallback: parse homepage meta/script
        """
        base = self.base_url.rstrip('/')

        # Common headers to mimic XHR from the site
        xhr_headers = {
            'Referer': base,
        }

        # 1) JSON endpoints
        try:
            for ep in ('session/csrf.json', 'session/csrf'):
                csrf_api = urljoin(base + '/', ep)
                resp = self._make_request('GET', csrf_api, headers=xhr_headers, header_flow='api_json')
                if resp.status_code == 200:
                    token = None
                    # Prefer JSON body
                    try:
                        data = resp.json()
                        token = data.get('csrf') or data.get('csrf_token')
                    except Exception:
                        # Fallback: regex in text
                        try:
                            m = re.search(r'"csrf"\s*:\s*"([^"]+)"', resp.text)
                            if m:
                                token = m.group(1)
                        except Exception:
                            pass
                    if token:
                        self.csrf_token = token
                        return self.csrf_token
        except Exception as e:
            log.debug(f"CSRF JSON endpoint failed: {e}")

        # 2) Parse from provided URL (e.g., topic page)
        target_url = url
        if target_url:
            try:
                response = self._make_request('GET', target_url, headers={'Referer': base, 'Origin': base})
                response.raise_for_status()
                soup = self._parse_html(response.text)
                csrf_meta = soup.find('meta', {'name': 'csrf-token'})
                if csrf_meta:
                    self.csrf_token = csrf_meta.get('content')
                    return self.csrf_token
                for script in soup.find_all('script'):
                    if script.string and 'csrf' in script.string.lower():
                        match = re.search(r'"csrf[_-]?token?"?\s*:\s*"([^"]+)"', script.string, re.IGNORECASE)
                        if match:
                            self.csrf_token = match.group(1)
                            return self.csrf_token
            except Exception as e:
                log.debug(f"Parsing CSRF from target URL failed: {e}")

        # 3) Parse from homepage as last resort
        try:
            response = self._make_request('GET', base, headers={'Referer': base, 'Origin': base})
            response.raise_for_status()
            soup = self._parse_html(response.text)
            csrf_meta = soup.find('meta', {'name': 'csrf-token'})
            if csrf_meta:
                self.csrf_token = csrf_meta.get('content')
                return self.csrf_token
            for script in soup.find_all('script'):
                if script.string and 'csrf' in script.string.lower():
                    match = re.search(r'"csrf[_-]?token?"?\s*:\s*"([^"]+)"', script.string, re.IGNORECASE)
                    if match:
                        self.csrf_token = match.group(1)
                        return self.csrf_token
        except Exception as e:
            log.warning(f"Failed to get CSRF token: {e}")

        return None
    
    def has_valid_auth_cookies(self, require_cf_clearance: bool = False) -> bool:
        """Return True when current cookies satisfy the authentication gate.

        Always verifies both ``_t`` and ``_forum_session``. When
        ``require_cf_clearance`` is True, additionally requires
        ``cf_clearance`` for write-flow safety.
        """
        cookies = self.cookies or {}
        if not (cookies.get('_t') and cookies.get('_forum_session')):
            return False
        if require_cf_clearance and not cookies.get('cf_clearance'):
            return False
        return True

    def is_cloudflare_challenge(self, response) -> bool:
        """Return True when the response indicates a Cloudflare challenge.

        Primary signal: ``cf-mitigated: challenge`` response header.
        Fallback: HTTP 403 with challenge/cloudflare markers in the body
        (CF occasionally omits the header on HTML challenge pages).
        """
        return is_cloudflare_challenge_response(response)

    def check_login_status(self, require_cf_clearance: bool = False) -> bool:
        """Check if user is logged in.

        Primary: /session/current.json (if available) indicates login with user info.
        Fallbacks: if endpoint is missing (404) or blocked, rely on presence of
        both '_t' and '_forum_session' cookies. For write flows
        (``require_cf_clearance=True``), ``cf_clearance`` is also required; missing
        it short-circuits to False regardless of ``/session/current.json`` status.
        """
        has_core_auth = self.has_valid_auth_cookies(require_cf_clearance=False)
        if not has_core_auth:
            log.warning("Missing core auth cookies (_t/_forum_session) during login status check")
            return False

        if require_cf_clearance and not (self.cookies or {}).get('cf_clearance'):
            log.warning("Missing cf_clearance for write-flow login check; refusing write readiness")
            return False
        try:
            session_url = urljoin(self.base_url.rstrip('/') + '/', 'session/current.json')
            headers = {
                'Referer': self.base_url.rstrip('/'),
                'Origin': self.base_url.rstrip('/'),
            }
            response = self._make_request('GET', session_url, headers=headers, header_flow='api_json')

            if response.status_code == 200:
                try:
                    data = response.json()
                    if data.get('user') or data.get('current_user_id'):
                        log.debug("Login status verified via /session/current.json")
                        return has_core_auth
                except Exception:
                    pass
                # 200 但无用户字段，视为未登录
                log.warning(
                    "session/current.json returned 200 without user fields; treating as anonymous"
                )
                return False

            # 若 404 或其他非 200，很多站未开放该端点；退回按 cookie 判断
            if response.status_code in (401, 403):
                # 认证被挡，按 cookie 猜测
                return has_core_auth
            if response.status_code == 404:
                return has_core_auth
            return has_core_auth

        except Exception as e:
            log.warning(f"Login status check failed, falling back to cookie presence: {e}")
            return has_core_auth

    def _get_browser_topic_page(self):
        """惰性创建浏览器会话，供 API 被 Cloudflare 阻断时回退抓取。"""
        if self._browser_topic_page is not None:
            current_thread_id = threading.get_ident()
            if self._browser_topic_page_thread_id == current_thread_id:
                return self._browser_topic_page
            try:
                self._browser_topic_page.quit()
            except Exception:
                pass
            self._browser_topic_page = None
            self._browser_topic_page_thread_id = None
            self._browser_topic_page_cookie_ready = False

        try:
            from browser_factory import create_browser_page
        except Exception as e:
            self._browser_fallback_health = {
                "available": False,
                "reason": self._classify_browser_fallback_error(e),
                "detail": str(e),
            }
            log.warning(f"Browser fallback unavailable: {e}")
            return None

        if cfg.headless:
            log.info("Cloudflare browser fallback forces headed mode", component="api_scraper")

        try:
            page = create_browser_page(
                headless=False,
                proxy=cfg.proxy_server,
                user_data_dir=cfg.user_data_dir,
                locale='zh-CN',
                challenge_config={
                    'challenge_wait_time': 4.0,
                    'challenge_max_retries': 3,
                },
            )
        except Exception as e:
            self._browser_fallback_health = {
                "available": False,
                "reason": self._classify_browser_fallback_error(e),
                "detail": str(e),
            }
            log.error(f"Failed to create browser fallback page: {e}")
            return None

        cookies_path = Path(cfg.user_data_dir) / "cookies.json"
        domain = urlparse(self.base_url).netloc or "linux.do"
        if cookies_path.exists():
            try:
                _raw = json.loads(cookies_path.read_text(encoding="utf-8"))
                if isinstance(_raw, dict):
                    _cookies = [
                        {"name": n, "value": v, "domain": domain, "path": "/"}
                        for n, v in _raw.items()
                        if v is not None and v != ""
                    ]
                elif isinstance(_raw, list):
                    _cookies = _raw
                else:
                    _cookies = []
                _blocked = {"email", "destination_url", "sso_destination_url"}
                _cookies = [c for c in _cookies if c.get("name") not in _blocked]
                if _cookies:
                    page.get(f"https://{domain}")
                    time.sleep(2)
                    page.add_cookies(_cookies)
                    page.get(f"https://{domain}")
                    time.sleep(3)
                    self._browser_topic_page_cookie_ready = True
                else:
                    self._browser_topic_page_cookie_ready = False
            except Exception as e:
                log.warning(f"Failed to load browser fallback cookies: {e}")
        else:
            log.warning(f"Browser fallback cookie file not found: {cookies_path}")

        self._browser_topic_page = page
        self._browser_topic_page_thread_id = threading.get_ident()
        self._browser_fallback_health = {
            "available": True,
            "reason": None,
            "detail": None,
        }
        return self._browser_topic_page

    def browser_fallback_health(self) -> Dict[str, Any]:
        """Return the latest browser fallback availability snapshot."""
        return dict(self._browser_fallback_health)

    @staticmethod
    def _classify_browser_fallback_error(exc: Exception) -> str:
        if "no module named" in str(exc).casefold():
            return "missing_dependency"
        return "create_failed"

    def _fetch_topic_payload_via_browser_session(self, topic_id: int) -> Optional[Dict[str, Any]]:
        """通过浏览器会话请求主题 JSON，复用 challenge 已通过的 cookie/context。"""
        if topic_id <= 0:
            return None

        page = self._get_browser_topic_page()
        if page is None:
            return None

        topic_url = f"{self.base_url}/t/{topic_id}"
        try:
            page.get(topic_url, auto_handle_challenge=True, wait_time=4.0)
            if page.has_human_verification(strict=True):
                page.try_handle_bot_challenge(wait_time=4.0, strict=True)
            if page.has_human_verification(strict=True):
                return {
                    "ok": False,
                    "error": "challenge still active after browser fallback",
                }

            payload = page.run_js(
                f"""
                return (function() {{
                    function htmlToText(html) {{
                        if (!html) return "";
                        const div = document.createElement("div");
                        div.innerHTML = html;
                        return (div.innerText || div.textContent || "").trim();
                    }}

                    try {{
                        const xhr = new XMLHttpRequest();
                        xhr.open("GET", "/t/{topic_id}.json", false);
                        xhr.setRequestHeader("Accept", "application/json");
                        xhr.send(null);

                        if (xhr.status < 200 || xhr.status >= 300) {{
                            return {{
                                ok: false,
                                status: xhr.status,
                                error: (xhr.responseText || "").slice(0, 200)
                            }};
                        }}

                        const data = JSON.parse(xhr.responseText || "{{}}");
                        const stream = (data.post_stream && Array.isArray(data.post_stream.posts))
                            ? data.post_stream.posts
                            : [];
                        const posts = stream.map((post) => {{
                            return {{
                                post_number: parseInt(post.post_number || 0, 10) || 0,
                                user_id: parseInt(post.user_id || 0, 10) || 0,
                                username: (post.username || "").replace(/^@/, "").trim(),
                                content: htmlToText(post.cooked || ""),
                                created_at: (post.created_at || "").trim()
                            }};
                        }}).filter((post) => post.content);

                        return {{
                            ok: true,
                            topic_id: parseInt(data.id || 0, 10) || {topic_id},
                            title: (data.title || "").trim(),
                            posts: posts
                        }};
                    }} catch (e) {{
                        return {{ ok: false, error: String(e) }};
                    }}
                }})();
                """
            )
            return payload if isinstance(payload, dict) else None
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _extract_topic_dom_via_browser(self, topic_id: int) -> Optional[Dict[str, Any]]:
        """当浏览器内 JSON 仍失败时，回退到 DOM 抽取。"""
        page = self._get_browser_topic_page()
        if page is None:
            return None

        try:
            payload = page.run_js(
                """
                return (function() {
                    function getText(node) {
                        return node ? (node.innerText || node.textContent || "").trim() : "";
                    }

                    const postNodes = Array.from(document.querySelectorAll(
                        "article.topic-post[data-post-number], article.onscreen-post[data-post-number]"
                    ));
                    const titleNode =
                        document.querySelector("#topic-title .fancy-title") ||
                        document.querySelector(".fancy-title") ||
                        document.querySelector("h1");

                    let resolvedTopicId = 0;
                    const bodyTopicId = document.body ? document.body.getAttribute("data-topic-id") : "";
                    const titleTopicId = titleNode ? titleNode.getAttribute("data-topic-id") : "";
                    const urlMatch = location.pathname.match(/\\/t\\/[^/]+\\/(\\d+)/);

                    if (bodyTopicId) {
                        resolvedTopicId = parseInt(bodyTopicId, 10) || 0;
                    } else if (titleTopicId) {
                        resolvedTopicId = parseInt(titleTopicId, 10) || 0;
                    } else if (urlMatch) {
                        resolvedTopicId = parseInt(urlMatch[1], 10) || 0;
                    }

                    const posts = postNodes.map((node, index) => {
                        const cooked = node.querySelector(".cooked");
                        const usernameNode =
                            node.querySelector(".topic-meta-data .names .username") ||
                            node.querySelector(".names .username");
                        const timeNode = node.querySelector("time[datetime]");
                        const userIdRaw = node.getAttribute("data-user-id") || "";
                        const postNumberRaw = node.getAttribute("data-post-number") || "";

                        return {
                            index,
                            post_number: parseInt(postNumberRaw, 10) || 0,
                            user_id: parseInt(userIdRaw, 10) || 0,
                            username: getText(usernameNode).replace(/^@/, ""),
                            content: getText(cooked),
                            created_at: timeNode ? (timeNode.getAttribute("datetime") || "") : ""
                        };
                    }).filter(post => post.content);

                    return {
                        topic_id: resolvedTopicId,
                        title: getText(titleNode),
                        posts
                    };
                })();
                """
            )
            if isinstance(payload, dict):
                return payload
        except Exception as e:
            log.warning(f"Browser DOM fallback failed for topic {topic_id}: {e}")
        return None

    def _topic_content_from_browser_payload(
        self,
        topic_id: int,
        payload: Optional[Dict[str, Any]],
    ) -> Optional[TopicContent]:
        """把浏览器 JSON/DOM 负载统一转成 TopicContent。"""
        if not isinstance(payload, dict):
            return None

        posts = payload.get("posts") or []
        posts = sorted(posts, key=lambda item: int(item.get("post_number") or 0) or 0)
        main_post = next(
            (item for item in posts if int(item.get("post_number") or 0) == 1),
            posts[0] if posts else None,
        )
        if not main_post:
            return None

        replies = [
            Reply(
                user_id=int(item.get("user_id") or 0),
                username=(item.get("username") or "").strip(),
                content=(item.get("content") or "").strip(),
                created_at=(item.get("created_at") or "").strip(),
            )
            for item in posts
            if int(item.get("post_number") or 0) > 1 and (item.get("content") or "").strip()
        ]
        return TopicContent(
            topic_id=int(payload.get("topic_id") or 0) or topic_id,
            title=(payload.get("title") or "").strip(),
            content=(main_post.get("content") or "").strip(),
            replies=replies,
            reply_count=len(replies),
            main_author_id=int(main_post.get("user_id") or 0),
            main_author_username=(main_post.get("username") or "").strip(),
        )

    def _fetch_topic_content_via_browser_sync(self, topic_id: int) -> Optional[TopicContent]:
        """Blocking browser-session topic fetch used from a worker thread."""
        payload = self._fetch_topic_payload_via_browser_session(topic_id)
        topic_content = self._topic_content_from_browser_payload(topic_id, payload)
        if topic_content:
            log.info(
                "Fetched topic content via browser-session JSON fallback",
                topic_id=topic_id,
                reply_count=topic_content.reply_count,
                component="api_scraper",
            )
            return topic_content

        if isinstance(payload, dict) and payload:
            log.warning(
                "Browser-session JSON fallback failed; trying DOM fallback",
                topic_id=topic_id,
                error=payload.get("error") or f"HTTP {payload.get('status')}",
                component="api_scraper",
            )

        dom_payload = self._extract_topic_dom_via_browser(topic_id)
        topic_content = self._topic_content_from_browser_payload(topic_id, dom_payload)
        if topic_content:
            log.info(
                "Fetched topic content via browser DOM fallback",
                topic_id=topic_id,
                reply_count=topic_content.reply_count,
                component="api_scraper",
            )
            return topic_content
        return None

    async def _fetch_topic_content_via_browser(self, topic_id: int) -> Optional[TopicContent]:
        """Cloudflare challenge 后自动桥接到浏览器会话抓取主题内容。"""
        return await asyncio.to_thread(
            self._fetch_topic_content_via_browser_sync,
            topic_id,
        )

    def _browser_source_landing_url(
        self, source: MonitorSource, candidates: List[EndpointCandidate]
    ) -> str:
        """Pick the HTML page URL the browser should visit before XHR."""
        for candidate in candidates:
            if candidate.endpoint_type == "html":
                return candidate.url
        if candidates:
            url = candidates[0].url
            return url[:-5] if url.endswith(".json") else url
        return self.base_url

    @staticmethod
    def _compact_diagnostic_text(value: Any, *, limit: int = 160) -> str:
        text = re.sub(r"\s+", " ", str(value or "")).strip()
        if len(text) > limit:
            return text[: limit - 1] + "…"
        return text

    def _browser_page_diagnostic_state(self, page: Any, *, challenge_detected: bool) -> Dict[str, Any]:
        page_url = getattr(page, "current_url", None) or getattr(page, "url", "")
        return {
            "page_url": self._compact_diagnostic_text(page_url, limit=240),
            "page_title": self._compact_diagnostic_text(getattr(page, "title", ""), limit=120),
            "challenge_detected": bool(challenge_detected),
        }

    def _format_browser_xhr_attempts(self, attempts: Any) -> str:
        if not isinstance(attempts, list) or not attempts:
            return "none"
        parts: list[str] = []
        for attempt in attempts[:5]:
            if not isinstance(attempt, dict):
                continue
            path = self._compact_diagnostic_text(attempt.get("path") or "<unknown>", limit=160)
            status = attempt.get("status")
            status_text = self._compact_diagnostic_text(attempt.get("statusText"), limit=80)
            snippet = self._compact_diagnostic_text(attempt.get("snippet"), limit=120)
            item = f"{path} status={status}"
            if status_text:
                item = f"{item} {status_text}"
            if snippet:
                item = f"{item} snippet={snippet}"
            parts.append(item)
        return " | ".join(parts) if parts else "none"

    def _format_browser_source_failure_detail(
        self,
        *,
        payload: Any,
        page: Any,
        challenge_detected: bool,
    ) -> str:
        error = "browser source fallback returned no JSON topics"
        attempts = None
        if isinstance(payload, dict):
            if payload.get("error"):
                error = str(payload.get("error"))
            attempts = payload.get("attempts")
        state = self._browser_page_diagnostic_state(
            page,
            challenge_detected=challenge_detected,
        )
        return (
            f"{error}; "
            f"page_url={state['page_url'] or '<unknown>'}; "
            f"page_title={state['page_title'] or '<unknown>'}; "
            f"challenge_detected={state['challenge_detected']}; "
            f"xhr_attempts={self._format_browser_xhr_attempts(attempts)}"
        )

    def _browser_source_failure_is_blocking(self, *, payload: Any, challenge_detected: bool) -> bool:
        if challenge_detected:
            return True
        if not isinstance(payload, dict):
            return False
        attempts = payload.get("attempts")
        if not isinstance(attempts, list):
            return False
        for attempt in attempts:
            if not isinstance(attempt, dict):
                continue
            try:
                status = int(attempt.get("status") or 0)
            except (TypeError, ValueError):
                status = 0
            if status in (401, 403):
                return True
            snippet = str(attempt.get("snippet") or "").lower()
            if any(token in snippet for token in ("cloudflare", "challenge", "forbidden", "人机验证")):
                return True
        return False

    def _save_browser_cf_diagnostic_screenshot(
        self,
        page: Any,
        *,
        source_key: str,
        reason: str,
    ) -> Optional[str]:
        try:
            CF_DIAGNOSTIC_DIR.mkdir(parents=True, exist_ok=True)
            safe_source = re.sub(r"[^A-Za-z0-9_.-]+", "_", source_key or "source")[:80]
            safe_reason = re.sub(r"[^A-Za-z0-9_.-]+", "_", reason or "blocked")[:80]
            path = CF_DIAGNOSTIC_DIR / f"{int(time.time())}-{safe_source}-{safe_reason}.png"
            path_str = str(path)
            if hasattr(page, "save_screenshot"):
                page.save_screenshot(path_str)
                return path_str
            if hasattr(page, "get_screenshot_as_file"):
                page.get_screenshot_as_file(path_str)
                return path_str
            if hasattr(page, "screenshot"):
                page.screenshot(path=path_str)
                return path_str
        except Exception as exc:  # noqa: BLE001 - diagnostics must not break monitoring
            log.debug(f"Cloudflare diagnostic screenshot failed: {exc}")
        return None

    @staticmethod
    def _run_browser_source_json_xhrs(page: Any, json_paths: List[str]) -> Any:
        return page.run_js(
            f"""
            return (function() {{
                const paths = {json.dumps(json_paths)};
                const attempts = [];
                for (const path of paths) {{
                    try {{
                        const xhr = new XMLHttpRequest();
                        xhr.open("GET", path, false);
                        xhr.setRequestHeader("Accept", "application/json");
                        xhr.send(null);
                        if (xhr.status >= 200 && xhr.status < 300) {{
                            return {{
                                ok: true,
                                path: path,
                                data: JSON.parse(xhr.responseText || "{{}}"),
                                attempts: attempts
                            }};
                        }}
                        attempts.push({{
                            path: path,
                            status: xhr.status,
                            statusText: xhr.statusText || "",
                            snippet: (xhr.responseText || "").slice(0, 300)
                        }});
                    }} catch (e) {{
                        attempts.push({{
                            path: path,
                            status: 0,
                            statusText: "exception",
                            snippet: String(e && e.message ? e.message : e).slice(0, 300)
                        }});
                    }}
                }}
                return {{
                    ok: false,
                    error: "all browser JSON candidates failed",
                    attempts: attempts
                }};
            }})();
            """
        )

    def _retry_browser_source_after_block(
        self,
        page: Any,
        *,
        payload: Any,
        json_paths: List[str],
        challenge_detected: bool,
    ) -> Tuple[Any, bool]:
        if not self._browser_source_failure_is_blocking(
            payload=payload,
            challenge_detected=challenge_detected,
        ):
            return payload, challenge_detected

        try:
            if hasattr(page, "try_handle_bot_challenge"):
                page.try_handle_bot_challenge(wait_time=4.0, strict=True)
        except Exception as exc:  # noqa: BLE001 - fallback diagnostics handle final state
            log.debug(f"Browser source fallback challenge retry handler failed: {exc}")

        try:
            if bool(page.has_human_verification(strict=True)):
                return payload, True
        except Exception:
            pass

        try:
            retry_payload = self._run_browser_source_json_xhrs(page, json_paths)
        except Exception as exc:  # noqa: BLE001 - preserve original diagnostic payload
            log.debug(f"Browser source fallback challenge retry XHR failed: {exc}")
            return payload, challenge_detected
        if isinstance(retry_payload, dict) and retry_payload.get("ok"):
            return retry_payload, False

        try:
            challenge_detected = bool(page.has_human_verification(strict=True))
        except Exception:
            challenge_detected = False
        return retry_payload, challenge_detected

    def _fetch_source_topics_via_browser_session(
        self,
        source: MonitorSource,
        candidates: List[EndpointCandidate],
        site: str,
    ) -> List[Tuple[int, str, str, Optional[int], Optional[str], str]]:
        """Fetch a source list through the browser session after CF blocks HTTP."""
        page = self._get_browser_topic_page()
        if page is None:
            return []

        landing_url = self._browser_source_landing_url(source, candidates)
        json_paths = []
        for candidate in candidates:
            if candidate.endpoint_type != "json":
                continue
            parsed = urlparse(candidate.url)
            path = parsed.path or "/"
            if parsed.query:
                path = f"{path}?{parsed.query}"
            json_paths.append(path)

        try:
            page.get(landing_url, auto_handle_challenge=True, wait_time=4.0)
            if page.has_human_verification(strict=True):
                page.try_handle_bot_challenge(wait_time=4.0, strict=True)
            challenge_detected = page.has_human_verification(strict=True)
            if challenge_detected:
                screenshot_path = self._save_browser_cf_diagnostic_screenshot(
                    page,
                    source_key=source.key,
                    reason="challenge_active",
                )
                detail = self._format_browser_source_failure_detail(
                    payload={"error": "challenge still active after browser source fallback"},
                    page=page,
                    challenge_detected=True,
                )
                if screenshot_path:
                    detail = f"{detail}; screenshot={screenshot_path}"
                self._record_fetch_failure(
                    FetchFailure(
                        category="cloudflare_challenge",
                        detail=detail,
                        url=landing_url,
                        status_code=403,
                    )
                )
                return []

            payload = self._run_browser_source_json_xhrs(page, json_paths)
        except Exception as exc:
            self._record_fetch_failure(classify_exception(exc, url=landing_url))
            log.warning(f"Browser source fallback failed for {source.key}: {exc}")
            return []

        if not isinstance(payload, dict) or not payload.get("ok"):
            challenge_detected = False
            try:
                challenge_detected = bool(page.has_human_verification(strict=True))
            except Exception:
                challenge_detected = False
            payload, challenge_detected = self._retry_browser_source_after_block(
                page,
                payload=payload,
                json_paths=json_paths,
                challenge_detected=challenge_detected,
            )

        if not isinstance(payload, dict) or not payload.get("ok"):
            detail = self._format_browser_source_failure_detail(
                payload=payload,
                page=page,
                challenge_detected=challenge_detected,
            )
            if self._browser_source_failure_is_blocking(
                payload=payload,
                challenge_detected=challenge_detected,
            ):
                screenshot_path = self._save_browser_cf_diagnostic_screenshot(
                    page,
                    source_key=source.key,
                    reason="xhr_blocked",
                )
                if screenshot_path:
                    detail = f"{detail}; screenshot={screenshot_path}"
            self._record_fetch_failure(
                FetchFailure(
                    category="cloudflare_challenge",
                    detail=detail,
                    url=landing_url,
                    status_code=403,
                )
            )
            return []

        data = payload.get("data")
        if not isinstance(data, dict):
            self._record_fetch_failure(
                FetchFailure(
                    category="parse_error",
                    detail="browser source fallback returned non-object JSON",
                    url=landing_url,
                )
            )
            return []

        topics = self._parse_json_topics(data, site)
        if topics:
            self._clear_last_fetch_failure()
            log.info(
                f"Fetched {len(topics)} topics via browser source fallback: {source.key}"
            )
        return topics
    
    def get_latest_topics_api(self) -> List[Dict[str, Any]]:
        """Fetch latest topics using Discourse API."""
        try:
            # Try the Discourse API endpoint first
            api_url = f"{self.base_url}/latest.json"
            response = self._make_request('GET', api_url, header_flow='api_json', headers={'Referer': self.base_url})
            
            if response.status_code == 200:
                data = response.json()
                topics = data.get('topic_list', {}).get('topics', [])
                return topics
                
        except Exception as e:
            log.debug(f"API endpoint failed: {e}")
            
        return []
    
    def get_topics_from_html(self, url: Optional[str] = None) -> List[Tuple[str, str, Optional[int], Optional[str], Optional[int]]]:
        """
        Fallback: scrape topics from HTML when API is not available.
        
        Args:
            url: Optional specific URL to scrape. If None, uses base_url.
            
        Returns:
            List of tuples: (title, url, topic_id, created_at, author_user_id)
            Note: HTML parsing cannot reliably extract topic_id, created_at, or author_user_id,
                  so these will be None or extracted from URL when possible.
        """
        try:
            target_url = url if url else self.base_url
            response = self._make_request('GET', target_url)

            # Gracefully handle 403 before raise_for_status so non-CF 403s
            # don't produce an opaque HTTPError that gets lost in the generic
            # except block.
            if response.status_code in (401, 403):
                failure = classify_http_response(response, url=target_url)
                if failure is not None:
                    self._record_fetch_failure(failure)
                log.warning(
                    f"HTML scrape returned {response.status_code}, "
                    f"likely blocked by Cloudflare or rate limiting"
                )
                return []

            response.raise_for_status()
            
            soup = self._parse_html(response.text)
            topics = []
            
            # Look for topic links in various selectors
            selectors = [
                'a.raw-topic-link',
                'a.title',
                'a[href*="/t/"]',
                '.topic-list a[href*="/t/"]',
                '#topic-list a[href*="/t/"]'
            ]
            
            for selector in selectors:
                links = soup.select(selector)
                if links:
                    log.debug(f"Found {len(links)} links with selector: {selector}")
                    break
            else:
                # Fallback to all links containing /t/
                links = soup.find_all('a', href=re.compile(r'/t/'))
                log.debug(f"Fallback: found {len(links)} topic links")
            
            for link in links:
                try:
                    href = link.get('href')
                    title = link.get_text(strip=True)
                    
                    if not href or not title:
                        continue
                        
                    # Skip obvious non-topic links
                    if not re.search(r'/t/[^/]+/\d+', href):
                        continue
                        
                    # Clean and validate title
                    title = sanitize_title(title)
                    if not title or len(title) < 6:
                        continue
                        
                    # Convert relative URLs to absolute
                    if href.startswith('/'):
                        full_url = self.base_url + href
                    else:
                        full_url = href
                        
                    # Validate URL
                    full_url = validate_url(full_url, allowed_domains=['linux.do'])
                    
                    # Try to extract topic_id from URL
                    topic_id = None
                    topic_id_match = re.search(r'/t/[^/]+/(\d+)', full_url)
                    if topic_id_match:
                        topic_id = int(topic_id_match.group(1))
                    
                    # HTML抓取无法获取created_at和author_user_id，使用None
                    topics.append((title, full_url, topic_id, None, None))
                    
                except (ValidationError, Exception):
                    continue
                    
            return topics

        except CloudflareChallengeError as exc:
            target_url = url or self.base_url
            self._record_fetch_failure(classify_exception(exc, url=target_url))
            log.warning(
                "Cloudflare challenge detected during HTML scrape, "
                "cookie refresh may be needed"
            )
            return []
        except Exception as e:
            log.error(f"Failed to scrape HTML from {url if url else 'base_url'}: {e}")
            return []

    async def fetch_topic_content(
        self,
        topic_id: int,
        *,
        max_replies: int | None = None,
    ) -> Optional[TopicContent]:
        """
        Fetch complete topic content including the main post and all replies.
        
        Args:
            topic_id: The ID of the topic to fetch
            
        Returns:
            TopicContent object with topic details and replies, or None if failed
        """
        api_url = f"{self.base_url}/t/{topic_id}.json"
        try:
            # Add human-like delay
            await self._human_pause(200, 500)
            
            # Fetch topic details using Discourse API with retry mechanism
            response = await self._retry_request(
                'GET',
                api_url,
                header_flow='api_json',
                headers={'Referer': f"{self.base_url}/t/{topic_id}"},
            )
            
            if not response or response.status_code != 200:
                log.warning(
                    f"Failed to fetch topic {topic_id}: HTTP {response.status_code if response else 'No response'}"
                )
                if response and (self.is_cloudflare_challenge(response) or response.status_code == 503):
                    return await self._fetch_topic_content_via_browser(topic_id)
                return None
                
            data = response.json()
            
            # Extract topic information
            title = data.get('title', '')
            topic_id = data.get('id', topic_id)
            
            # Get the main post content (first post)
            posts_stream = data.get('post_stream', {})
            posts = posts_stream.get('posts', [])
            
            if not posts:
                log.warning(f"No posts found for topic {topic_id}")
                return None
                
            # First post is the main topic content
            main_post = posts[0]
            content_html = main_post.get('cooked', '')  # raw HTML for link extraction
            main_author_id = int(main_post.get('user_id') or 0)
            main_author_username = (main_post.get('username') or '').strip()

            # Convert HTML to plain text for content
            if content_html:
                soup = self._parse_html(content_html)
                content = soup.get_text(strip=True)
            else:
                content = ""
            
            # Get all replies (excluding the first post which is the main content)
            replies = []
            for post in posts[1:]:  # Skip first post (main content)
                try:
                    reply = self._parse_post_to_reply(post)
                    if reply:
                        replies.append(reply)
                except Exception as e:
                    log.debug(f"Failed to parse reply in topic {topic_id}: {e}")
                    continue
            
            # Check if there are more posts to fetch (pagination)
            stream = posts_stream.get('stream', [])
            loaded_posts = len(posts)
            total_posts = len(stream)
            
            if loaded_posts < total_posts and (max_replies is None or len(replies) < max_replies):
                # Fetch remaining posts
                remaining_replies = await self._fetch_remaining_posts(
                    topic_id,
                    posts,
                    stream,
                    max_replies=max_replies,
                    loaded_reply_count=len(replies),
                )
                replies.extend(remaining_replies)
            
            reply_count = len(replies)
            
            log.info(f"Successfully fetched topic {topic_id}: '{title}' with {reply_count} replies")
            
            return TopicContent(
                topic_id=topic_id,
                title=title,
                content=content,
                replies=replies,
                reply_count=reply_count,
                main_author_id=main_author_id,
                main_author_username=main_author_username,
                content_html=content_html,
            )
            
        except CloudflareChallengeError:
            log.warning(
                "Cloudflare challenge detected during topic API fetch; switching to browser fallback",
                topic_id=topic_id,
                url=api_url,
                component="api_scraper",
            )
            return await self._fetch_topic_content_via_browser(topic_id)
        except Exception as e:
            log.error(f"Failed to fetch topic content for {topic_id}: {e}")
            return None
    
    async def fetch_topic_replies(self, topic_id: int) -> List[Reply]:
        """
        Fetch all replies for a specific topic.
        
        Args:
            topic_id: The ID of the topic
            
        Returns:
            List of Reply objects
        """
        topic_content = await self.fetch_topic_content(topic_id)
        if topic_content:
            return topic_content.replies
        return []
    
    def _parse_post_to_reply(self, post: Dict[str, Any]) -> Optional[Reply]:
        """
        Parse a post dictionary into a Reply object.
        
        Args:
            post: Post data from Discourse API
            
        Returns:
            Reply object or None if parsing fails
        """
        try:
            user_id = post.get('user_id')
            username = post.get('username', '')
            created_at = post.get('created_at', '')
            cooked_content = post.get('cooked', '')
            
            if not user_id or not username:
                return None
            
            # Convert HTML content to plain text
            content = ''
            if cooked_content:
                soup = self._parse_html(cooked_content)
                content = soup.get_text(strip=True)
            
            return Reply(
                user_id=user_id,
                username=username,
                content=content,
                created_at=created_at
            )
            
        except Exception as e:
            log.debug(f"Failed to parse post to reply: {e}")
            return None
    
    async def _fetch_remaining_posts(
        self,
        topic_id: int,
        existing_posts: List[Dict],
        stream: List[int],
        *,
        max_replies: int | None = None,
        loaded_reply_count: int = 0,
    ) -> List[Reply]:
        """
        Fetch remaining posts that weren't included in the initial response.
        
        Args:
            topic_id: The topic ID
            existing_posts: Posts already fetched
            stream: List of all post IDs in the topic
            
        Returns:
            List of additional Reply objects
        """
        replies = []
        existing_post_ids = {post.get('id') for post in existing_posts}
        missing_post_ids = [post_id for post_id in stream if post_id not in existing_post_ids]
        if max_replies is not None:
            remaining_slots = max(0, int(max_replies) - int(loaded_reply_count))
            missing_post_ids = missing_post_ids[:remaining_slots]
        
        if not missing_post_ids:
            return replies
        
        log.debug(f"Fetching {len(missing_post_ids)} additional posts for topic {topic_id}")
        
        # Discourse API allows fetching specific posts
        # We'll fetch them in batches to avoid overwhelming the server
        batch_size = 20  # Reasonable batch size
        
        for i in range(0, len(missing_post_ids), batch_size):
            batch_ids = missing_post_ids[i:i + batch_size]
            
            try:
                # Add delay between batches
                if i > 0:
                    await self._human_pause(300, 800)
                
                # Fetch posts by IDs with retry mechanism
                post_ids_str = ','.join(map(str, batch_ids))
                api_url = f"{self.base_url}/t/{topic_id}/posts.json?post_ids[]={post_ids_str}"
                
                response = await self._retry_request(
                    'GET',
                    api_url,
                    header_flow='api_json',
                    headers={'Referer': f"{self.base_url}/t/{topic_id}"},
                )
                
                if response and response.status_code == 200:
                    data = response.json()
                    posts = data.get('post_stream', {}).get('posts', [])
                    
                    for post in posts:
                        # Skip the first post (main content) if it appears in batches
                        if post.get('post_number', 0) == 1:
                            continue
                            
                        reply = self._parse_post_to_reply(post)
                        if reply:
                            replies.append(reply)
                            if max_replies is not None and len(replies) + int(loaded_reply_count) >= int(max_replies):
                                break
                            
                else:
                    log.warning(f"Failed to fetch post batch for topic {topic_id}: HTTP {response.status_code if response else 'No response'}")
                    
            except Exception as e:
                log.warning(f"Failed to fetch post batch for topic {topic_id}: {e}")
                continue
        
        log.debug(f"Fetched {len(replies)} additional replies for topic {topic_id}")
        return replies
    
    async def _retry_request(self, method: str, url: str, max_retries: int = 3, **kwargs) -> Optional[requests.Response]:
        """
        Make HTTP request with retry mechanism.
        
        Args:
            method: HTTP method
            url: Request URL
            max_retries: Maximum number of retry attempts
            **kwargs: Additional request parameters
            
        Returns:
            Response object or None if all retries failed
        """
        for attempt in range(max_retries + 1):
            try:
                if attempt > 0:
                    # Exponential backoff
                    delay = min(2 ** attempt, 10)  # Cap at 10 seconds
                    await asyncio.sleep(delay)
                    log.debug(f"Retrying request (attempt {attempt + 1}/{max_retries + 1}): {url}")
                
                response = self._make_request(method, url, **kwargs)
                
                # Consider 2xx status codes as success
                if 200 <= response.status_code < 300:
                    return response
                elif response.status_code == 429:  # Rate limited
                    log.warning(f"Rate limited, waiting before retry: {url}")
                    if attempt == max_retries:
                        return response  # Return the rate limited response after all retries
                    await asyncio.sleep(5)
                    continue
                else:
                    log.warning(f"Request failed with status {response.status_code}: {url}")
                    if attempt == max_retries:
                        return response  # Return the last response even if failed
                    
            except CloudflareChallengeError:
                raise
            except Exception as e:
                log.warning(f"Request attempt {attempt + 1} failed: {e}")
                if attempt == max_retries:
                    log.error(f"All retry attempts failed for: {url}")
                    return None
                    
        return None

    def fetch_source_topics(self, source: MonitorSource) -> Tuple[List[Tuple[int, str, str, Optional[int], Optional[str], str]], str]:
        """
        Fetch topics from a specific source with JSON/HTML fallback strategy.
        
        This function implements the unified 6-tuple output format for multi-source monitoring.
        It tries JSON API endpoints first, then falls back to HTML parsing if JSON fails.
        
        Args:
            source: MonitorSource object specifying what to fetch
            
        Returns:
            Tuple of (topics_list, fetch_method):
            - topics_list: List of 6-tuples: (topic_id, url, title, author_user_id, created_at, site)
              - topic_id: Discourse topic ID (int)
              - url: Full URL to the topic (str)
              - title: Topic title (str)
              - author_user_id: Original poster's user ID (Optional[int], None if unavailable)
              - created_at: Topic creation timestamp (Optional[str], None if unavailable)
              - site: Site identifier, e.g., "linux.do" (str)
            - fetch_method: Method used to fetch ("json", "html", or "failed")
            
        Examples:
            >>> source = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
            >>> topics, method = client.fetch_source_topics(source)
            >>> topics[0]
            (12345, "https://linux.do/t/example/12345", "Example Topic", 42, "2024-01-01T00:00:00Z", "linux.do")
            >>> method
            "json"
        """
        site = urlparse(self.base_url).netloc or "linux.do"
        topics = []
        fetch_method = "failed"
        self._clear_last_fetch_failure()
        
        # Build candidate URLs with priority order
        candidates = build_candidate_urls(source, self.base_url)
        
        log.debug(f"Fetching topics for source '{source.key}' with {len(candidates)} candidate endpoints")
        
        # Try each candidate endpoint in priority order
        for candidate in candidates:
            try:
                if candidate.endpoint_type == "json":
                    # Try JSON API endpoint
                    log.debug(f"Trying JSON endpoint: {candidate.url}")
                    response = self._make_request('GET', candidate.url)
                    
                    if response.status_code == 200:
                        try:
                            data = response.json()
                            topics = self._parse_json_topics(data, site)
                            
                            if topics:
                                fetch_method = "json"
                                log.info(f"Successfully fetched {len(topics)} topics from JSON endpoint: {candidate.url}")
                                self._clear_last_fetch_failure()
                                return topics, fetch_method
                            else:
                                log.debug(f"JSON endpoint returned no topics: {candidate.url}")
                                
                        except (json.JSONDecodeError, KeyError) as e:
                            log.debug(f"Failed to parse JSON from {candidate.url}: {e}")
                            self._record_fetch_failure(classify_exception(e, url=candidate.url))
                            continue
                    else:
                        failure = classify_http_response(response, url=candidate.url)
                        if failure is not None:
                            self._record_fetch_failure(failure)
                        log.debug(f"JSON endpoint returned status {response.status_code}: {candidate.url}")
                        
                elif candidate.endpoint_type == "html":
                    # Try HTML parsing
                    log.debug(f"Trying HTML endpoint: {candidate.url}")
                    html_topics = self.get_topics_from_html(candidate.url)
                    
                    if html_topics:
                        # Convert HTML format to 6-tuple format
                        topics = self._convert_html_to_6tuple(html_topics, site)
                        
                        if topics:
                            fetch_method = "html"
                            log.info(f"Successfully fetched {len(topics)} topics from HTML endpoint: {candidate.url}")
                            self._clear_last_fetch_failure()
                            return topics, fetch_method
                        else:
                            log.debug(f"HTML endpoint returned no valid topics: {candidate.url}")
                    else:
                        log.debug(f"HTML endpoint returned no topics: {candidate.url}")
                        
            except Exception as e:
                if "challenge" in str(e).lower() or "cloudflare" in str(e).lower():
                    log.warning(f"Cloudflare challenge blocked fetch from {candidate.url}: {e}")
                else:
                    log.debug(f"Failed to fetch from {candidate.url}: {e}")
                self._record_fetch_failure(classify_exception(e, url=candidate.url))
                continue
        
        failure = self.last_fetch_failure()
        if failure is not None and failure.category == "cloudflare_challenge":
            browser_topics = self._fetch_source_topics_via_browser_session(
                source, candidates, site
            )
            if browser_topics:
                return browser_topics, "browser"

        # If all candidates failed
        log.warning(f"All {len(candidates)} candidate endpoints failed for source '{source.key}'")
        return [], fetch_method
    
    def _parse_json_topics(self, data: Dict[str, Any], site: str) -> List[Tuple[int, str, str, Optional[int], Optional[str], str]]:
        """
        Parse JSON API response into 6-tuple format.
        
        Args:
            data: JSON response data from Discourse API
            site: Site identifier
            
        Returns:
            List of 6-tuples: (topic_id, url, title, author_user_id, created_at, site)
        """
        topics = []
        
        # Extract topics from various possible JSON structures
        topic_list = data.get('topic_list', {}).get('topics', [])
        
        if not topic_list:
            # Try alternative structure
            topic_list = data.get('topics', [])
        
        for topic in topic_list:
            try:
                topic_id = topic.get('id')
                title = topic.get('title', '').strip()
                slug = topic.get('slug', '')
                created_at = topic.get('created_at')
                
                if not topic_id or not title:
                    continue
                
                # Extract author user_id
                author_user_id = None
                posters = topic.get('posters', [])
                
                # Look for original poster
                for poster in posters:
                    description = poster.get('description', '')
                    if description and '原始发帖人' in description:
                        user_id = poster.get('user_id')
                        if user_id:
                            author_user_id = user_id
                            break
                
                # Fallback to first valid poster
                if not author_user_id and posters:
                    for poster in posters:
                        user_id = poster.get('user_id')
                        if user_id:
                            author_user_id = user_id
                            break
                
                # Construct URL
                if slug:
                    url = f"{self.base_url}/t/{slug}/{topic_id}"
                else:
                    url = f"{self.base_url}/t/{topic_id}"
                
                # Validate and clean title
                title = sanitize_title(title)
                if not title or len(title) < 6:
                    continue
                
                # Validate URL
                url = validate_url(url, allowed_domains=['linux.do'])
                
                # Add to results as 6-tuple
                topics.append((topic_id, url, title, author_user_id, created_at, site))
                
            except (ValidationError, Exception) as e:
                log.debug(f"Failed to parse topic from JSON: {e}")
                continue
        
        return topics
    
    def _convert_html_to_6tuple(
        self, 
        html_topics: List[Tuple[str, str, Optional[int], Optional[str], Optional[int]]], 
        site: str
    ) -> List[Tuple[int, str, str, Optional[int], Optional[str], str]]:
        """
        Convert HTML parsing results to 6-tuple format.
        
        Args:
            html_topics: List of tuples from get_topics_from_html: (title, url, topic_id, created_at, author_user_id)
            site: Site identifier
            
        Returns:
            List of 6-tuples: (topic_id, url, title, author_user_id, created_at, site)
            Note: topic_id will be 0 if not extractable from URL
        """
        topics = []
        
        for html_topic in html_topics:
            try:
                title, url, topic_id, created_at, author_user_id = html_topic
                
                # If topic_id wasn't extracted, try one more time from URL
                if topic_id is None:
                    topic_id_match = re.search(r'/t/[^/]+/(\d+)', url)
                    if topic_id_match:
                        topic_id = int(topic_id_match.group(1))
                    else:
                        # Use 0 as placeholder if we can't extract topic_id
                        # This allows the topic to be processed but may cause issues downstream
                        log.warning(f"Could not extract topic_id from URL: {url}")
                        topic_id = 0
                
                # Reorder to 6-tuple format: (topic_id, url, title, author_user_id, created_at, site)
                topics.append((topic_id, url, title, author_user_id, created_at, site))
                
            except Exception as e:
                log.debug(f"Failed to convert HTML topic to 6-tuple: {e}")
                continue
        
        return topics

    def close(self):
        """Close the session."""
        if self.session:
            self.session.close()
        if self._browser_topic_page:
            try:
                self._browser_topic_page.quit()
            except Exception:
                pass
            self._browser_topic_page = None
            self._browser_topic_page_thread_id = None


def aggregate_sources(
    sources: List[MonitorSource],
    client: LinuxDoAPIClient,
    max_items: int
) -> List[Tuple[int, str, str, Optional[int], Optional[str], str]]:
    """
    Aggregate topics from multiple sources with deduplication, sorting, and truncation.
    
    This function implements the core multi-source aggregation logic:
    1. Fetch topics from each source
    2. Deduplicate by topic_id
    3. Sort by created_at (descending)
    4. Apply max_items truncation
    
    Args:
        sources: List of MonitorSource objects to fetch from
        client: LinuxDoAPIClient instance for making requests
        max_items: Maximum number of topics to return after aggregation
        
    Returns:
        List of 6-tuples: (topic_id, url, title, author_user_id, created_at, site)
        Sorted by created_at (descending), deduplicated by topic_id, truncated to max_items
        
    Examples:
        >>> sources = [
        ...     MonitorSource(key="latest", type="latest", value=None, interval_minutes=10),
        ...     MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=15)
        ... ]
        >>> client = LinuxDoAPIClient()
        >>> topics = aggregate_sources(sources, client, max_items=50)
        >>> len(topics) <= 50
        True
    """
    try:
        from .structured_logging import log_source_fetch_result, log_aggregation_result
    except ImportError:
        log_source_fetch_result = None
        log_aggregation_result = None
    
    if not sources:
        log.debug("No sources provided for aggregation")
        return []
    
    log.info(f"Aggregating topics from {len(sources)} sources with max_items={max_items}")
    
    # Step 1: Fetch topics from all sources
    all_topics: List[Tuple[int, str, str, Optional[int], Optional[str], str]] = []
    source_stats = {}  # Track detailed stats per source
    
    for source in sources:
        try:
            log.debug(f"Fetching topics from source: {source.key}")
            source_topics, fetch_method = client.fetch_source_topics(source)
            
            items_count = len(source_topics)
            source_stats[source.key] = {
                'method': fetch_method,
                'count': items_count
            }
            
            all_topics.extend(source_topics)
            
            # Structured logging for each source
            if log_source_fetch_result:
                if items_count > 0:
                    log_source_fetch_result(
                        source_key=source.key,
                        method=fetch_method,
                        items_count=items_count
                    )
                else:
                    log_source_fetch_result(
                        source_key=source.key,
                        method=fetch_method,
                        items_count=0,
                        skip_reason="no_topics_found"
                    )
            
            log.info(f"Source '{source.key}' returned {items_count} topics via {fetch_method}")
            
        except Exception as e:
            log.error(f"Failed to fetch topics from source '{source.key}': {e}")
            source_stats[source.key] = {
                'method': 'failed',
                'count': 0
            }
            
            # Structured logging for failed source
            if log_source_fetch_result:
                log_source_fetch_result(
                    source_key=source.key,
                    method='failed',
                    items_count=0,
                    skip_reason=f"exception: {str(e)[:100]}"
                )
            continue
    
    total_fetched = len(all_topics)
    
    if not all_topics:
        log.warning("No topics fetched from any source")
        
        # Log aggregation result even if empty
        if log_aggregation_result:
            log_aggregation_result(
                total_sources=len(sources),
                total_fetched=0,
                deduplicated_count=0,
                final_count=0,
                truncated_count=0,
                source_stats=source_stats
            )
        
        return []
    
    log.info(f"Total topics fetched before deduplication: {total_fetched}")
    
    # Step 2: Deduplicate by topic_id
    # Use a dict to keep the first occurrence of each topic_id
    seen_ids: Dict[int, Tuple[int, str, str, Optional[int], Optional[str], str]] = {}
    invalid_count = 0
    
    for topic in all_topics:
        topic_id = topic[0]
        
        # Skip topics with invalid topic_id (0 or None)
        if not topic_id or topic_id == 0:
            log.debug(f"Skipping topic with invalid topic_id: {topic}")
            invalid_count += 1
            continue
        
        # Keep first occurrence (or you could implement logic to keep the "best" one)
        if topic_id not in seen_ids:
            seen_ids[topic_id] = topic
        else:
            log.debug(f"Duplicate topic_id {topic_id} detected, keeping first occurrence")
    
    deduplicated_topics = list(seen_ids.values())
    duplicates_removed = total_fetched - len(deduplicated_topics) - invalid_count
    
    log.info(f"After deduplication: {len(deduplicated_topics)} topics ({duplicates_removed} duplicates removed, {invalid_count} invalid)")
    
    # Step 3: Sort by created_at (descending)
    # Topics with created_at should come first, sorted by timestamp descending
    # Topics without created_at should come last, maintaining their relative order
    
    # Separate topics with and without created_at
    topics_with_date = [t for t in deduplicated_topics if t[4] is not None]
    topics_without_date = [t for t in deduplicated_topics if t[4] is None]
    
    # Sort topics with created_at by timestamp descending
    topics_with_date.sort(key=lambda t: t[4], reverse=True)
    
    # Combine: topics with date first, then topics without date
    sorted_topics = topics_with_date + topics_without_date
    
    log.debug(f"Topics sorted by created_at (descending)")
    
    # Step 4: Apply max_items truncation
    truncated_count = 0
    if max_items > 0 and len(sorted_topics) > max_items:
        truncated_count = len(sorted_topics) - max_items
        sorted_topics = sorted_topics[:max_items]
        log.info(f"Truncated to {max_items} topics ({truncated_count} topics removed)")
    else:
        log.info(f"No truncation needed ({len(sorted_topics)} <= {max_items})")
    
    # Log final aggregation statistics
    if log_aggregation_result:
        log_aggregation_result(
            total_sources=len(sources),
            total_fetched=total_fetched,
            deduplicated_count=len(deduplicated_topics),
            final_count=len(sorted_topics),
            truncated_count=truncated_count,
            source_stats=source_stats
        )
    
    log.info(f"Aggregation complete: {len(sorted_topics)} topics returned")
    
    return sorted_topics


async def scrape_home_titles() -> List[Tuple[str, str]]:
    """
    Main scraping function using API + curl_cffi approach.
    
    Supports multi-source monitoring when LINUXDO_MONITOR_SOURCES is configured.
    Falls back to legacy /latest.json behavior when not configured.
    
    Returns:
        List of tuples in format: (title, url, topic_id, created_at, author_user_id)
        This matches the expected format from LinuxDoSite.get_latest_posts()
    """
    client = LinuxDoAPIClient()
    
    try:
        # Get CSRF token first
        await client._human_pause(100, 300)
        client.get_csrf_token()
        
        # Check login status
        if not client.check_login_status():
            log.warning("User not logged in. Please run login command first.")
            return []
        
        log.info("User is logged in, proceeding with scraping")
        
        # Check if multi-source monitoring is configured
        if cfg.monitor_sources_raw and cfg.monitor_sources_raw.strip():
            log.info("Multi-source monitoring enabled, using aggregation logic")
            return await _scrape_with_multi_source(client)
        else:
            log.debug("Multi-source monitoring not configured, using legacy behavior")
            return await _scrape_legacy(client)
            
    except Exception as e:
        log.error(f"Scraping failed: {e}")
        return []
        
    finally:
        client.close()


async def _scrape_with_multi_source(client: LinuxDoAPIClient) -> List[Tuple[str, str]]:
    """
    Scrape using multi-source aggregation logic.
    
    Args:
        client: LinuxDoAPIClient instance
        
    Returns:
        List of tuples: (title, url, topic_id, created_at, author_user_id)
    """
    from .monitor_source_parser import parse_sources, parse_intervals
    
    # Parse sources
    sources = parse_sources(cfg.monitor_sources_raw)
    
    if not sources:
        log.warning("No valid sources parsed from LINUXDO_MONITOR_SOURCES, falling back to legacy behavior")
        return await _scrape_legacy(client)
    
    # Parse intervals if configured and update sources
    if cfg.source_intervals_raw and cfg.source_intervals_raw.strip():
        sources = parse_intervals(cfg.source_intervals_raw, sources)
    
    # Use configured max_items or default
    max_items = cfg.linuxdo_max_new_items_per_run if cfg.linuxdo_max_new_items_per_run > 0 else cfg.max_new_items_per_run
    
    log.info(f"Aggregating from {len(sources)} sources with max_items={max_items}")
    
    # Aggregate topics from all sources
    # Returns 6-tuple: (topic_id, url, title, author_user_id, created_at, site)
    aggregated_topics = aggregate_sources(sources, client, max_items)
    
    # Convert 6-tuple format to expected 5-tuple format: (title, url, topic_id, created_at, author_user_id)
    # 6-tuple: (topic_id, url, title, author_user_id, created_at, site)
    # 5-tuple: (title, url, topic_id, created_at, author_user_id)
    topics = []
    for topic_id, url, title, author_user_id, created_at, site in aggregated_topics:
        topics.append((title, url, topic_id, created_at, author_user_id))
    
    log.info(f"Multi-source aggregation returned {len(topics)} topics")
    return topics


async def _scrape_legacy(client: LinuxDoAPIClient) -> List[Tuple[str, str]]:
    """
    Legacy scraping behavior using /latest.json endpoint.
    
    Args:
        client: LinuxDoAPIClient instance
        
    Returns:
        List of tuples: (title, url, topic_id, created_at, author_user_id)
    """
    # Try API first
    await client._human_pause(200, 500)
    topics_data = client.get_latest_topics_api()
    
    if topics_data:
        log.info(f"Successfully fetched {len(topics_data)} topics via API")
        topics = []
        
        for topic in topics_data:
            try:
                title = topic.get('title', '').strip()
                topic_id = topic.get('id')
                slug = topic.get('slug', '')
                created_at = topic.get('created_at')  # 帖子的实际创建时间
                
                # 提取原始发帖人的user_id
                author_user_id = None
                posters = topic.get('posters', [])
                
                # 查找包含"原始发帖人"的描述（包括组合描述如"原始发帖人、最新发帖人"）
                for poster in posters:
                    description = poster.get('description', '')
                    if description and '原始发帖人' in description:
                        user_id = poster.get('user_id')
                        if user_id:  # 确保user_id存在且不为None
                            author_user_id = user_id
                            break
                
                # 如果没找到原始发帖人，尝试使用第一个有效的poster作为备选
                if not author_user_id and posters:
                    for poster in posters:
                        user_id = poster.get('user_id')
                        if user_id:  # 找第一个有user_id的poster
                            author_user_id = user_id
                            log.debug(f"Topic {topic_id}: Using first valid poster as author (description: {poster.get('description', 'Unknown')})")
                            break
                
                # 如果还是没找到，记录警告（这种情况很少见）
                if not author_user_id and posters:
                    log.warning(f"Topic {topic_id}: No valid user_id found in {len(posters)} posters")
                elif not author_user_id:
                    log.debug(f"Topic {topic_id}: No posters data available")
                
                # 屏蔽特定用户的帖子
                blocked_users = [1]  # user_id为1通常是管理员，可以通过环境变量配置更多
                blocked_users_env = os.getenv('BLOCKED_USER_IDS', '1')
                if blocked_users_env:
                    try:
                        blocked_users = [int(uid.strip()) for uid in blocked_users_env.split(',') if uid.strip()]
                    except ValueError:
                        log.warning(f"Invalid BLOCKED_USER_IDS format: {blocked_users_env}, using default [1]")
                        blocked_users = [1]
                
                if author_user_id in blocked_users:
                    log.debug(f"Topic {topic_id}: Skipping blocked user post (user_id: {author_user_id})")
                    continue
                
                if not title or not topic_id:
                    continue
                    
                # Construct URL
                if slug:
                    url = f"{client.base_url}/t/{slug}/{topic_id}"
                else:
                    url = f"{client.base_url}/t/{topic_id}"
                
                # Validate and clean
                title = sanitize_title(title)
                if not title or len(title) < 6:
                    continue
                    
                url = validate_url(url, allowed_domains=['linux.do'])
                # 返回包含topic_id、created_at和author_user_id的元组
                topics.append((title, url, topic_id, created_at, author_user_id))
                
            except (ValidationError, Exception):
                continue
                
        # Apply limits
        if cfg.max_new_items_per_run and len(topics) > cfg.max_new_items_per_run:
            topics = topics[:cfg.max_new_items_per_run]
            
        return topics
    
    else:
        # Fallback to HTML scraping
        log.info("API not available, falling back to HTML scraping")
        await client._human_pause(300, 700)
        topics = client.get_topics_from_html()
        
        # Apply limits
        if cfg.max_new_items_per_run and len(topics) > cfg.max_new_items_per_run:
            topics = topics[:cfg.max_new_items_per_run]
            
        log.info(f"Scraped {len(topics)} topics via HTML parsing")
        return topics


async def login_interactive(clear: bool = False, open_browser: bool = False) -> None:
    """Interactive login using curl_cffi session.

    Args:
        clear: Clear saved cookies before starting, avoid using stale cookies.
        open_browser: Open login page in default browser to assist manual login.
    """
    if clear:
        try:
            CookieManager().clear_cookies()
            log.info("Cleared saved cookies before login flow")
        except Exception as _:
            pass

    client = LinuxDoAPIClient()
    
    try:
        # Get the login page to establish session
        login_url = f"{client.base_url}/login"
        response = client._make_request('GET', login_url)
        
        if response.status_code == 200:
            log.info("Login page loaded successfully")
            log.info("Please complete login in your browser using the same session cookies")
            log.info("You can:")
            log.info("1. Use browser developer tools to copy cookies")
            log.info("2. Or use a browser extension to export cookies")
            log.info("3. Then update your session cookies in the configuration")
            if open_browser:
                try:
                    import webbrowser
                    webbrowser.open(login_url)
                    log.info("Opened login page in default browser")
                except Exception as e:
                    log.warning(f"Failed to open browser automatically: {e}")
            
            # Try to extract any useful information
            soup = client._parse_html(response.text)
            csrf_meta = soup.find('meta', {'name': 'csrf-token'})
            if csrf_meta:
                log.info(f"CSRF token found: {csrf_meta.get('content')[:20]}...")
                
        else:
            log.error(f"Failed to load login page: {response.status_code}")
            
    except Exception as e:
        log.error(f"Login process failed: {e}")
        
    finally:
        client.close()
