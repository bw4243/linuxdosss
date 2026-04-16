"""API rate limiting module.

Provides in-memory rate limiting with thread-safe operations.
Currently implements a sliding window algorithm.
"""

import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Dict, Optional, Tuple
import logging

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


@dataclass
class RateLimitResult:
    """Rate limit check result."""
    allowed: bool
    remaining: int
    reset_at: float
    retry_after: Optional[float] = None


class SlidingWindowRateLimiter:
    """Sliding window rate limiter.
    
    Tracks requests in a time window and limits based on count.
    Thread-safe implementation using locks.
    """
    
    def __init__(self, max_requests: int, window_seconds: int = 60):
        """Initialize rate limiter.
        
        Args:
            max_requests: Maximum requests allowed in the window
            window_seconds: Time window in seconds
        """
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: Dict[str, deque] = {}
        self._lock = threading.Lock()
    
    def check_rate_limit(self, key: str) -> RateLimitResult:
        """Check if request is allowed under rate limit.
        
        Args:
            key: Identifier for rate limiting (e.g., IP address, user ID)
        
        Returns:
            RateLimitResult with limit status
        """
        with self._lock:
            now = time.time()
            
            # Initialize request queue for new keys
            if key not in self._requests:
                self._requests[key] = deque()
            
            # Remove expired requests from window
            request_queue = self._requests[key]
            cutoff_time = now - self.window_seconds
            
            while request_queue and request_queue[0] < cutoff_time:
                request_queue.popleft()
            
            # Check if limit exceeded
            current_count = len(request_queue)
            
            if current_count >= self.max_requests:
                # Calculate retry after time
                oldest_request = request_queue[0]
                retry_after = oldest_request + self.window_seconds - now
                
                return RateLimitResult(
                    allowed=False,
                    remaining=0,
                    reset_at=oldest_request + self.window_seconds,
                    retry_after=max(0, retry_after)
                )
            
            # Add current request
            request_queue.append(now)
            
            return RateLimitResult(
                allowed=True,
                remaining=self.max_requests - current_count - 1,
                reset_at=now + self.window_seconds
            )
    
    def reset(self, key: str):
        """Reset rate limit for a key.
        
        Args:
            key: Identifier to reset
        """
        with self._lock:
            if key in self._requests:
                del self._requests[key]
    
    def cleanup_expired(self):
        """Clean up expired entries to prevent memory bloat."""
        with self._lock:
            now = time.time()
            cutoff_time = now - self.window_seconds * 2  # Keep some buffer
            
            # Remove keys with no recent requests
            keys_to_remove = []
            for key, request_queue in self._requests.items():
                if not request_queue or request_queue[-1] < cutoff_time:
                    keys_to_remove.append(key)
            
            for key in keys_to_remove:
                del self._requests[key]
            
            if keys_to_remove:
                log.debug(f"Cleaned up {len(keys_to_remove)} expired rate limit entries")


