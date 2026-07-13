from datetime import datetime, timedelta, timezone

from watch_runtime.source_state import SourceStateStore


NOW = datetime(2026, 7, 11, tzinfo=timezone.utc)


def test_failure_persists_cooldown_across_store_instances(tmp_path):
    db_path = tmp_path / "watch.db"
    store = SourceStateStore(db_path)

    state = store.record_failure("latest", "challenge_required", "verification needed", now=NOW)
    assert state.status == "challenge_required"
    assert state.retry_after == NOW + timedelta(seconds=30)
    assert store.may_attempt("latest", now=NOW) is False

    restored = SourceStateStore(db_path).state_for("latest")
    assert restored is not None
    assert restored.failure_count == 1
    assert restored.retry_after == state.retry_after


def test_success_clears_failure_state(tmp_path):
    store = SourceStateStore(tmp_path / "watch.db")
    store.record_failure("latest", "rate_limited", "slow down", now=NOW)

    state = store.record_success("latest", now=NOW + timedelta(seconds=31))

    assert state.status == "healthy"
    assert state.failure_count == 0
    assert state.retry_after is None
