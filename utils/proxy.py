"""
proxy.py — Proxy pool management with automatic rotation and failure tracking.
"""

import logging
import random
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class ProxyPool:
    """
    Loads a list of proxies from a file and rotates through them.
    Marks proxies as inactive if they fail; raises when the pool is exhausted.

    File format (one proxy per line):
        protocol://ip:port
        protocol://user:pass@ip:port

    Lines starting with # or empty lines are ignored.
    """

    def __init__(self, proxy_file: Optional[str] = None):
        self._active: list[str] = []
        self._failed: list[str] = []
        self._current_index: int = 0

        if proxy_file:
            self._load(proxy_file)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def has_proxies(self) -> bool:
        return bool(self._active)

    @property
    def current_proxy(self) -> Optional[str]:
        """Return the currently selected proxy, or None if no proxies loaded."""
        if not self._active:
            return None
        return self._active[self._current_index % len(self._active)]

    def as_requests_dict(self) -> Optional[dict]:
        """
        Return the current proxy formatted for the `requests` library:
            {"http": "...", "https": "..."}
        Returns None if no proxy is configured.
        """
        proxy = self.current_proxy
        if proxy is None:
            return None
        return {"http": proxy, "https": proxy}

    def rotate(self) -> Optional[str]:
        """Advance to the next proxy and return it."""
        if not self._active:
            return None
        self._current_index = (self._current_index + 1) % len(self._active)
        new_proxy = self.current_proxy
        logger.info("Rotated to proxy: %s", self._masked(new_proxy))
        return new_proxy

    def mark_failed(self, proxy: Optional[str] = None) -> None:
        """
        Mark the given proxy (or current proxy) as failed and remove it from
        the active pool. Rotates to the next one automatically.
        """
        target = proxy or self.current_proxy
        if target and target in self._active:
            self._active.remove(target)
            self._failed.append(target)
            logger.warning(
                "Proxy marked as failed: %s. Active: %d, Failed: %d",
                self._masked(target),
                len(self._active),
                len(self._failed),
            )
            if not self._active:
                raise RuntimeError("All proxies have failed. Cannot continue.")
            # Keep index in bounds
            self._current_index = self._current_index % len(self._active)

    def shuffle(self) -> None:
        """Randomize proxy order (call once after loading to avoid patterns)."""
        random.shuffle(self._active)
        self._current_index = 0

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load(self, proxy_file: str) -> None:
        path = Path(proxy_file)
        if not path.exists():
            raise FileNotFoundError(f"Proxy file not found: {proxy_file}")

        lines = path.read_text(encoding="utf-8").splitlines()
        for line in lines:
            line = line.strip()
            if line and not line.startswith("#"):
                self._active.append(line)

        if not self._active:
            raise ValueError(f"No valid proxies found in {proxy_file}")

        self.shuffle()
        logger.info("Loaded %d proxies from %s", len(self._active), proxy_file)

    @staticmethod
    def _masked(proxy: Optional[str]) -> str:
        """Mask password in proxy URL for safe logging."""
        if not proxy:
            return "None"
        # protocol://user:PASS@host:port → protocol://user:***@host:port
        import re
        return re.sub(r"(:)([^@/]+)(@)", r"\1***\3", proxy)
