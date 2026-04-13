"""
config.py — Default values for the scraper. Override via CLI flags or .env.
"""

from pathlib import Path

# Directories
OUTPUT_DIR = Path("output")
LOGS_DIR = Path("logs")
CHECKPOINTS_DIR = Path("checkpoints")

# Rate limiting
DEFAULT_DELAY_SECONDS: float = 2.0
JITTER_PCT: float = 0.30           # ±30% random jitter on every delay

# Checkpointing
DEFAULT_CHECKPOINT_EVERY: int = 100

# Retries
MAX_RETRIES: int = 3

# Backoff (seconds)
BACKOFF_START: int = 60
BACKOFF_MAX: int = 900             # 15 minutes

# Output
DEFAULT_FORMAT: str = "csv"        # "csv" or "json"
