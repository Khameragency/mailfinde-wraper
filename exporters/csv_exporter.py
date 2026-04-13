"""
csv_exporter.py — Write scraped profiles to a CSV file.
"""

import csv
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

COLUMNS = [
    "username",
    "full_name",
    "email",
    "phone",
    "website",
    "location",
    "bio",
    "is_business",
    "business_category",
    "followers_count",
    "following_count",
]


def export_csv(profiles: list[dict[str, Any]], output_path: str) -> int:
    """
    Write *profiles* to a CSV file at *output_path*.

    Args:
        profiles:    List of enriched profile dicts.
        output_path: Destination file path (including filename).

    Returns:
        Number of rows written.
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for profile in profiles:
            row = _to_row(profile)
            writer.writerow(row)

    logger.info("CSV exported: %s (%d rows)", output_path, len(profiles))
    return len(profiles)


def _to_row(profile: dict[str, Any]) -> dict[str, Any]:
    return {
        "username": profile.get("username", ""),
        "full_name": profile.get("full_name", ""),
        "email": profile.get("email", ""),
        "phone": profile.get("phone", ""),
        "website": profile.get("website", ""),
        "location": profile.get("location", ""),
        "bio": profile.get("biography", ""),
        "is_business": profile.get("is_business", False),
        "business_category": profile.get("business_category", ""),
        "followers_count": profile.get("followers_count", ""),
        "following_count": profile.get("following_count", ""),
    }
