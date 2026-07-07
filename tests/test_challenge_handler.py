# tests/test_challenge_handler.py
"""Tests for challenge handler."""
import pytest
from unittest.mock import MagicMock, patch
from challenge_handler import ChallengeHandler


def test_handle_if_present_returns_false_when_no_challenge():
    detector = MagicMock()
    detector.has_challenge.return_value = False
    handler = ChallengeHandler()
    assert handler.handle_if_present(detector) is False


def test_handle_if_present_returns_true_when_challenge_clears():
    detector = MagicMock()
    # First call: challenge present, second call: cleared
    detector.has_challenge.side_effect = [True, False]
    handler = ChallengeHandler()
    assert handler.handle_if_present(detector, wait_time=0.01) is True


def test_handle_if_present_returns_false_on_timeout():
    detector = MagicMock()
    detector.has_challenge.return_value = True
    handler = ChallengeHandler()
    assert handler.handle_if_present(detector, wait_time=0.01, max_retries=2) is False


def test_ensure_challenge_cleared_returns_true_when_no_challenge():
    detector = MagicMock()
    detector.has_challenge.return_value = False
    handler = ChallengeHandler()
    assert handler.ensure_challenge_cleared(detector) is True


def test_ensure_challenge_cleared_returns_true_when_cleared():
    detector = MagicMock()
    detector.has_challenge.side_effect = [True, False]
    handler = ChallengeHandler()
    assert handler.ensure_challenge_cleared(detector, wait_time=0.01) is True


def test_ensure_challenge_cleared_returns_false_on_timeout():
    detector = MagicMock()
    detector.has_challenge.return_value = True
    handler = ChallengeHandler()
    assert handler.ensure_challenge_cleared(detector, wait_time=0.01, max_retries=2) is False


def test_ensure_challenge_cleared_with_reload_does_not_raise():
    """Reload failures must never propagate to the caller."""
    detector = MagicMock()
    detector.has_challenge.return_value = True
    # Simulate a page object whose reload() always raises
    detector.page.reload.side_effect = RuntimeError("simulated reload failure")
    handler = ChallengeHandler()
    # Should not raise, just return False after max_retries
    assert handler.ensure_challenge_cleared(
        detector, wait_time=0.01, max_retries=2, allow_reload=True
    ) is False


def test_ensure_challenge_cleared_attempts_reload_after_halfway():
    """When allow_reload=True, reload should be attempted past halfway."""
    detector = MagicMock()
    detector.has_challenge.return_value = True
    handler = ChallengeHandler()
    # 5 retries → halfway is attempt 2
    handler.ensure_challenge_cleared(
        detector, wait_time=0.01, max_retries=5, allow_reload=True
    )
    # Reload should have been called (at attempts 2, 3, 4)
    assert detector.page.reload.call_count >= 1


def test_wait_for_challenge_clear_success():
    detector = MagicMock()
    detector.has_challenge.side_effect = [True, True, False]
    handler = ChallengeHandler()
    assert handler.wait_for_challenge_clear(detector, max_wait=10.0, poll_interval=0.01) is True


def test_wait_for_challenge_clear_timeout():
    detector = MagicMock()
    detector.has_challenge.return_value = True
    handler = ChallengeHandler()
    assert handler.wait_for_challenge_clear(detector, max_wait=0.05, poll_interval=0.02) is False


def test_handle_if_present_uses_exponential_backoff(monkeypatch):
    """Verify that delays increase across retries (exponential backoff)."""
    sleeps: list[float] = []
    monkeypatch.setattr("challenge_handler.time.sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr("challenge_handler.random.uniform", lambda a, b: (a + b) / 2)

    detector = MagicMock()
    detector.has_challenge.return_value = True  # never clears
    handler = ChallengeHandler()
    handler.handle_if_present(detector, wait_time=2.0, max_retries=4)

    assert len(sleeps) == 4
    # Delays should be approximately:
    # attempt 0: 2.0 * 1.0 + 1.0 = 3.0
    # attempt 1: 2.0 * 1.5 + 1.0 = 4.0
    # attempt 2: 2.0 * 2.25 + 1.0 = 5.5
    # attempt 3: 2.0 * 3.375 + 1.0 = 7.75
    assert sleeps[0] < sleeps[1] < sleeps[2] < sleeps[3]
