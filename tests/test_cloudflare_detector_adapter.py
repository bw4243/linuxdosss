"""Tests for Playwright-to-Cloudflare detector adapter."""

from unittest.mock import MagicMock, patch

from cloudflare_detector_adapter import CloudflareDetectorAdapter


class _NormalDiscoursePageWithCloudflareText:
    url = "https://linux.do/latest"

    def title(self):
        return "Where possible begins"

    def content(self):
        return (
            "<html><body>"
            "<div id='main-outlet'><table class='topic-list'></table></div>"
            "<script src='https://challenges.cloudflare.com/turnstile/v0/api.js'></script>"
            "</body></html>"
        )

    def evaluate(self, expression, arg=None):
        if arg is None:
            raise SyntaxError("Illegal return statement")
        if arg == "return document.body.innerText || ''":
            return "Where possible begins"
        if "document.querySelector" in arg:
            return {
                "has_challenge_root": False,
                "has_turnstile_widget": False,
                "has_normal_app_root": True,
            }
        raise AssertionError(f"unexpected script: {arg!r}")


def test_adapter_exposes_has_challenge_for_cloakbrowser_backend():
    page = MagicMock()
    adapter = CloudflareDetectorAdapter(page)

    with patch("cloudflare_detector_adapter.CloudflareDetector") as detector_cls:
        detector = detector_cls.return_value
        detector.has_challenge.return_value = True

        assert adapter.has_challenge(strict=True) is True

    detector.has_challenge.assert_called_once_with(adapter, strict=True)


def test_adapter_wraps_selenium_style_scripts_for_playwright_evaluate():
    page = _NormalDiscoursePageWithCloudflareText()
    adapter = CloudflareDetectorAdapter(page)

    assert adapter.has_challenge(strict=True) is False
