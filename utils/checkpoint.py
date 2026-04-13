"""
checkpoint.py — Incremental JSONL persistence and Ctrl+C signal handling.
"""

import json
import logging
import os
import signal
import sys
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

_CHECKPOINTS_DIR = Path("checkpoints")


class Checkpoint:
    """
    Manages incremental saving of scraped profiles to a JSONL file.

    On every save_profile() call, the profile is immediately appended to disk.
    The cursor (pagination state) and set of processed user_ids are persisted
    in a separate JSON metadata file.

    Usage:
        cp = Checkpoint("cocacola")
        cp.install_signal_handler()   # handles Ctrl+C gracefully

        if cp.exists():
            resume = input("Resume? [y/n]: ").lower() == "y"
            if not resume:
                cp.clear()

        for profile in ...:
            cp.save_profile(profile)
            cp.update_cursor(new_cursor)
    """

    def __init__(self, target_username: str, save_every: int = 100):
        self.target = target_username
        self.save_every = save_every
        self._dir = _CHECKPOINTS_DIR
        self._dir.mkdir(parents=True, exist_ok=True)

        self._data_file = self._dir / f"{target_username}.jsonl"
        self._meta_file = self._dir / f"{target_username}.meta.json"

        # In-memory state
        self.processed_ids: set[str] = set()
        self.cursor: Optional[str] = None
        self._pending_count: int = 0

        self._load_meta()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def exists(self) -> bool:
        """True if a checkpoint exists for this target."""
        return self._meta_file.exists() and self._data_file.exists()

    def save_profile(self, profile: dict[str, Any]) -> None:
        """Append a single profile to the JSONL file and update processed_ids."""
        uid = str(profile.get("user_id", profile.get("username", "")))
        self.processed_ids.add(uid)

        with self._data_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(profile, ensure_ascii=False) + "\n")

        self._pending_count += 1
        if self._pending_count >= self.save_every:
            self._save_meta()
            self._pending_count = 0

    def update_cursor(self, cursor: Optional[str]) -> None:
        """Store the current pagination cursor."""
        self.cursor = cursor

    def load_profiles(self) -> list[dict[str, Any]]:
        """Read all previously saved profiles from disk."""
        if not self._data_file.exists():
            return []
        profiles = []
        with self._data_file.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        profiles.append(json.loads(line))
                    except json.JSONDecodeError:
                        logger.warning("Skipping malformed checkpoint line.")
        return profiles

    def flush(self) -> None:
        """Force-write metadata to disk (call on Ctrl+C or before exit)."""
        self._save_meta()
        logger.info(
            "Checkpoint flushed: %d profiles, cursor=%s",
            len(self.processed_ids),
            self.cursor,
        )

    def clear(self) -> None:
        """Delete checkpoint files (call on successful completion)."""
        for path in (self._data_file, self._meta_file):
            if path.exists():
                path.unlink()
        self.processed_ids.clear()
        self.cursor = None
        logger.info("Checkpoint cleared for %s.", self.target)

    def install_signal_handler(self) -> None:
        """Install a SIGINT handler so Ctrl+C triggers a clean checkpoint save."""
        def _handler(sig, frame):
            print("\n[!] Interrupted. Saving checkpoint before exit...")
            self.flush()
            sys.exit(0)

        signal.signal(signal.SIGINT, _handler)
        logger.debug("SIGINT handler installed.")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _save_meta(self) -> None:
        meta = {
            "target": self.target,
            "cursor": self.cursor,
            "processed_ids": list(self.processed_ids),
        }
        tmp = self._meta_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._meta_file)  # atomic replace

    def _load_meta(self) -> None:
        if not self._meta_file.exists():
            return
        try:
            meta = json.loads(self._meta_file.read_text(encoding="utf-8"))
            self.processed_ids = set(meta.get("processed_ids", []))
            self.cursor = meta.get("cursor")
            logger.info(
                "Checkpoint loaded: %d profiles already processed.",
                len(self.processed_ids),
            )
        except (json.JSONDecodeError, KeyError):
            logger.warning("Checkpoint metadata corrupted, starting fresh.")
