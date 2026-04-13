"""
scraper.py — Instagram Follower Scraper CLI — Metrika/MXM
"""

import argparse
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from instagrapi import Client
from instagrapi.exceptions import (
    BadPassword,
    ChallengeRequired,
    LoginRequired,
    PrivateError,
    ReloginAttemptExceeded,
    UserNotFound,
)

import config
from extractors.followers import get_account_info, iter_followers
from extractors.profile import enrich_profile
from exporters.csv_exporter import export_csv
from exporters.json_exporter import export_json
from utils.checkpoint import Checkpoint
from utils.logger import setup_logger
from utils.proxy import ProxyPool
from utils.rate_limiter import RateLimiter

load_dotenv()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scraper.py",
        description="Instagram Follower Scraper — Metrika/MXM",
    )
    parser.add_argument("username", help="Target Instagram username (without @)")
    parser.add_argument(
        "--format", choices=["csv", "json"], default=config.DEFAULT_FORMAT,
        help="Output format (default: csv)",
    )
    parser.add_argument(
        "--limit", type=int, default=None, metavar="N",
        help="Extract only the first N followers",
    )
    parser.add_argument(
        "--delay", type=float, default=config.DEFAULT_DELAY_SECONDS, metavar="SECONDS",
        help=f"Base delay between requests in seconds (default: {config.DEFAULT_DELAY_SECONDS})",
    )
    parser.add_argument(
        "--proxy-file", default=None, metavar="PATH",
        help="File with proxy list (one per line)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Show account info only, do not scrape",
    )
    parser.add_argument(
        "--resume", action="store_true",
        help="Resume from last checkpoint for this username",
    )
    parser.add_argument(
        "--output-dir", default=str(config.OUTPUT_DIR), metavar="PATH",
        help=f"Output directory (default: {config.OUTPUT_DIR})",
    )
    parser.add_argument(
        "--checkpoint-every", type=int, default=config.DEFAULT_CHECKPOINT_EVERY, metavar="N",
        help=f"Save checkpoint every N profiles (default: {config.DEFAULT_CHECKPOINT_EVERY})",
    )
    return parser


# ---------------------------------------------------------------------------
# Session
# ---------------------------------------------------------------------------

def login(proxy_pool: ProxyPool) -> Client:
    ig_user = os.getenv("IG_USERNAME")
    ig_sessionid = os.getenv("IG_SESSIONID")
    ig_pass = os.getenv("IG_PASSWORD")

    if not ig_user:
        print("[ERROR] IG_USERNAME must be set in .env or environment.")
        sys.exit(1)

    client = Client()

    if proxy_pool.has_proxies:
        client.set_proxy(proxy_pool.current_proxy)

    # Priority 1: sessionid from browser (bypasses IP restrictions)
    if ig_sessionid:
        # URL-decode in case it came from browser copy (e.g. %3A -> :)
        from urllib.parse import unquote
        sessionid = unquote(ig_sessionid)
        try:
            client.login_by_sessionid(sessionid)
            logging.info("Logged in via sessionid as @%s", ig_user)
            return client
        except Exception as exc:
            logging.warning("sessionid login failed (%s), trying password...", exc)

    # Priority 2: saved session file
    if ig_pass:
        session_file = Path(f".session_{ig_user}.json")
        if session_file.exists():
            try:
                client.load_settings(session_file)
                client.login(ig_user, ig_pass)
                logging.info("Session restored from %s", session_file)
                return client
            except Exception:
                logging.warning("Saved session invalid, logging in fresh.")

        # Priority 3: fresh login
        try:
            client.login(ig_user, ig_pass)
            client.dump_settings(session_file)
            logging.info("Logged in as @%s", ig_user)
        except BadPassword:
            print("[ERROR] Invalid Instagram credentials. Check IG_USERNAME / IG_PASSWORD.")
            sys.exit(1)
        except ChallengeRequired:
            print(
                "[ERROR] Instagram requires a security challenge (2FA or email verify).\n"
                "Log in manually on a browser first, then retry."
            )
            sys.exit(1)
        except ReloginAttemptExceeded:
            print("[ERROR] Too many login attempts. Wait before retrying.")
            sys.exit(1)
    else:
        print("[ERROR] No IG_SESSIONID or IG_PASSWORD found in .env.")
        sys.exit(1)

    return client


# ---------------------------------------------------------------------------
# Dry-run
# ---------------------------------------------------------------------------

def run_dry_run(client: Client, username: str) -> None:
    try:
        info = get_account_info(client, username)
    except UserNotFound:
        print(f"[ERROR] Account @{username} not found.")
        sys.exit(1)
    except PrivateError:
        print(f"[ERROR] Account @{username} is private — cannot scrape.")
        sys.exit(1)

    print(f"\n--- Dry Run: @{username} ---")
    print(f"  Full name     : {info['full_name']}")
    print(f"  Followers     : {info['follower_count']:,}")
    print(f"  Following     : {info['following_count']:,}")
    print(f"  Is public     : {not info['is_private']}")
    print(f"  Is business   : {info['is_business']}")
    print(f"  Bio           : {(info['biography'] or '')[:100]}")
    print()


