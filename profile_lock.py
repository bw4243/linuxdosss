"""Shared non-blocking lock for browser profile maintenance."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

PROFILE_LOCK_PATH = Path("/tmp/linuxdosss-profile.lock")


@dataclass
class ProfileLock:
    path: Path
    fd: int
    _released: bool = False

    def release(self) -> None:
        if self._released:
            return
        try:
            import fcntl

            fcntl.flock(self.fd, fcntl.LOCK_UN)
        finally:
            try:
                os.close(self.fd)
            finally:
                self._released = True

    def __enter__(self) -> "ProfileLock":
        return self

    def __exit__(self, *_exc) -> None:
        self.release()


def acquire_profile_lock(lock_path: Path = PROFILE_LOCK_PATH) -> Optional[ProfileLock]:
    """Acquire the shared profile lock without blocking.

    Returns a ProfileLock on success, None when another process already holds
    the lock. On platforms without fcntl, returns a best-effort lock object.
    """
    path = Path(lock_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    except OSError:
        os.close(fd)
        return None
    except ModuleNotFoundError:
        pass
    return ProfileLock(path=path, fd=fd)
