"""Tests for UseCaseResult — the shared value object returned by AI reply
use cases (B2a). Covers value domain, equality, and immutability.
"""

from __future__ import annotations

import dataclasses

import pytest

from linuxdo.use_cases import UseCaseResult


class TestUseCaseResultValueDomain:
    def test_skipped_with_reason(self):
        r = UseCaseResult(outcome="skipped", reason="not_lottery")
        assert r.outcome == "skipped"
        assert r.reason == "not_lottery"
        assert r.draft is None
        assert r.error is None

    def test_drafted_with_draft(self):
        r = UseCaseResult(outcome="drafted", draft="hello world")
        assert r.outcome == "drafted"
        assert r.draft == "hello world"
        assert r.reason == ""
        assert r.error is None

    def test_published_with_draft(self):
        r = UseCaseResult(outcome="published", draft="posted text")
        assert r.outcome == "published"
        assert r.draft == "posted text"

    def test_failed_with_error(self):
        r = UseCaseResult(outcome="failed", error="timeout")
        assert r.outcome == "failed"
        assert r.error == "timeout"
        assert r.draft is None


class TestUseCaseResultEquality:
    def test_same_values_are_equal(self):
        a = UseCaseResult(outcome="skipped", reason="rate_limited")
        b = UseCaseResult(outcome="skipped", reason="rate_limited")
        assert a == b
        assert hash(a) == hash(b)

    def test_different_reason_not_equal(self):
        a = UseCaseResult(outcome="skipped", reason="not_lottery")
        b = UseCaseResult(outcome="skipped", reason="rate_limited")
        assert a != b

    def test_different_outcome_not_equal(self):
        a = UseCaseResult(outcome="skipped", reason="")
        b = UseCaseResult(outcome="drafted", reason="")
        assert a != b

    def test_usable_as_dict_key(self):
        a = UseCaseResult(outcome="drafted", draft="x")
        d = {a: 1}
        assert d[UseCaseResult(outcome="drafted", draft="x")] == 1


class TestUseCaseResultImmutability:
    def test_frozen_dataclass(self):
        r = UseCaseResult(outcome="skipped", reason="not_lottery")
        with pytest.raises(dataclasses.FrozenInstanceError):
            r.outcome = "drafted"  # type: ignore[misc]

    def test_cannot_mutate_reason(self):
        r = UseCaseResult(outcome="skipped", reason="not_lottery")
        with pytest.raises(dataclasses.FrozenInstanceError):
            r.reason = "rate_limited"  # type: ignore[misc]

    def test_cannot_mutate_draft(self):
        r = UseCaseResult(outcome="drafted", draft="hi")
        with pytest.raises(dataclasses.FrozenInstanceError):
            r.draft = "bye"  # type: ignore[misc]

    def test_invalid_outcome_rejected_by_type_checker_only(self):
        # Literal types are not runtime-enforced, so we document that expectation.
        # We only assert that the four documented outcomes construct cleanly.
        for outcome in ("skipped", "drafted", "published", "failed"):
            UseCaseResult(outcome=outcome)  # type: ignore[arg-type]
