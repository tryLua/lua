import argparse
import logging
import os
import sys
from pathlib import Path
import time

from dotenv import load_dotenv


# Allow `from src...` imports when executing this file directly from `scripts/`.
API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description="Send a test log through the API logger (optionally to Slack).")
    parser.add_argument(
        "--level",
        default="ERROR",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        help="Log level to emit (default: ERROR).",
    )
    parser.add_argument(
        "--message",
        default="Slack alert test from local dev",
        help="Message to send (default: a simple test message).",
    )
    parser.add_argument(
        "--sleep-seconds",
        type=float,
        default=2.0,
        help="Seconds to wait for background webhook send (default: 2).",
    )
    args = parser.parse_args()

    # Load apps/api/.env when running locally.
    load_dotenv()

    # Configure logging (attaches Slack handler when SLACK_WEBHOOK_URL is set).
    from src.utils.logging import configure_logging, bind_log_context, reset_log_context

    configure_logging(force=True)

    # Add some context so the Slack message shows non-empty ids.
    tokens = bind_log_context(request_id="slack-test", user_id="local", job_id="-")
    try:
        logger = logging.getLogger("slack_test")
        level = getattr(logging, args.level)
        logger.log(level, args.message)

        # Slack webhook is sent on a daemon thread; wait briefly so it can fire.
        time.sleep(max(0.0, args.sleep_seconds))
    finally:
        reset_log_context(tokens)

    # Avoid printing secrets; just confirm what we attempted.
    has_webhook = bool(os.getenv("SLACK_WEBHOOK_URL"))
    print(
        f"Emitted {args.level} log. SLACK_WEBHOOK_URL is {'set' if has_webhook else 'NOT set'}; "
        "check your Slack channel if set."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
