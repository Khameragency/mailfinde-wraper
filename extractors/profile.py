"""
profile.py — Enrich a basic follower dict with full public profile data.
"""

import logging
from typing import Optional

from instagrapi import Client
from instagrapi.exceptions import PrivateError, UserNotFound

from extractors.parsers import extract_emails, extract_phones
from utils.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)

_MAX_RETRIES = 3


def enrich_profile(
    client: Client,
    follower: dict,
    rate_limiter: RateLimiter,
    failed_log_path: Optional[str] = None,
) -> Optional[dict]:
    """
    Visit the Instagram profile for *follower* and return an enriched dict.

    Private profiles are skipped (returns None, nothing written to failed log).
    Network errors are retried up to _MAX_RETRIES times; on final failure the
    username is appended to *failed_log_path* and None is returned.

    Args:
        client:          Authenticated instagrapi Client.
        follower:        Dict with at least {user_id, username, full_name}.
        rate_limiter:    RateLimiter instance.
        failed_log_path: Path to append failed usernames to.

    Returns:
        Enriched profile dict, or None if skipped/failed.
    """
    username = follower.get("username", "")
    user_id = follower.get("user_id", "")

    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            info = client.user_info(user_id)
            rate_limiter.reset_backoff()
            break
        except PrivateError:
            logger.debug("Skipping private profile: @%s", username)
            return None
        except UserNotFound:
            logger.warning("User not found: @%s — skipping.", username)
            return None
        except Exception as exc:
            error_str = str(exc).lower()
            if "429" in error_str or "rate" in error_str or "throttle" in error_str:
                logger.warning("Rate limited while enriching @%s.", username)
                rate_limiter.on_rate_limited()
                # Don't count rate limit hits as retries
                attempt -= 1
                continue
            logger.warning(
                "Error enriching @%s (attempt %d/%d): %s",
                username, attempt, _MAX_RETRIES, exc,
            )
            if attempt >= _MAX_RETRIES:
                _record_failed(username, failed_log_path)
                return None
    else:
        # Loop completed without break — all retries failed
        _record_failed(username, failed_log_path)
        return None

    # Extract emails and phones from bio + external url
    bio = info.biography or ""
    external_url = str(info.external_url) if info.external_url else ""

    emails_from_bio = extract_emails(bio)
    emails_from_url = extract_emails(external_url)  # sometimes email is in URL params
    all_emails = list(dict.fromkeys(emails_from_bio + emails_from_url))

    phones_from_bio = extract_phones(bio)

    # Prefer official business fields when available
    business_email = getattr(info, "business_email", None) or None
    business_phone = getattr(info, "business_phone_number", None) or None

    if business_email and business_email not in all_emails:
        all_emails.insert(0, business_email)

    if business_phone and business_phone not in phones_from_bio:
        phones_from_bio.insert(0, business_phone)

    return {
        "user_id": user_id,
        "username": username,
        "full_name": info.full_name or follower.get("full_name", ""),
        "biography": bio,
        "email": all_emails[0] if all_emails else "",
        "all_emails": all_emails,
        "phone": phones_from_bio[0] if phones_from_bio else "",
        "all_phones": phones_from_bio,
        "website": external_url,
        "location": getattr(info, "city_name", None) or "",
        "is_business": bool(info.is_business),
        "business_category": getattr(info, "business_category_name", None) or "",
        "followers_count": info.follower_count,
        "following_count": info.following_count,
        "is_private": info.is_private,
    }


def _record_failed(username: str, path: Optional[str]) -> None:
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(username + "\n")
    except OSError as e:
        logger.error("Could not write to failed log %s: %s", path, e)
