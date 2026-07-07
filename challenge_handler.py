# challenge_handler.py
"""Challenge detection and auto-wait logic for CloakBrowser."""
import random
import time
from typing import Optional, Any


class ChallengeHandler:
    """Handle Cloudflare challenges by waiting for auto-resolution.

    CloakBrowser automatically passes Turnstile challenges.
    This handler detects challenges and waits for them to clear
    using exponential backoff with jitter to avoid fixed-interval
    polling patterns that CF may flag.
    """

    def __init__(self, logger=None):
        self.logger = logger

    def handle_if_present(self, detector, wait_time: float = 4.0,
                          max_retries: int = 5) -> bool:
        """Return True only if challenge was present AND cleared.

        Returns False if no challenge was detected (nothing to handle)
        or if the challenge persisted across all retries.
        """
        if not detector.has_challenge():
            return False

        for attempt in range(max_retries):
            delay = wait_time * (1.5 ** attempt) + random.uniform(0.0, 2.0)
            time.sleep(delay)

            if not detector.has_challenge():
                self._log("info", f"Challenge auto-resolved after {attempt + 1} attempt(s)")
                return True

            remaining = max_retries - attempt - 1
            self._log("info", f"Waiting for challenge ({attempt + 1}/{max_retries}, {remaining} left)")

        self._log("warning", f"Challenge handling timed out after {max_retries} attempts")
        return False

    def ensure_challenge_cleared(self, detector, wait_time: float = 4.0,
                                 max_retries: int = 5,
                                 allow_reload: bool = False) -> bool:
        """Return True if no challenge present OR challenge cleared.

        Always returns True when page is clean.
        When allow_reload is True and challenge persists past the halfway
        point, attempts a page reload (with exception protection).
        """
        if not detector.has_challenge():
            return True

        for attempt in range(max_retries):
            delay = wait_time * (1.5 ** attempt) + random.uniform(0.0, 2.0)
            time.sleep(delay)

            if not detector.has_challenge():
                return True

            if allow_reload and attempt >= max(1, max_retries // 2):
                self._log("info", f"Challenge persisted - reloading page (attempt {attempt + 1})")
                try:
                    if hasattr(detector, 'page') and hasattr(detector.page, 'reload'):
                        detector.page.reload()
                        time.sleep(2.0)
                except Exception:
                    self._log("debug", "Page reload failed (non-fatal)")

        return False

    def wait_for_challenge_clear(self, detector, max_wait: float = 60.0,
                                 poll_interval: float = 3.0) -> bool:
        """Block until challenge clears or max_wait expires.

        Uses uniform polling (not exponential backoff) because the
        intent is to wait for a potentially long-running auto-resolve,
        not to retry a quick check.

        Returns True when the page is free of any challenge.
        """
        deadline = time.time() + max_wait
        while time.time() < deadline:
            if not detector.has_challenge():
                return True
            time.sleep(poll_interval)
        return False

    def _log(self, level: str, message: str) -> None:
        prefixed = "[CHALLENGE] " + message
        if self.logger and hasattr(self.logger, level):
            getattr(self.logger, level)(prefixed)
            return
        print(prefixed)
