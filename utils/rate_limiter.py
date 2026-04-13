"""
rate_limiter.py — Delay control and exponential backoff for Instagram requests.
"""

import random
import time
import logging

logger = logging.getLogger(__name__)

# Backoff config
_BACKOFF_START_SECONDS = 60
_BACKOFF_MAX_SECONDS = 900   # 15 minutes
_BACKOFF_MULTIPLIER = 2


class RateLimiter:
    """
    Controls request pacing with configurable base delay + random jitter,
    and handles exponential backoff on rate-limit signals.
    """

    def __init__(self, base_delay: float = 2.0, jitter_pct: float = 0.30):
        """
        Args:
            base_delay: Seconds to wait between requests.
            jitter_pct: Fraction of base_delay to add/subtract randomly (default ±30%).
        """
        self.base_delay = base_delay
        self.jitter_pct = jitter_pct
        self._backoff_seconds = _BACKOFF_START_SECONDS
        self._in_backoff = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def wait(self) -> None:
        """Sleep for base_delay ± jitter. Call this between normal requests."""
        delay = self._jittered(self.base_delay)
        logger.debug("Rate limiter sleeping %.2fs", delay)
        time.sleep(delay)

    def on_rate_limited(self) -> None:
        """
        Call this when Instagram returns HTTP 429 or equivalent.
        Sleeps for the current backoff window, then doubles it for next time.
        Raises RuntimeError if backoff exceeds the maximum (abort signal).
        """
        if self._backoff_seconds > _BACKOFF_MAX_SECONDS:
            raise RuntimeError(
                f"Rate limit backoff exceeded {_BACKOFF_MAX_SECONDS}s. "
                "Consider rotating proxies or stopping the session."
            )

        logger.warning(
            "Rate limited. Backing off for %ds (next would be %ds).",
            self._backoff_seconds,
            min(self._backoff_seconds * _BACKOFF_MULTIPLIER, _BACKOFF_MAX_SECONDS),
        )
        time.sleep(self._backoff_seconds)
        self._backoff_seconds = min(
            self._backoff_seconds * _BACKOFF_MULTIPLIER, _BACKOFF_MAX_SECONDS
        )
        self._in_backoff = True

    def reset_backoff(self) -> None:
        """Call this after a successful request to reset the backoff counter."""
        if self._in_backoff:
            logger.info("Backoff reset after successful request.")
        self._backoff_seconds = _BACKOFF_START_SECONDS
        self._in_backoff = False

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _jittered(self, delay: float) -> float:
        """Return delay ± jitter_pct, always >= 0.1s."""
        jitter = delay * self.jitter_pct
        result = delay + random.uniform(-jitter, jitter)
        return max(result, 0.1)
