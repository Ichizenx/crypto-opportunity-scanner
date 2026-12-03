
"""Build evidence-based Telegram reports for Crypto Opportunity Scanner.

Formatting only:
- No network requests.
- No market scanning.
- No trade execution.
- Missing values are never fabricated.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import math


VALID_SIGNALS = {"LONG", "SHORT", "NO_TRADE"}

VALID_SEVERITIES = {
    "NONE",
    "LOW",
    "MEDIUM",
    "HIGH",
    "CRITICAL",
}

DEFAULT_MAX_MESSAGE_LENGTH = 3800


def _mapping(value: Any) -> dict:
    """Return a dictionary or an empty dictionary."""
    return value if isinstance(value, dict) else {}


def _text(value: Any, default: str = "Unknown") -> str:
    """Return safe, non-empty text."""
    if value is None:
        return default

    result = str(value).strip()
    return result if result else default


def _number(value: Any, digits: int = 2) -> str:
    """Format a finite numeric value."""
    if isinstance(value, bool):
        return "N/A"

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return "N/A"

    if not math.isfinite(number):
        return "N/A"

    return f"{number:.{digits}f}"


def _string_list(value: Any) -> list[str]:
    """Return clean, non-empty string items."""
    if not isinstance(value, (list, tuple)):
        return []

    return [
        item.strip()
        for item in value
        if isinstance(item, str) and item.strip()
    ]


def _format_list(value: Any) -> str:
    """Format a list or show N/A."""
    items = _string_list(value)
    return ", ".join(items) if items else "N/A"


def _summary_value(
    summary: dict,
    group: str,
    key: str,
    default: str = "0",
) -> str:
    """Read a summary value from nested or flat structures."""
    nested = _mapping(summary.get(group))

    value = nested.get(key)

    if value is None:
        value = summary.get(key)

    return _text(value, default)


def _candidate_title(candidate: dict) -> str:
    """Build a candidate title."""
    symbol = _text(candidate.get("symbol"), "Unknown symbol")
    exchange = _text(candidate.get("exchange"), "Unknown exchange")

    return f"{symbol} | {exchange}"


def format_candidate(
    candidate: dict,
    rank: int | None = None,
) -> str:
    """Format one candidate's signal and evidence fields."""
    if not isinstance(candidate, dict):
        return "Invalid candidate"

    signal = _text(candidate.get("signal"), "NO_TRADE").upper()

    if signal not in VALID_SIGNALS:
        signal = "NO_TRADE"

    severity = _text(
        candidate.get("conflict_severity"),
        "N/A",
    ).upper()

    if severity not in VALID_SEVERITIES:
        severity = "N/A"

    lines = []

    heading = _candidate_title(candidate)

    if rank is not None:
        heading = f"{rank}. {heading}"

    lines.append(f"📌 {heading}")
    lines.append(f"Signal: {signal}")
    lines.append(
        f"Signal status: {_text(candidate.get('signal_status'))}"
    )
    lines.append(f"Conflict severity: {severity}")

    lines.append(
        "Evidence score: "
        + _number(candidate.get("evidence_score"))
    )
    lines.append(
        "Adjusted evidence score: "
        + _number(candidate.get("adjusted_evidence_score"))
    )
    lines.append(
        "Evidence coverage: "
        + _number(candidate.get("evidence_coverage"))
    )
    lines.append(
        "Evidence quality: "
        + _number(candidate.get("evidence_quality"))
    )
    lines.append(
        "Conflict penalty: "
        + _number(candidate.get("conflict_penalty"))
    )

    lines.append(
        "MTF conflicts: "
        + _format_list(candidate.get("mtf_conflicts"))
    )
    lines.append(
        "Conflicting timeframes: "
        + _format_list(candidate.get("conflicting_timeframes"))
    )
    lines.append(
        "ICT conflicting timeframes: "
        + _format_list(candidate.get("ict_conflicting_timeframes"))
    )

    reasons = _string_list(candidate.get("signal_reasons"))

    lines.append(
        "Reasons: "
        + ("; ".join(reasons) if reasons else "N/A")
    )

    errors = _string_list(candidate.get("signal_errors"))

    if errors:
        lines.append("Signal errors: " + "; ".join(errors))

    lines.append("Automatic trading: DISABLED")

    return "\n".join(lines)


