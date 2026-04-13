"""
parsers.py — Regex extractors for emails and phone numbers from Instagram bios.
"""

import re
from typing import Optional

# ---------------------------------------------------------------------------
# Email patterns
# ---------------------------------------------------------------------------

# Standard email: user@domain.com
_EMAIL_STANDARD = r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"

# Obfuscated variants people write in bios to avoid bots:
#   user [at] domain [dot] com
#   user(at)domain(dot)com
#   user AT domain DOT com
_EMAIL_OBFUSCATED = (
    r"[a-zA-Z0-9._%+\-]+"
    r"\s*(?:\[at\]|\(at\)|at)\s*"
    r"[a-zA-Z0-9.\-]+"
    r"\s*(?:\[dot\]|\(dot\)|dot)\s*"
    r"[a-zA-Z]{2,}"
)

_EMAIL_RE = re.compile(
    rf"(?:{_EMAIL_STANDARD})|(?:{_EMAIL_OBFUSCATED})",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Phone patterns
# ---------------------------------------------------------------------------

# Covers formats like:
#   +54 9 11 1234-5678
#   +1 (555) 123-4567
#   0800 333 1234
#   5491112345678  (plain digits, 7–15 digits with optional country code)
_PHONE_RE = re.compile(
    r"(?:\+?\d{1,3}[\s\-.]?)?"          # optional country code
    r"(?:\(?\d{1,4}\)?[\s\-.]?)?"       # optional area code
    r"\d{3,5}"                           # first digit group
    r"[\s\-.]?"                          # separator
    r"\d{3,5}"                           # second digit group
    r"(?:[\s\-.]?\d{1,5})?",            # optional third group
    re.VERBOSE,
)

# Minimum digits a match must contain to be considered a phone number
# (avoids matching years, zip codes, etc.)
_MIN_PHONE_DIGITS = 7


def _normalize_email(raw: str) -> str:
    """Convert obfuscated email notation to standard format."""
    result = raw.lower().strip()
    result = re.sub(r"\s*(?:\[at\]|\(at\))\s*", "@", result, flags=re.IGNORECASE)
    result = re.sub(r"\s*(?:\[dot\]|\(dot\))\s*", ".", result, flags=re.IGNORECASE)
    # Remove remaining spaces (can appear in obfuscated variants like "user at domain")
    # Only collapse the space around "at" — already handled above for bracket forms.
    # For plain "at" without brackets we do a targeted replacement:
    result = re.sub(r"\s+at\s+", "@", result, flags=re.IGNORECASE)
    result = re.sub(r"\s+dot\s+", ".", result, flags=re.IGNORECASE)
    return result.strip()


def extract_emails(text: Optional[str]) -> list[str]:
    """
    Return a deduplicated list of emails found in *text*.

    Args:
        text: Raw string to scan (e.g. Instagram bio or external_url).

    Returns:
        List of normalized email strings, empty list if none found.
    """
    if not text:
        return []

    seen: set[str] = set()
    results: list[str] = []

    for match in _EMAIL_RE.finditer(text):
        normalized = _normalize_email(match.group())
        # Basic sanity check: must contain exactly one @
        if normalized.count("@") == 1 and "." in normalized.split("@")[1]:
            if normalized not in seen:
                seen.add(normalized)
                results.append(normalized)

    return results


def extract_phones(text: Optional[str]) -> list[str]:
    """
    Return a deduplicated list of phone numbers found in *text*.

    Only returns matches that contain at least _MIN_PHONE_DIGITS digits
    to filter out short numeric sequences (prices, dates, etc.).

    Args:
        text: Raw string to scan.

    Returns:
        List of phone strings as found (not normalized), empty list if none.
    """
    if not text:
        return []

    seen: set[str] = set()
    results: list[str] = []

    for match in _PHONE_RE.finditer(text):
        raw = match.group().strip()
        digit_count = sum(c.isdigit() for c in raw)
        if digit_count >= _MIN_PHONE_DIGITS:
            if raw not in seen:
                seen.add(raw)
                results.append(raw)

    return results
