from __future__ import annotations

from typing import Any, Dict, Iterable, Literal

try:
    from selenium.common.exceptions import WebDriverException
except ImportError:  # pragma: no cover - optional dependency for browser-only paths
    class WebDriverException(Exception):
        """Fallback when selenium is not installed.

        ``ai_comment_core.api_scraper`` imports this module even for the
        pure-HTTP watch path, so Cloudflare helpers must not hard-require
        Selenium just to expose the detector functions.
        """

        pass


def _header_value(headers: Any, name: str) -> str:
    """Return a response header value with case-insensitive dict fallback."""
    try:
        value = headers.get(name, "")
        if value:
            return str(value)
    except Exception:
        return ""

    try:
        wanted = name.lower()
        for key, value in headers.items():
            if str(key).lower() == wanted:
                return str(value)
    except Exception:
        return ""
    return ""


def _is_challenge_header(value: str) -> bool:
    return value.strip().lower() in ("challenge", "true", "1")


def is_cloudflare_challenge_response(response: Any) -> bool:
    """判断 HTTP 响应是否命中了 Cloudflare challenge。"""
    try:
        headers = getattr(response, "headers", {}) or {}
        for header_name in ("cf-mitigated", "cf-mitimated"):
            if _is_challenge_header(_header_value(headers, header_name)):
                return True
        status_code = getattr(response, "status_code", None)
        if status_code in (401, 403):
            body = (getattr(response, "text", "") or "")[:8000].lower()
            strong_markers = (
                "cloudflare",
                "attention required",
                "just a moment",
                "cf-browser-verification",
                "cf-chl-bypass",
                "cf_chl_opt",
                "turnstile",
                "cf-turnstile",
                "challenges.cloudflare.com",
            )
            return any(marker in body for marker in strong_markers)
    except Exception:
        return False
    return False


class CloudflareDetector:
    """Cloudflare / Turnstile 挑战检测器。"""

    STRICT_TITLE_SIGNALS = (
        "just a moment",
        "checking your browser",
        "attention required",
    )
    STRICT_TEXT_SIGNALS = (
        "cloudflare",
        "turnstile",
        "cf-turnstile",
        "challenges.cloudflare.com",
        "checking your browser",
        "just a moment",
        "请稍候",
        "人机验证",
        "正在进行安全检查",
    )
    LOOSE_TEXT_SIGNALS = STRICT_TEXT_SIGNALS + (
        "security check",
        "验证中",
    )
    DOM_CHALLENGE_SCRIPT = """
        const challengeRoot = document.querySelector(
            'iframe[src*="challenges.cloudflare.com"],' +
            '#challenge-form,' +
            'form[action*="/cdn-cgi/challenge-platform/"],' +
            '[data-testid="challenge-spinner"]'
        );
        const turnstileWidget = document.querySelector(
            '.cf-turnstile,' +
            '[name="cf-turnstile-response"]'
        );
        const normalAppRoot = document.querySelector(
            '#current-user,' +
            '#main-outlet,' +
            'tr.topic-list-item,' +
            '.topic-list,' +
            '.d-header'
        );
        return {
            has_challenge_root: Boolean(challengeRoot || window.cf_chl_opt),
            has_turnstile_widget: Boolean(turnstileWidget || window.turnstile),
            has_normal_app_root: Boolean(normalAppRoot),
        };
    """

    @staticmethod
    def _contains_any(text: str, signals: Iterable[str]) -> bool:
        return any(signal in text for signal in signals)

    def _collect_page_state(self, driver: Any) -> Dict[str, Any]:
        title = (getattr(driver, "title", "") or "").lower()
        url = (getattr(driver, "current_url", "") or "").lower()
        source = (getattr(driver, "page_source", "") or "").lower()
        text = ""
        dom_state = {
            "has_challenge_root": False,
            "has_turnstile_widget": False,
            "has_normal_app_root": False,
        }

        try:
            text = (driver.execute_script("return document.body.innerText || ''") or "").lower()
        except Exception:
            text = ""

        try:
            raw_dom_state = driver.execute_script(self.DOM_CHALLENGE_SCRIPT) or {}
            if isinstance(raw_dom_state, dict):
                dom_state.update(
                    {
                        "has_challenge_root": bool(raw_dom_state.get("has_challenge_root")),
                        "has_turnstile_widget": bool(raw_dom_state.get("has_turnstile_widget")),
                        "has_normal_app_root": bool(raw_dom_state.get("has_normal_app_root")),
                    }
                )
            else:
                dom_state["has_challenge_root"] = bool(raw_dom_state)
        except Exception:
            pass

        combined = " ".join(part for part in (title, text, source) if part)
        route_signal = (
            "challenges.cloudflare.com" in url
            or "/cdn-cgi/challenge-platform/" in url
        )

        return {
            "title": title,
            "url": url,
            "text": text,
            "source": source,
            "combined": combined,
            "route_signal": route_signal,
            "dom_signal": dom_state["has_challenge_root"] or dom_state["has_turnstile_widget"],
            "blocking_dom_signal": dom_state["has_challenge_root"],
            "turnstile_widget_signal": dom_state["has_turnstile_widget"],
            "normal_app_signal": dom_state["has_normal_app_root"],
        }

    def has_challenge(self, driver: Any, strict: bool = False) -> bool:
        """判断当前页面是否包含 Cloudflare / Turnstile 挑战。"""
        try:
            state = self._collect_page_state(driver)
        except WebDriverException:
            return False

        strong_text_signal = self._contains_any(
            state["title"], self.STRICT_TITLE_SIGNALS
        ) or self._contains_any(state["combined"], self.STRICT_TEXT_SIGNALS)
        loose_text_signal = self._contains_any(state["combined"], self.LOOSE_TEXT_SIGNALS)

        if strict:
            if state["route_signal"] or state["blocking_dom_signal"]:
                return True
            if strong_text_signal and not state["normal_app_signal"]:
                return True
            if state["turnstile_widget_signal"] and not state["normal_app_signal"]:
                return True
            return False

        return (
            state["route_signal"]
            or state["blocking_dom_signal"]
            or (loose_text_signal and not state["normal_app_signal"])
            or (state["turnstile_widget_signal"] and not state["normal_app_signal"])
        )

    def get_challenge_type(self, driver: Any) -> Literal["cloudflare", "turnstile", "unknown"]:
        """返回挑战类型，用于选择更合适的处理顺序。"""
        try:
            state = self._collect_page_state(driver)
            combined = state["combined"]
            if (
                state["dom_signal"]
                or "turnstile" in combined
                or "cf-turnstile" in combined
                or "challenges.cloudflare.com" in combined
            ):
                return "turnstile"
            if "cloudflare" in combined or self._contains_any(
                combined, self.STRICT_TITLE_SIGNALS
            ):
                return "cloudflare"
        except Exception:
            pass
        return "unknown"