# ---------------------------------------------------------------------------
# Main scrape loop
# ---------------------------------------------------------------------------

def run_scrape(args: argparse.Namespace, client: Client) -> None:
    username = args.username
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path(args.output_dir)
    failed_path = str(output_dir / f"{username}_failed.txt")

    rate_limiter = RateLimiter(base_delay=args.delay)
    checkpoint = Checkpoint(username, save_every=args.checkpoint_every)
    checkpoint.install_signal_handler()

    # Handle checkpoint resume
    already_processed: set[str] = set()
    start_cursor: str | None = None

    if checkpoint.exists():
        if args.resume:
            logging.info("Resuming from checkpoint.")
            already_processed = checkpoint.processed_ids
            start_cursor = checkpoint.cursor
        else:
            answer = input(
                f"[?] Checkpoint found for @{username} "
                f"({len(checkpoint.processed_ids)} profiles). Resume? [y/N]: "
            ).strip().lower()
            if answer == "y":
                already_processed = checkpoint.processed_ids
                start_cursor = checkpoint.cursor
            else:
                checkpoint.clear()

    # Validate target account
    try:
        target_info = get_account_info(client, username)
    except UserNotFound:
        print(f"[ERROR] Account @{username} not found.")
        sys.exit(1)
    except PrivateError:
        print(f"[ERROR] Account @{username} is private.")
        sys.exit(1)

    target_user_id = target_info["user_id"]
    total_followers = target_info["follower_count"]

    print(f"\n[>] Scraping followers of @{username} ({total_followers:,} followers)")
    if args.limit:
        print(f"[>] Limit set: {args.limit}")
    print()

    # Counters
    processed = len(already_processed)
    emails_found = 0
    phones_found = 0
    private_skipped = 0
    errors = 0

    proxy_pool = ProxyPool(args.proxy_file) if args.proxy_file else ProxyPool()

    try:
        for follower in iter_followers(
            client=client,
            target_user_id=target_user_id,
            rate_limiter=rate_limiter,
            already_processed=already_processed,
            start_cursor=start_cursor,
            limit=args.limit,
        ):
            checkpoint.update_cursor(None)  # iter_followers manages cursor internally

            profile = enrich_profile(
                client=client,
                follower=follower,
                rate_limiter=rate_limiter,
                failed_log_path=failed_path,
            )

            if profile is None:
                # Private or unrecoverable error
                if follower.get("username"):
                    private_skipped += 1
                else:
                    errors += 1
                # Still mark as processed so we don't retry on resume
                checkpoint.save_profile({
                    "user_id": follower["user_id"],
                    "username": follower["username"],
                    "skipped": True,
                })
                continue

            checkpoint.save_profile(profile)
            processed += 1

            if profile.get("email"):
                emails_found += 1
            if profile.get("phone"):
                phones_found += 1

            # Progress line
            pct = (processed / total_followers * 100) if total_followers else 0
            print(
                f"\r  Processed: {processed:,} / ~{total_followers:,} ({pct:.1f}%) "
                f"| Emails: {emails_found} | Phones: {phones_found}",
                end="",
                flush=True,
            )

            rate_limiter.wait()

            # Rotate proxy periodically
            if proxy_pool.has_proxies and processed % 50 == 0:
                new_proxy = proxy_pool.rotate()
                if new_proxy:
                    client.set_proxy(new_proxy)

    except RuntimeError as exc:
        # Raised by rate_limiter when backoff exceeds max or all proxies fail
        print(f"\n[ERROR] {exc}")
        checkpoint.flush()
        sys.exit(1)

    print()  # newline after progress

    # Export
    all_profiles = [p for p in checkpoint.load_profiles() if not p.get("skipped")]

    ext = args.format
    out_file = str(output_dir / f"{username}_{timestamp}.{ext}")

    if ext == "csv":
        export_csv(all_profiles, out_file)
    else:
        export_json(all_profiles, out_file)

    checkpoint.clear()

    # Summary
    print("\n" + "=" * 50)
    print(f"  Scrape complete for @{username}")
    print(f"  Total followers (est.)  : {total_followers:,}")
    print(f"  Profiles processed      : {processed:,}")
    print(f"  Emails found            : {emails_found:,}")
    print(f"  Phones found            : {phones_found:,}")
    print(f"  Private / skipped       : {private_skipped:,}")
    print(f"  Errors                  : {errors:,}")
    print(f"  Output file             : {out_file}")
    print("=" * 50 + "\n")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    setup_logger(args.username)

    proxy_pool = ProxyPool(args.proxy_file) if args.proxy_file else ProxyPool()
    client = login(proxy_pool)

    if args.dry_run:
        run_dry_run(client, args.username)
    else:
        run_scrape(args, client)


if __name__ == "__main__":
    main()
