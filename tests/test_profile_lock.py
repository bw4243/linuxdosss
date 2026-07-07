from pathlib import Path

from profile_lock import acquire_profile_lock


def test_profile_lock_releases_for_same_process_reacquire(tmp_path: Path) -> None:
    lock_path = tmp_path / "profile.lock"

    first = acquire_profile_lock(lock_path)
    assert first is not None
    assert acquire_profile_lock(lock_path) is None

    first.release()

    second = acquire_profile_lock(lock_path)
    assert second is not None
    second.release()