def build_signal_summary_text(summary: dict) -> str:
    """Format aggregate signal and conflict statistics."""
    summary = _mapping(summary)

    lines = [
        "📊 SIGNAL SUMMARY",
        f"Total: {_text(summary.get('total'), '0')}",
        f"Analyzed: {_text(summary.get('analyzed'), '0')}",
        f"Errors: {_text(summary.get('errors'), '0')}",
        "",
        "Signals:",
        f"LONG: {_summary_value(summary, 'signals', 'LONG')}",
        f"SHORT: {_summary_value(summary, 'signals', 'SHORT')}",
        f"NO_TRADE: {_summary_value(summary, 'signals', 'NO_TRADE')}",
        "",
        "Conflict severity:",
    ]

    for name in (
        "NONE",
        "LOW",
        "MEDIUM",
        "HIGH",
        "CRITICAL",
    ):
        lines.append(
            f"{name}: {_summary_value(summary, 'conflict_severity', name)}"
        )

    lines.extend([
        "",
        "Candidates with MTF conflicts: "
        + _text(summary.get("mtf_conflict_candidates"), "0"),
        "Candidates with ICT conflicts: "
        + _text(summary.get("ict_conflict_candidates"), "0"),
    ])

    return "\n".join(lines)


def _split_text(text: str, max_length: int) -> list[str]:
    """Split long reports while preserving complete lines when possible."""
    if max_length < 100:
        raise ValueError("max_length must be at least 100")

    if len(text) <= max_length:
        return [text]

    chunks = []
    current = ""

    for line in text.splitlines():
        if len(line) > max_length:
            if current:
                chunks.append(current)
                current = ""

            for start in range(0, len(line), max_length):
                chunks.append(line[start:start + max_length])

            continue

        proposed = line if not current else current + "\n" + line

        if len(proposed) > max_length:
            if current:
                chunks.append(current)

            current = line
        else:
            current = proposed

    if current:
        chunks.append(current)

    return chunks


def build_telegram_report(
    scan_result: dict,
    max_message_length: int = DEFAULT_MAX_MESSAGE_LENGTH,
) -> list[str]:
    """Build Telegram-ready messages from an existing scan result.

    This function only formats available data.
    It never scans markets or sends Telegram messages.
    """
    if not isinstance(scan_result, dict):
        raise TypeError("scan_result must be a dictionary")

    if (
        isinstance(max_message_length, bool)
        or not isinstance(max_message_length, int)
        or max_message_length < 100
    ):
        raise ValueError("max_message_length must be an integer >= 100")

    candidates = scan_result.get("ranked_opportunities")

    if not isinstance(candidates, (list, tuple)):
        candidates = scan_result.get("candidates")

    if not isinstance(candidates, (list, tuple)):
        candidates = []

    signal_summary = _mapping(
        scan_result.get("signal_summary")
    )

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M UTC"
    )

    sections = [
        "🚀 CRYPTO OPPORTUNITY SCANNER",
        f"Generated: {timestamp}",
        f"Market: {_text(scan_result.get('market_type'), 'spot').upper()}",
        f"Scan status: {_text(scan_result.get('status'))}",
        (
            "Total candidates: "
            + _text(
                scan_result.get("total_candidates"),
                str(len(candidates)),
            )
        ),
        (
            "Successful exchanges: "
            + _text(scan_result.get("successful_exchanges"), "N/A")
        ),
        (
            "Scan duration: "
            + _number(scan_result.get("duration_seconds"))
            + " seconds"
        ),
        "",
        build_signal_summary_text(signal_summary),
        "",
        "📋 CANDIDATE DETAILS",
    ]

    valid_candidates = [
        candidate
        for candidate in candidates
        if isinstance(candidate, dict)
    ]

    if valid_candidates:
        for index, candidate in enumerate(valid_candidates, start=1):
            sections.append(
                format_candidate(candidate, rank=index)
            )
            sections.append("-" * 24)
    else:
        sections.append("No candidate details available.")

    sections.extend([
        "",
        "Automatic trading: DISABLED",
        "This report contains analysis only.",
    ])

    return _split_text(
        "\n".join(sections),
        max_message_length,
    )
