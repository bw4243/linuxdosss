from pathlib import Path

import browser_warmup


def test_warmup_lock_release_allows_reacquire(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(browser_warmup, "PROFILE_LOCK_PATH", tmp_path / "profile.lock")

    assert browser_warmup._acquire_profile_lock() is True
    assert browser_warmup._acquire_profile_lock() is False

    browser_warmup._release_profile_lock()

    assert browser_warmup._acquire_profile_lock() is True
    browser_warmup._release_profile_lock()


def test_singleton_locks_are_not_removed_when_usage_check_fails(
    monkeypatch, tmp_path: Path
) -> None:
    lock_file = tmp_path / "SingletonLock"
    lock_file.write_text("lock", encoding="utf-8")

    def fail_lsof(*_args, **_kwargs):
        raise FileNotFoundError("lsof unavailable")

    monkeypatch.setattr("subprocess.run", fail_lsof)

    browser_warmup._clean_stale_singleton_locks(tmp_path)

    assert lock_file.exists()
