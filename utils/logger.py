"""
logger.py — Logging setup: console + rotating file handler.
"""

import logging
import sys
from datetime import datetime
from pathlib import Path

_LOGS_DIR = Path("logs")


def setup_logger(target_username: str, level: int = logging.INFO) -> logging.Logger:
    """
    Configure root logger with:
      - Console handler (INFO+, human-friendly format)
      - File handler (DEBUG+, full format with timestamps)

    Log file: logs/{target_username}_{YYYYMMDD_HHMMSS}.log

    Returns the root logger so all module-level loggers inherit config.
    """
    _LOGS_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = _LOGS_DIR / f"{target_username}_{timestamp}.log"

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)  # capture everything; handlers filter

    # -- Console handler --------------------------------------------------
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(level)
    console.setFormatter(logging.Formatter("%(levelname)-8s %(message)s"))

    # -- File handler -----------------------------------------------------
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)-8s %(name)s — %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )

    root.addHandler(console)
    root.addHandler(file_handler)

    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    root.info("Logging to %s", log_file)
    return root
