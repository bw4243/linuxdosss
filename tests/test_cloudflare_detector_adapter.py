"""Tests for Playwright-to-Cloudflare detector adapter."""

from unittest.mock import MagicMock, patch

from cloudflare_detector_adapter import CloudflareDetectorAdapter


def test_adapter_exposes_has_challenge_for_cloakbrowser_backend():
    page = MagicMock()
    adapter = CloudflareDetectorAdapter(page)

    with patch("cloudflare_detector_adapter.CloudflareDetector") as detector_cls:
        detector = detector_cls.return_value
        detector.has_challenge.return_value = True

        assert adapter.has_challenge(strict=True) is True

    detector.has_challenge.assert_called_once_with(adapter, strict=True)
