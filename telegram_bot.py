
"""Safe Telegram message sender for Crypto Opportunity Scanner.

Importing this module never sends messages.
The default mode is dry-run.
"""

from __future__ import annotations

import math
from typing import Any

import requests
import config


TELEGRAM_MAX_MESSAGE_LENGTH = 4096


def _get_timeout() -> float:
    """Return a validated request timeout."""
    try:
        timeout = float(config.REQUEST_TIMEOUT_SECONDS)
    except (TypeError, ValueError, OverflowError):
        timeout = 20.0

    if not math.isfinite(timeout) or timeout <= 0:
        timeout = 20.0

    return timeout


def send_telegram_message(
    message: str,
    *,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Send one Telegram message, or validate it in dry-run mode.

    Real network requests occur only when dry_run=False.
    """
    if not isinstance(dry_run, bool):
        raise TypeError("dry_run must be a boolean.")

    if not isinstance(message, str) or not message.strip():
        return {
            "ok": False,
            "status": "INVALID_MESSAGE",
            "sent": False,
            "error": "Message must be a non-empty string.",
        }

    if len(message) > TELEGRAM_MAX_MESSAGE_LENGTH:
        return {
            "ok": False,
            "status": "MESSAGE_TOO_LONG",
            "sent": False,
            "error": (
                f"Message exceeds {TELEGRAM_MAX_MESSAGE_LENGTH} characters."
            ),
        }

    # The default mode never makes a network request.
    if dry_run:
        return {
            "ok": True,
            "status": "DRY_RUN",
            "sent": False,
            "message_length": len(message),
        }

    if not config.ENABLE_TELEGRAM_ALERTS:
        return {
            "ok": False,
            "status": "DISABLED",
            "sent": False,
            "error": "Telegram alerts are disabled in configuration.",
        }

    token = str(config.TELEGRAM_BOT_TOKEN or "").strip()
    chat_id = str(config.TELEGRAM_CHAT_ID or "").strip()

    if not token or not chat_id:
        return {
            "ok": False,
            "status": "MISSING_CREDENTIALS",
            "sent": False,
            "error": "Telegram bot token or chat ID is missing.",
        }

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    payload = {
        "chat_id": chat_id,
        "text": message,
    }

    try:
        response = requests.post(
            url,
            json=payload,
            timeout=_get_timeout(),
        )
        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict) or data.get("ok") is not True:
            return {
                "ok": False,
                "status": "API_ERROR",
                "sent": False,
                "error": "Telegram API did not confirm the message.",
            }

        result = data.get("result")
        message_id = (
            result.get("message_id")
            if isinstance(result, dict)
            else None
        )

        return {
            "ok": True,
            "status": "SENT",
            "sent": True,
            "message_id": message_id,
        }

    except requests.Timeout:
        return {
            "ok": False,
            "status": "TIMEOUT",
            "sent": False,
            "error": "Telegram request timed out.",
        }

    except requests.RequestException:
        return {
            "ok": False,
            "status": "REQUEST_ERROR",
            "sent": False,
            "error": "Telegram network request failed.",
        }

    except (ValueError, TypeError):
        return {
            "ok": False,
            "status": "INVALID_RESPONSE",
            "sent": False,
            "error": "Telegram returned an invalid response.",
        }


def send_telegram_report(
    messages: str | list[str] | tuple[str, ...],
    *,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Process report messages in order.

    By default, all messages are checked without being sent.
    When real sending is explicitly enabled, processing stops
    at the first failed message.
    """
    if not isinstance(dry_run, bool):
        raise TypeError("dry_run must be a boolean.")

    if isinstance(messages, str):
        message_list = [messages]
    elif isinstance(messages, (list, tuple)):
        message_list = list(messages)
    else:
        return {
            "ok": False,
            "status": "INVALID_MESSAGES",
            "total": 0,
            "processed": 0,
            "sent_count": 0,
            "results": [],
        }

    if not message_list:
        return {
            "ok": False,
            "status": "EMPTY_REPORT",
            "total": 0,
            "processed": 0,
            "sent_count": 0,
            "results": [],
        }

    results = []

    for message in message_list:
        result = send_telegram_message(
            message,
            dry_run=dry_run,
        )
        results.append(result)

        if not result["ok"]:
            break

    processed = len(results)
    sent_count = sum(
        1 for result in results if result.get("sent") is True
    )
    success = all(result["ok"] for result in results)

    if dry_run and success:
        status = "DRY_RUN"
    elif success:
        status = "SENT"
    elif sent_count:
        status = "PARTIAL_FAILURE"
    else:
        status = "FAILED"

    return {
        "ok": success,
        "status": status,
        "total": len(message_list),
        "processed": processed,
        "sent_count": sent_count,
        "results": results,
    }
