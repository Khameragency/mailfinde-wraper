"""
followers.py — Fetch the follower list of a public Instagram account.
"""

import logging
from typing import Generator, Optional

from instagrapi import Client
from instagrapi.exceptions import (
    ChallengeRequired,
    LoginRequired,
    PrivateError,
    UserNotFound,
)

from utils.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)


def get_account_info(client: Client, username: str) -> dict:
    """
    Return basic public info for *username*.
    Raises UserNotFound if the account doesn't exist.
    Raises PrivateError if the account is private.
    """
    user = client.user_info_by_username(username)
    if user.is_private:
        raise PrivateError(f"Account @{username} is private.")
    return {
        "user_id": str(user.pk),
        "username": user.username,
        "full_name": user.full_name,
        "follower_count": user.follower_count,
        "following_count": user.following_count,
        "is_business": user.is_business,
        "is_private": user.is_private,
        "biography": user.biography,
        "external_url": str(user.external_url) if user.external_url else None,
    }


def iter_followers(
    client: Client,
    target_user_id: str,
    rate_limiter: RateLimiter,
    already_processed: Optional[set[str]] = None,
    start_cursor: Optional[str] = None,
    limit: Optional[int] = None,
) -> Generator[dict, None, None]:
    """
    Yield basic follower dicts (user_id, username, full_name) for *target_user_id*.

    Handles pagination automatically. Skips user_ids present in *already_processed*.

    Args:
        client:            Authenticated instagrapi Client.
        target_user_id:    The numeric user ID of the target account.
        rate_limiter:      RateLimiter instance to pace requests.
        already_processed: Set of user_id strings to skip (checkpoint resume).
        start_cursor:      Pagination cursor to resume from.
        limit:             Stop after yielding this many followers (None = all).

    Yields:
        dict with keys: user_id, username, full_name
    """
    already_processed = already_processed or set()
    yielded = 0
    max_retries = 3

    # instagrapi exposes user_followers() which handles pagination internally.
    # We use the lower-level _api call so we can pass a cursor for resumption.
    next_cursor = start_cursor

    while True:
        retries = 0
        followers_page = None

        while retries < max_retries:
            try:
                followers_page, next_cursor = client.user_followers_v1_chunk(
                    user_id=target_user_id,
                    max_amount=200,
                    max_id=next_cursor or "",
                )
                rate_limiter.reset_backoff()
                break
            except (ChallengeRequired, LoginRequired) as exc:
                logger.error("Session error: %s", exc)
                raise
            except Exception as exc:
                error_str = str(exc).lower()
                if "429" in error_str or "rate" in error_str or "throttle" in error_str:
                    logger.warning("Rate limited during follower fetch.")
                    rate_limiter.on_rate_limited()
                else:
                    retries += 1
                    logger.warning(
                        "Error fetching followers (attempt %d/%d): %s",
                        retries, max_retries, exc,
                    )
                    if retries >= max_retries:
                        raise

        if not followers_page:
            break

        for user in followers_page:
            uid = str(user.pk)
            if uid in already_processed:
                continue

            yield {
                "user_id": uid,
                "username": user.username,
                "full_name": user.full_name,
            }

            yielded += 1
            if limit and yielded >= limit:
                return

        rate_limiter.wait()

        if not next_cursor:
            break
