
"""Evidence-based multi-timeframe signal decision engine.

This module produces LONG, SHORT, or NO_TRADE decisions.
It does not generate orders or execute trades.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


DEFAULT_TIMEFRAMES = ("15m", "1h", "4h", "1d")

VALID_TRENDS = {"BULLISH", "BEARISH", "RANGING", "UNKNOWN"}

MINIMUM_VALID_TIMEFRAMES = 3
MINIMUM_DIRECTIONAL_TIMEFRAMES = 3


def _safe_number(value: Any) -> float | None:
    """Return a finite float or None."""
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if number != number or number in (float("inf"), float("-inf")):
        return None

    return number


def _normalize_trend(value: Any) -> str:
    """Normalize a trend value."""
    if not isinstance(value, str):
        return "UNKNOWN"

    trend = value.strip().upper()

    if trend not in VALID_TRENDS:
        return "UNKNOWN"

    return trend


def _normalize_timeframe_result(
    timeframe: str,
    result: Any,
) -> dict[str, Any]:
    """Validate one timeframe analysis result."""
    if not isinstance(result, Mapping):
        return {
            "timeframe": timeframe,
            "status": "INVALID_DATA",
            "trend": "UNKNOWN",
            "score": None,
            "confidence": None,
            "price": None,
        }

    status = str(result.get("status", "UNKNOWN")).upper()
    trend = _normalize_trend(result.get("trend"))

    score = _safe_number(result.get("score"))
    confidence = _safe_number(result.get("confidence"))
    price = _safe_number(result.get("price"))

    valid = (
        status == "CALCULATED"
        and trend != "UNKNOWN"
        and score is not None
        and 0 <= score <= 100
        and confidence is not None
        and 0 <= confidence <= 1
        and price is not None
        and price > 0
    )

    if not valid:
        return {
            "timeframe": timeframe,
            "status": "INVALID_DATA",
            "trend": "UNKNOWN",
            "score": None,
            "confidence": None,
            "price": None,
        }

    return {
        "timeframe": timeframe,
        "status": "CALCULATED",
        "trend": trend,
        "score": score,
        "confidence": confidence,
        "price": price,
    }


def _calculate_directional_evidence(
    results: list[dict[str, Any]],
) -> dict[str, Any]:
    """Calculate directional evidence without treating it as probability."""
    valid = [
        item for item in results
        if item["status"] == "CALCULATED"
    ]

    bullish = sum(
        item["trend"] == "BULLISH" for item in valid
    )
    bearish = sum(
        item["trend"] == "BEARISH" for item in valid
    )
    ranging = sum(
        item["trend"] == "RANGING" for item in valid
    )

    total = len(valid)

    if total == 0:
        return {
            "bullish": bullish,
            "bearish": bearish,
            "ranging": ranging,
            "valid_timeframes": 0,
            "directional_score": None,
        }

    directional_score = round(
        100 * max(bullish, bearish) / total,
        2,
    )

    return {
        "bullish": bullish,
        "bearish": bearish,
        "ranging": ranging,
        "valid_timeframes": total,
        "directional_score": directional_score,
    }


def generate_signal(
    analysis: Mapping[str, Any],
    *,
    timeframes: tuple[str, ...] = DEFAULT_TIMEFRAMES,
    minimum_valid_timeframes: int = MINIMUM_VALID_TIMEFRAMES,
    minimum_directional_timeframes: int = MINIMUM_DIRECTIONAL_TIMEFRAMES,
) -> dict[str, Any]:
    """Generate an evidence-based directional decision.

    Expected input:
        {
            "timeframes": {
                "15m": {
                    "status": "CALCULATED",
                    "trend": "BULLISH",
                    "score": 80,
                    "confidence": 0.8,
                    "price": 100
                },
                ...
            }
        }

    Confidence is analysis metadata, not probability of trade success.
    Entry, stop loss and targets are intentionally not generated here.
    """
    if not isinstance(analysis, Mapping):
        raise TypeError("analysis must be a mapping")

    if (
        not isinstance(timeframes, tuple)
        or not timeframes
        or any(not isinstance(tf, str) or not tf.strip() for tf in timeframes)
        or len(set(timeframes)) != len(timeframes)
    ):
        raise ValueError("timeframes must be a non-empty tuple of unique names")

    if (
        isinstance(minimum_valid_timeframes, bool)
        or not isinstance(minimum_valid_timeframes, int)
        or not 1 <= minimum_valid_timeframes <= len(timeframes)
    ):
        raise ValueError("minimum_valid_timeframes is out of range")

    if (
        isinstance(minimum_directional_timeframes, bool)
        or not isinstance(minimum_directional_timeframes, int)
        or not 1 <= minimum_directional_timeframes <= len(timeframes)
    ):
        raise ValueError("minimum_directional_timeframes is out of range")

    raw_timeframes = analysis.get("timeframes")

    if not isinstance(raw_timeframes, Mapping):
        raw_timeframes = {}

    results = [
        _normalize_timeframe_result(
            timeframe,
            raw_timeframes.get(timeframe),
        )
        for timeframe in timeframes
    ]

    evidence = _calculate_directional_evidence(results)

    reasons: list[str] = []
    signal = "NO_TRADE"

    valid_count = evidence["valid_timeframes"]
    bullish = evidence["bullish"]
    bearish = evidence["bearish"]
    ranging = evidence["ranging"]

    if valid_count < minimum_valid_timeframes:
        reasons.append("INSUFFICIENT_VALID_TIMEFRAMES")

    elif ranging > 0:
        reasons.append("RANGING_MARKET_PRESENT")

    elif bullish >= minimum_directional_timeframes and bearish == 0:
        signal = "LONG"
        reasons.append("MULTI_TIMEFRAME_BULLISH_ALIGNMENT")

    elif bearish >= minimum_directional_timeframes and bullish == 0:
        signal = "SHORT"
        reasons.append("MULTI_TIMEFRAME_BEARISH_ALIGNMENT")

    else:
        reasons.append("TIMEFRAME_DIRECTION_CONFLICT")

    return {
        "signal": signal,
        "status": "DECISION_READY" if signal != "NO_TRADE" else "NO_TRADE",
        "directional_evidence": evidence,
        "timeframes": results,
        "reasons": reasons,
        "entry": None,
        "stop_loss": None,
        "targets": [],
        "risk_reward": None,
        "automatic_trading": False,
        "probability_of_success": None,
        "version": "0.1.0",
    }


def analyze_signal(
    analysis: Mapping[str, Any],
    **kwargs: Any,
) -> dict[str, Any]:
    """Public alias for generate_signal."""
    return generate_signal(analysis, **kwargs)
