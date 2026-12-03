
"""Connect scanner results to Telegram report formatting and delivery.

The default mode is dry-run. No network request is made unless
the caller explicitly passes dry_run=False.
"""

from __future__ import annotations

from typing import Any

from reporting.telegram_report import (
    DEFAULT_MAX_MESSAGE_LENGTH,
    build_telegram_report,
)
from telegram_bot import send_telegram_report


def run_telegram_pipeline(
    scan_result: dict,
    *,
    dry_run: bool = True,
    max_message_length: int = DEFAULT_MAX_MESSAGE_LENGTH,
) -> dict[str, Any]:
    """Build and deliver a Telegram report from scanner results.

    Args:
        scan_result: Result returned by the market scanner.
        dry_run: True formats and validates messages without sending.
        max_message_length: Maximum length of each Telegram message.

    Returns:
        A dictionary containing report messages and delivery status.

    Raises:
        TypeError: If the input types are invalid.
        ValueError: If the message length is invalid.
    """
    if not isinstance(scan_result, dict):
        raise TypeError("scan_result must be a dictionary.")

    if not isinstance(dry_run, bool):
        raise TypeError("dry_run must be a boolean.")

    # Step 1: Format the scanner output.
    messages = build_telegram_report(
        scan_result,
        max_message_length=max_message_length,
    )

    if not messages:
        return {
            "ok": False,
            "status": "EMPTY_REPORT",
            "dry_run": dry_run,
            "message_count": 0,
            "messages": [],
            "delivery": None,
        }

    # Step 2: Pass the formatted messages to the sender.
    # The sender defaults to safe dry-run behavior.
    delivery = send_telegram_report(
        messages,
        dry_run=dry_run,
    )

    if not isinstance(delivery, dict):
        raise TypeError(
            "Telegram sender returned an invalid result."
        )

    return {
        "ok": delivery.get("ok") is True,
        "status": delivery.get("status", "UNKNOWN"),
        "dry_run": dry_run,
        "message_count": len(messages),
        "messages": messages,
        "delivery": delivery,
    }
