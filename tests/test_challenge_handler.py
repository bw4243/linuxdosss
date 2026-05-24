# tests/test_challenge_handler.py
"""Tests for challenge handler."""
import pytest
from unittest.mock import MagicMock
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
