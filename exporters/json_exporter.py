"""
json_exporter.py — Write scraped profiles to a JSON file.
"""

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def export_json(profiles: list[dict[str, Any]], output_path: str) -> int:
    """
    Write *profiles* to a pretty-printed JSON file at *output_path*.

    Args:
        profiles:    List of enriched profile dicts.
        output_path: Destination file path (including filename).

    Returns:
        Number of records written.
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        json.dump(profiles, f, ensure_ascii=False, indent=2)

    logger.info("JSON exported: %s (%d records)", output_path, len(profiles))
    return len(profiles)