class LoginBruteForceProtection:
    """Protection against login brute force attacks.
    
    Tracks failed login attempts and temporarily locks accounts/IPs.
    """
    
    def __init__(
        self,
        max_attempts: int = 5,
        lockout_duration: int = 600,  # 10 minutes
        cleanup_interval: int = 3600  # 1 hour
    ):
        """Initialize brute force protection.
        
        Args:
            max_attempts: Maximum failed attempts before lockout
            lockout_duration: Lockout duration in seconds
            cleanup_interval: Interval for cleaning up old entries
        """
        self.max_attempts = max_attempts
        self.lockout_duration = lockout_duration
        self.cleanup_interval = cleanup_interval
        
        # Track failed attempts: {key: [timestamp1, timestamp2, ...]}
        self._failed_attempts: Dict[str, deque] = {}
        
        # Track lockout expiry: {key: expiry_timestamp}
        self._lockouts: Dict[str, float] = {}
        
        self._lock = threading.Lock()
        self._last_cleanup = time.time()
    
    def is_locked(self, key: str) -> Tuple[bool, Optional[float]]:
        """Check if key is currently locked out.
        
        Args:
            key: Identifier to check (e.g., "ip:192.168.1.1" or "user:admin")
        
        Returns:
            Tuple of (is_locked, retry_after_seconds)
        """
        with self._lock:
            now = time.time()
            
            # Check if explicitly locked
            if key in self._lockouts:
                lockout_expiry = self._lockouts[key]
                if now < lockout_expiry:
                    retry_after = lockout_expiry - now
                    return True, retry_after
                else:
                    # Lockout expired, remove it
                    del self._lockouts[key]
                    if key in self._failed_attempts:
                        del self._failed_attempts[key]
            
            return False, None
    
    def record_failed_attempt(self, key: str) -> Tuple[bool, int, Optional[float]]:
        """Record a failed login attempt.
        
        Args:
            key: Identifier for the failed attempt
        
        Returns:
            Tuple of (is_locked, remaining_attempts, lockout_duration_if_locked)
        """
        with self._lock:
            now = time.time()
            
            # Initialize failed attempts queue
            if key not in self._failed_attempts:
                self._failed_attempts[key] = deque()
            
            # Add current failed attempt
            self._failed_attempts[key].append(now)
            
            # Remove attempts outside the time window
            cutoff_time = now - self.lockout_duration
            attempts = self._failed_attempts[key]
            
            while attempts and attempts[0] < cutoff_time:
                attempts.popleft()
            
            # Check if should lock
            attempt_count = len(attempts)
            
            if attempt_count >= self.max_attempts:
                # Lock the key
                lockout_expiry = now + self.lockout_duration
                self._lockouts[key] = lockout_expiry
                
                log.warning(f"Login locked due to {attempt_count} failed attempts: {key}")
                
                return True, 0, self.lockout_duration
            
            remaining = self.max_attempts - attempt_count
            return False, remaining, None
    
    def record_successful_attempt(self, key: str):
        """Record a successful login, clearing any failed attempts.
        
        Args:
            key: Identifier to clear
        """
        with self._lock:
            if key in self._failed_attempts:
                del self._failed_attempts[key]
            if key in self._lockouts:
                del self._lockouts[key]
    
    def unlock(self, key: str):
        """Manually unlock a key (admin override).
        
        Args:
            key: Identifier to unlock
        """
        with self._lock:
            if key in self._lockouts:
                del self._lockouts[key]
                log.info(f"Manually unlocked: {key}")
            if key in self._failed_attempts:
                del self._failed_attempts[key]
    
    def cleanup_expired(self):
        """Clean up old entries to prevent memory bloat."""
        with self._lock:
            now = time.time()
            
            # Only run cleanup periodically
            if now - self._last_cleanup < self.cleanup_interval:
                return
            
            # Remove expired lockouts
            expired_lockouts = [k for k, exp in self._lockouts.items() if now >= exp]
            for key in expired_lockouts:
                del self._lockouts[key]
            
            # Remove old failed attempts
            cutoff_time = now - self.lockout_duration * 2
            expired_attempts = []
            
            for key, attempts in self._failed_attempts.items():
                # Remove old attempts from queue
                while attempts and attempts[0] < cutoff_time:
                    attempts.popleft()
                
                # If no recent attempts, mark for removal
                if not attempts:
                    expired_attempts.append(key)
            
            for key in expired_attempts:
                del self._failed_attempts[key]
            
            self._last_cleanup = now
            
            if expired_lockouts or expired_attempts:
                log.debug(
                    f"Cleanup: removed {len(expired_lockouts)} expired lockouts "
                    f"and {len(expired_attempts)} old attempt records"
                )


# Global rate limiter instances
_api_rate_limiter: Optional[SlidingWindowRateLimiter] = None
_login_protection: Optional[LoginBruteForceProtection] = None
_limiter_lock = threading.Lock()


def get_api_rate_limiter(max_requests: int = 100, window_seconds: int = 60) -> SlidingWindowRateLimiter:
    """Get or create global API rate limiter.
    
    Args:
        max_requests: Maximum requests per window
        window_seconds: Time window in seconds
    
    Returns:
        SlidingWindowRateLimiter instance
    """
    global _api_rate_limiter
    
    with _limiter_lock:
        if _api_rate_limiter is None:
            _api_rate_limiter = SlidingWindowRateLimiter(max_requests, window_seconds)
            log.info(f"Initialized API rate limiter: {max_requests} req/{window_seconds}s")
        
        return _api_rate_limiter


def get_login_protection(
    max_attempts: int = 5,
    lockout_duration: int = 600
) -> LoginBruteForceProtection:
    """Get or create global login protection.
    
    Args:
        max_attempts: Maximum failed attempts before lockout
        lockout_duration: Lockout duration in seconds
    
    Returns:
        LoginBruteForceProtection instance
    """
    global _login_protection
    
    with _limiter_lock:
        if _login_protection is None:
            _login_protection = LoginBruteForceProtection(
                max_attempts=max_attempts,
                lockout_duration=lockout_duration
            )
            log.info(
                f"Initialized login protection: {max_attempts} attempts, "
                f"{lockout_duration}s lockout"
            )
        
        return _login_protection
