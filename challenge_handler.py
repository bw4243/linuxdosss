# challenge_handler.py
"""Challenge detection and auto-wait logic for CloakBrowser."""
import time
from typing import Optional, Any


class ChallengeHandler:
    """Handle Cloudflare challenges by waiting for auto-resolution.

    CloakBrowser automatically passes Turnstile challenges.
    This handler detects challenges and waits for them to clear.
    """

    def __init__(self, logger=None):
        self.logger = logger

    def handle_if_present(self, detector, wait_time: float = 4.0,
                          max_retries: int = 3) -> bool:
        """Return True only if challenge was present AND cleared.

        Returns False if no challenge was detected (nothing to handle).
        """
        if not detector.has_challenge():
            return False

        for attempt in range(max_retries):
            time.sleep(wait_time)

            if not detector.has_challenge():
                self._log("info", "Challenge auto-resolved")
                return True

            self._log("info", f"Waiting for challenge ({attempt + 1}/{max_retries})")

        self._log("warning", "Challenge handling timed out")
        return False

    def ensure_challenge_cleared(self, detector, wait_time: float = 4.0,
                                 max_retries: int = 3,
                                 allow_reload: bool = False) -> bool:
        """Return True if no challenge present OR challenge cleared.

        Always returns True when page is clean.
        """
        if not detector.has_challenge():
            return True

        for attempt in range(max_retries):
            time.sleep(wait_time)

            if not detector.has_challenge():
                return True

            if allow_reload and attempt < max_retries - 1:
                detector.page.reload()

        return False

    def _log(self, level: str, message: str) -> None:
        prefixed = "[CHALLENGE] " + message
        if self.logger and hasattr(self.logger, level):
            getattr(self.logger, level)(prefixed)
            return
        print(prefixed)
