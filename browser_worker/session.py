"""Credential-contained browser context request helpers."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .models import FailureCategory

logger = logging.getLogger(__name__)

# Discourse session markers (names only; never log values).
_FORUM_AUTH_COOKIE_NAMES = frozenset({"_t", "_forum_session"})
_CF_COOKIE_NAMES = frozenset({"cf_clearance"})

# Narrow dead-browser markers. Ordinary network errors (e.g. socket hang up on
# a fetch) are classified as FetchFailure at the fetch layer and must NOT
# trigger a context relaunch.
_DEAD_CONTEXT_MESSAGE_MARKERS = (
    "target page, context or browser has been closed",
    "connection closed",
    "browser has been closed",
)


def _is_context_dead_error(exc: BaseException) -> bool:
    """True when an exception indicates the browser context/connection died.

    Matches by type name and message instead of importing playwright internals
    because the cloakbrowser wrapper may re-export different error classes.
    """

    if isinstance(exc, BrowserSession.FetchFailure):
        return False
    if "TargetClosedError" in type(exc).__name__:
        return True
    message = str(exc).lower()
    return any(marker in message for marker in _DEAD_CONTEXT_MESSAGE_MARKERS)


def _linuxdo_cookie_names(cookies: Iterable[Any]) -> set[str]:
    names: set[str] = set()
    for item in cookies:
        if isinstance(item, dict):
            name = item.get("name")
            domain = str(item.get("domain") or item.get("host_key") or "")
        else:
            name = getattr(item, "name", None)
            domain = str(getattr(item, "domain", "") or "")
        if not isinstance(name, str) or not name:
            continue
        # Playwright cookies always have domain; tolerate missing domain in fakes.
        if domain and "linux.do" not in domain:
            continue
        names.add(name)
    return names


def _dedupe_linuxdo_cookies(cookies: list) -> tuple[list, int]:
    """Return ``(keep, removed_count)`` keeping one linux.do cookie per name.

    R4 (task 07-26-watch): imports write ``.linux.do`` cookies while logins
    set exact ``linux.do`` ones, so the jar can hold two same-name cookies
    with divergent values. Preference: exact-domain (``linux.do``) entries
    win over ``.linux.do`` duplicates; ties resolve to the largest
    ``expires``. Non-linux.do cookies and non-duplicated names pass through
    untouched, preserving order-independent behavior for the normal path.
    """
    keep: list = []
    groups: dict[str, list] = {}
    for item in cookies or []:
        if not isinstance(item, dict):
            keep.append(item)
            continue
        name = item.get("name")
        domain = str(item.get("domain") or "")
        if not isinstance(name, str) or not name or "linux.do" not in domain:
            keep.append(item)
            continue
        groups.setdefault(name, []).append(item)
    removed = 0
    for items in groups.values():
        if len(items) == 1:
            keep.append(items[0])
            continue
        exact = [c for c in items if str(c.get("domain") or "") == "linux.do"]
        pool = exact or items
        best = max(pool, key=lambda c: float(c.get("expires") or 0))
        keep.append(best)
        removed += len(items) - 1
    return keep, removed


class BrowserSession:
    @dataclass(frozen=True)
    class FetchFailure(Exception):
        category: FailureCategory
        detail: str

    def __init__(self, context: Any) -> None:
        self._context = context

    async def cookie_names(self) -> set[str]:
        try:
            cookies = await self._context.cookies()
        except Exception:
            return set()
        return _linuxdo_cookie_names(cookies)

    async def assert_session_ready(self, *, require_forum_auth: bool = False) -> set[str]:
        """Return cookie names or raise a classified readiness failure.

        Public forum JSON endpoints often work with only ``cf_clearance``.
        Forum auth cookies are optional unless the caller explicitly requires
        them (or a later 401/403 proves they are needed).
        """
        names = await self.cookie_names()
        if not (names & _CF_COOKIE_NAMES):
            raise self.FetchFailure(
                FailureCategory.CHALLENGE_REQUIRED,
                "browser session missing cf_clearance",
            )
        if require_forum_auth and not (names & _FORUM_AUTH_COOKIE_NAMES):
            raise self.FetchFailure(
                FailureCategory.AUTH_EXPIRED,
                "browser session missing forum auth cookies",
            )
        return names

    def _classify_http_status(self, status: int) -> None:
        if status in (401, 403):
            # R1b (task 07-26-watch): a server-side 401/403 on a JSON endpoint
            # is the authoritative logout signal. Local auth cookies being
            # present is exactly the ghost-login shape, so their presence must
            # never downgrade this to CHALLENGE_REQUIRED — CF interception
            # surfaces as challenge pages / 5xx, not bare 401/403 JSON.
            raise self.FetchFailure(
                FailureCategory.AUTH_EXPIRED,
                f"browser session rejected by upstream (HTTP {status})",
            )
        if status == 429:
            raise self.FetchFailure(
                FailureCategory.RATE_LIMITED,
                "upstream rate limited browser session",
            )
        if status >= 500:
            raise self.FetchFailure(
                FailureCategory.UPSTREAM_UNAVAILABLE,
                "upstream browser request unavailable",
            )
        if status >= 400:
            raise self.FetchFailure(
                FailureCategory.AUTH_EXPIRED,
                "browser session request was rejected",
            )

    async def fetch_json(self, url: str, *, page: Any | None = None) -> dict[str, Any]:
        # Prefer same-origin page fetch so cookies/challenge state match the
        # interactive profile. Fall back to APIRequestContext.
        if page is not None:
            try:
                result = await page.evaluate(
                    """async (targetUrl) => {
                        const response = await fetch(targetUrl, {
                            credentials: 'include',
                            headers: { 'accept': 'application/json' },
                        });
                        let data = null;
                        try { data = await response.json(); } catch (err) { data = null; }
                        return { status: response.status, data };
                    }""",
                    url,
                )
            except Exception as exc:
                logger.warning("page fetch failed for %s: %s", url, type(exc).__name__)
            else:
                if isinstance(result, dict):
                    status = int(result.get("status") or 0)
                    self._classify_http_status(status)
                    payload = result.get("data")
                    if not isinstance(payload, dict):
                        raise self.FetchFailure(
                            FailureCategory.UPSTREAM_UNAVAILABLE,
                            "browser endpoint returned invalid JSON",
                        )
                    return payload

        response = await self._context.request.get(url)
        self._classify_http_status(response.status)
        payload = await response.json()
        if not isinstance(payload, dict):
            raise self.FetchFailure(
                FailureCategory.UPSTREAM_UNAVAILABLE,
                "browser endpoint returned invalid JSON",
            )
        return payload


class PersistentBrowserSession:
    """Lazy owner of one persistent CloakBrowser (anti-detect) Chromium context.

    On first use a dedicated page navigates to linux.do to establish a
    cf_clearance cookie. The page stays open so a human operator can
    resolve any Turnstile challenge via VNC.  Subsequent calls poll
    for cookie presence before attempting API requests.
    """

    _WARMUP_POLL_INTERVAL = 10   # seconds between checking if challenge resolved
    _WARMUP_MAX_WAIT = 600        # max seconds to wait for human intervention

    def __init__(
        self,
        profile_path: Path,
        *,
        headless: bool = False,
    ) -> None:
        self._profile_path = profile_path
        self._headless = headless
        self._context: Any = None
        self._warmup_page: Any = None
        self._warmed_up = False
        self._lock = asyncio.Lock()

    async def _ensure_context(self) -> Any:
        async with self._lock:
            if self._context is not None:
                return self._context
            self._profile_path.mkdir(parents=True, exist_ok=True)
            from cloakbrowser import launch_persistent_context_async

            self._context = await launch_persistent_context_async(
                str(self._profile_path),
                headless=self._headless,
                stealth_args=True,
                humanize=True,
                locale="zh-CN",
            )
            logger.info("CloakBrowser persistent context launched (profile=%s)", self._profile_path)
            return self._context

    async def _reset_context(self) -> None:
        """Drop a dead browser context so the next request relaunches it.

        Best-effort closes the warmup page and the context, then clears all
        cached handles. Runs under ``self._lock`` so it cannot race with
        ``_ensure_context``. Callers must not hold the lock when calling.
        """

        async with self._lock:
            page, context = self._warmup_page, self._context
            self._warmup_page = None
            self._context = None
            self._warmed_up = False
            if page is not None:
                try:
                    await page.close()
                except Exception:
                    pass
            if context is not None:
                try:
                    await context.close()
                except Exception:
                    pass
        logger.warning(
            "Browser context reset after dead-context error; "
            "will relaunch on next request"
        )

    async def _reset_if_dead(self, exc: BaseException) -> bool:
        """Reset cached context when *exc* indicates the browser died."""

        if not _is_context_dead_error(exc):
            return False
        logger.warning(
            "Detected dead browser context (%s); resetting", type(exc).__name__
        )
        await self._reset_context()
        return True

    async def _cookie_names(self) -> set[str]:
        context = await self._ensure_context()
        try:
            cookies = await context.cookies()
        except Exception as exc:
            await self._reset_if_dead(exc)
            return set()
        return _linuxdo_cookie_names(cookies)

    async def _public_json_ok(self) -> bool:
        """True when public latest.json is reachable with current browser cookies.

        This is the hard CF gate: page title alone is not enough to mark warmup
        complete after a 5s / JS challenge.
        """
        try:
            context = await self._ensure_context()
            session = BrowserSession(context)
            names = await session.cookie_names()
            if not (names & _CF_COOKIE_NAMES):
                return False
            data = await session.fetch_json(
                "https://linux.do/latest.json",
                page=self._warmup_page,
            )
        except BrowserSession.FetchFailure:
            return False
        except Exception as exc:
            logger.debug("public json probe failed: %s", type(exc).__name__)
            await self._reset_if_dead(exc)
            return False
        if not isinstance(data, dict):
            return False
        # Discourse latest payload shape (tolerant of minor variants).
        if "topic_list" in data or "users" in data:
            return True
        return bool(data)

    async def _warmup(self) -> None:
        """Open a page to linux.do and wait for CF challenge resolution.

        If Cloudflare serves a Turnstile challenge the page stays open
        so a human can solve it via VNC.  The method polls until the
        page loads the real site or times out.

        Success requires cf_clearance **and** a successful public JSON probe.
        """
        if self._warmed_up and self._warmup_page is not None:
            # Re-validate occasionally cheap path: if already warmed, trust until fetch fails.
            return
        context = await self._ensure_context()
        if self._warmup_page is not None:
            try:
                page_closed = bool(self._warmup_page.is_closed())
            except Exception:
                page_closed = True
            if page_closed:
                logger.info("Warmup: previous warmup page is closed; reopening")
                self._warmup_page = None
        if self._warmup_page is None:
            self._warmup_page = await context.new_page()

        logger.info("Warmup: navigating to https://linux.do/ ...")
        try:
            await self._warmup_page.goto(
                "https://linux.do/", wait_until="domcontentloaded", timeout=30000
            )
        except Exception as exc:
            if await self._reset_if_dead(exc):
                # Browser is gone; do not poll a dead page. The next request
                # relaunches the context and retries warmup.
                return
            logger.warning("Warmup: initial navigation error (non-fatal): %s", type(exc).__name__)

        await asyncio.sleep(5)

        # --- poll for challenge resolution ---
        started = asyncio.get_event_loop().time()
        warned = False
        success = False

        while True:
            try:
                title = await self._warmup_page.title()
            except Exception as exc:
                if await self._reset_if_dead(exc):
                    return
                title = ""

            page_url = ""
            try:
                page_url = self._warmup_page.url
            except Exception:
                pass

            cookie_names = await self._cookie_names()
            has_cf = bool(cookie_names & _CF_COOKIE_NAMES)

            # A Turnstile / challenge page typically has a short generic title
            # and the URL does not contain "linux.do" after the challenge.
            is_linuxdo = "linux.do" in page_url
            is_challenge = not is_linuxdo or "challenge" in page_url.lower()

            if is_linuxdo and not is_challenge and title and title != "linux.do":
                # Also check for the Turnstile iframe
                try:
                    turnstile = await self._warmup_page.locator(
                        "iframe[src*='challenges.cloudflare.com']"
                    ).count()
                except Exception as exc:
                    if await self._reset_if_dead(exc):
                        return
                    turnstile = 0

                if turnstile == 0 and has_cf:
                    public_ok = await self._public_json_ok()
                    if public_ok:
                        logger.info(
                            "Warmup: CF ready (title=%r, url=%s, cookies=%s, latest.json=ok)",
                            title,
                            page_url,
                            sorted(cookie_names),
                        )
                        success = True
                        break
                    logger.info(
                        "Warmup: page looks ready but latest.json probe failed "
                        "(title=%r, cookies=%s); keep waiting",
                        title,
                        sorted(cookie_names),
                    )

            elapsed = asyncio.get_event_loop().time() - started
            if not warned:
                logger.warning(
                    "Warmup: CF challenge or incomplete session (title=%r, url=%s, cookies=%s). "
                    "Open VNC (noVNC: http://127.0.0.1:6080) to solve Turnstile / log in. "
                    "Waiting up to %ds ...",
                    title,
                    page_url,
                    sorted(cookie_names),
                    self._WARMUP_MAX_WAIT,
                )
                warned = True
            elif int(elapsed) % 30 == 0:
                logger.info(
                    "Warmup: still waiting for challenge resolution (%.0fs elapsed) ...",
                    elapsed,
                )

            if elapsed > self._WARMUP_MAX_WAIT:
                logger.error(
                    "Warmup: timed out after %.0fs waiting for challenge. "
                    "Will retry on next request.",
                    elapsed,
                )
                break

            await asyncio.sleep(self._WARMUP_POLL_INTERVAL)

        # Only skip future warmup after CF-ready page + public JSON OK.
        if success:
            # R4: a successful warmup may have re-established cookies that
            # now shadow imported ".linux.do" duplicates — clean them up.
            await self._dedupe_cookies()
        self._warmed_up = success

    async def ensure_cf(self) -> dict[str, Any]:
        """Warm up until CF-ready and return cookie-name summary (no values)."""
        await self._warmup()
        names = sorted(await self._cookie_names())
        has_cf = "cf_clearance" in names
        public_ok = await self._public_json_ok()
        if not (self._warmed_up and has_cf and public_ok):
            self._warmed_up = False
            raise BrowserSession.FetchFailure(
                FailureCategory.CHALLENGE_REQUIRED,
                "cf not ready after warmup (missing clearance or latest.json probe failed)",
            )
        return {
            "cf_ready": True,
            "cookie_names": names,
            "has_cf": has_cf,
            "has_auth": "_t" in names and "_forum_session" in names,
        }

    async def fetch_json(self, url: str) -> dict[str, Any]:
        await self._warmup()
        context = await self._ensure_context()
        session = BrowserSession(context)
        # CF readiness only. Missing forum auth is classified on 401/403.
        await session.assert_session_ready(require_forum_auth=False)
        try:
            return await session.fetch_json(url, page=self._warmup_page)
        except BrowserSession.FetchFailure:
            raise
        except Exception as exc:
            # Dead browser: reset so the next request relaunches, then fail
            # this request along the original path (no in-request retry).
            await self._reset_if_dead(exc)
            raise

    async def probe_auth(self) -> dict[str, Any]:
        """Check server-side login validity via ``session/current.json`` (R1).

        A logout is data, not an exception: a 401/403 (classified
        AUTH_EXPIRED by the fetch layer) or a 2xx body without a
        ``current_user`` id means the server no longer recognises the
        session and yields ``{"logged_in": False}``. CF/network/timeout
        failures propagate as their classified :class:`FetchFailure` so
        callers can never mistake an unreachable forum for a logout
        (07-26 ghost-login incident, task 07-26-watch).
        """
        not_logged_in: dict[str, Any] = {
            "logged_in": False,
            "user_id": None,
            "username": None,
        }
        try:
            data = await self.fetch_json("https://linux.do/session/current.json")
        except BrowserSession.FetchFailure as exc:
            if exc.category is FailureCategory.AUTH_EXPIRED:
                return not_logged_in
            raise
        user = data.get("current_user")
        if not isinstance(user, dict) or user.get("id") is None:
            return not_logged_in
        try:
            user_id = int(user["id"])
        except (TypeError, ValueError):
            return not_logged_in
        username = user.get("username")
        return {
            "logged_in": True,
            "user_id": user_id,
            "username": username if isinstance(username, str) else None,
        }

    async def export_cookies(self) -> dict[str, str]:
        """Return linux.do cookies as a flat name->value map for local sync.

        Values leave the worker only over the local unix socket. Callers must
        not log them.
        """
        context = await self._ensure_context()
        try:
            cookies = await context.cookies()
        except Exception as exc:
            raise BrowserSession.FetchFailure(
                FailureCategory.INTERNAL,
                f"export cookies failed: {type(exc).__name__}",
            ) from exc
        flat: dict[str, str] = {}
        for item in cookies or []:
            if isinstance(item, dict):
                name = item.get("name")
                value = item.get("value")
                domain = str(item.get("domain") or "")
            else:
                name = getattr(item, "name", None)
                value = getattr(item, "value", None)
                domain = str(getattr(item, "domain", "") or "")
            if not isinstance(name, str) or not name or value is None:
                continue
            if domain and "linux.do" not in domain:
                continue
            flat[name] = str(value)
        return flat

    async def import_cookies(self, cookies: dict[str, str]) -> dict[str, object]:
        """Import flat name->value cookies into the persistent context.

        Intended for local unix-socket recovery only. Values must not be logged.
        """
        if not isinstance(cookies, dict) or not cookies:
            raise BrowserSession.FetchFailure(
                FailureCategory.INTERNAL,
                "import_cookies requires a non-empty cookie map",
            )

        context = await self._ensure_context()
        payload = []
        for name, value in cookies.items():
            if not name or value is None or str(value) == "":
                continue
            payload.append(
                {
                    "name": str(name),
                    "value": str(value),
                    "domain": ".linux.do",
                    "path": "/",
                    "secure": True,
                    "httpOnly": str(name) in {"_t", "_forum_session", "cf_clearance", "_cfuvid"},
                }
            )
        if not payload:
            raise BrowserSession.FetchFailure(
                FailureCategory.INTERNAL,
                "import_cookies found no usable cookie entries",
            )
        try:
            await context.add_cookies(payload)
        except Exception as exc:
            raise BrowserSession.FetchFailure(
                FailureCategory.INTERNAL,
                f"import cookies failed: {type(exc).__name__}",
            ) from exc
        # R4: importing ".linux.do" cookies can duplicate exact-domain ones.
        await self._dedupe_cookies()
        # Force next fetch to re-check readiness with imported cookies.
        self._warmed_up = False
        names = sorted({str(item["name"]) for item in payload})
        return {
            "imported_names": names,
            "has_cf": "cf_clearance" in names,
            "has_auth": "_t" in names and "_forum_session" in names,
        }

    async def _dedupe_cookies(self) -> None:
        """Keep exactly one linux.do cookie per name (R4, task 07-26-watch).

        Only rewrites the cookie jar when a duplicate is actually detected;
        the normal (duplicate-free) path never touches cookies. The rewrite
        (``clear_cookies`` + ``add_cookies``) is wrapped so a failure can
        never take the session down — worst case the duplicates stay and a
        warning is logged. Never logs cookie values.
        """
        try:
            context = self._context
            if context is None:
                return
            cookies = await context.cookies()
            keep, removed = _dedupe_linuxdo_cookies(list(cookies or []))
            if removed <= 0:
                return
            await context.clear_cookies()
            await context.add_cookies(keep)
            logger.info(
                "cookie dedupe: removed %d duplicate linux.do cookie(s)", removed
            )
        except Exception as exc:  # noqa: BLE001 - hygiene must never break the session
            logger.warning(
                "cookie dedupe skipped after error: %s", type(exc).__name__
            )

    async def close(self) -> None:
        async with self._lock:
            if self._warmup_page is not None:
                try:
                    await self._warmup_page.close()
                except Exception:
                    pass
                self._warmup_page = None
            if self._context is not None:
                await self._context.close()
                self._context = None
            self._warmed_up = False
