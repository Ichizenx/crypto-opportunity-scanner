
"""
Market Structure Analysis Engine.

Detects confirmed swing highs/lows, market trend,
Break of Structure (BOS), Change of Character (CHoCH),
and liquidity sweeps.

Analysis only. No order execution.
"""

from __future__ import annotations

from typing import Any

from technical_analysis.multi_timeframe import _normalize_candles


DEFAULT_SWING_LEFT = 3
DEFAULT_SWING_RIGHT = 3
MINIMUM_CANDLES = 20


def _find_swings(
    candles: list[dict],
    left: int = DEFAULT_SWING_LEFT,
    right: int = DEFAULT_SWING_RIGHT,
) -> tuple[list[dict], list[dict]]:
    """Find confirmed swing highs and lows."""

    swing_highs = []
    swing_lows = []

    if (
        isinstance(left, bool)
        or isinstance(right, bool)
        or not isinstance(left, int)
        or not isinstance(right, int)
        or left < 1
        or right < 1
        or len(candles) < left + right + 1
    ):
        return swing_highs, swing_lows

    for index in range(left, len(candles) - right):
        current = candles[index]

        left_window = candles[index - left:index]
        right_window = candles[index + 1:index + right + 1]

        left_highs = [item["high"] for item in left_window]
        right_highs = [item["high"] for item in right_window]

        left_lows = [item["low"] for item in left_window]
        right_lows = [item["low"] for item in right_window]

        if (
            current["high"] >= max(left_highs)
            and current["high"] > max(right_highs)
        ):
            swing_highs.append({
                "index": index,
                "price": current["high"],
                "timestamp": current.get("timestamp"),
            })

        if (
            current["low"] <= min(left_lows)
            and current["low"] < min(right_lows)
        ):
            swing_lows.append({
                "index": index,
                "price": current["low"],
                "timestamp": current.get("timestamp"),
            })

    return swing_highs, swing_lows


def _determine_trend(
    swing_highs: list[dict],
    swing_lows: list[dict],
) -> str:
    """Determine trend from the latest two confirmed swing points."""

    if len(swing_highs) < 2 or len(swing_lows) < 2:
        return "UNKNOWN"

    previous_high, latest_high = swing_highs[-2:]
    previous_low, latest_low = swing_lows[-2:]

    higher_high = latest_high["price"] > previous_high["price"]
    higher_low = latest_low["price"] > previous_low["price"]

    lower_high = latest_high["price"] < previous_high["price"]
    lower_low = latest_low["price"] < previous_low["price"]

    if higher_high and higher_low:
        return "BULLISH"

    if lower_high and lower_low:
        return "BEARISH"

    return "RANGING"


def _build_result(
    status: str,
    candle_count: int,
    trend: str = "UNKNOWN",
    swing_highs: list[dict] | None = None,
    swing_lows: list[dict] | None = None,
) -> dict:
    """Build a consistent analysis result."""

    return {
        "status": status,
        "candles": candle_count,
        "trend": trend,
        "structure_event": None,
        "liquidity_sweeps": [],
        "swing_highs": (swing_highs or [])[-5:],
        "swing_lows": (swing_lows or [])[-5:],
        "levels": {
            "latest_swing_high": None,
            "latest_swing_low": None,
        },
        "confidence": 0.0,
        "confidence_type": "HEURISTIC_NOT_CALIBRATED",
        "automatic_trading": False,
    }


def analyze_market_structure(
    candles: Any,
    swing_left: int = DEFAULT_SWING_LEFT,
    swing_right: int = DEFAULT_SWING_RIGHT,
) -> dict:
    """
    Analyze supplied OHLCV candles.

    Detects:
        - Confirmed swing highs and lows
        - Market trend
        - Bullish / bearish BOS
        - Bullish / bearish CHoCH
        - Liquidity sweeps

    Structural levels must be confirmed before the latest candle.
    """

    if (
        isinstance(swing_left, bool)
        or isinstance(swing_right, bool)
        or not isinstance(swing_left, int)
        or not isinstance(swing_right, int)
        or swing_left < 1
        or swing_right < 1
    ):
        raise ValueError("Swing periods must be positive integers.")

    data = _normalize_candles(candles)

    if len(data) < MINIMUM_CANDLES:
        return _build_result("INSUFFICIENT_DATA", len(data))

    all_highs, all_lows = _find_swings(
        data,
        left=swing_left,
        right=swing_right,
    )

    last_index = len(data) - 1

    # Exclude pivots that were not confirmed before the latest candle.
    swing_highs = [
        item for item in all_highs
        if item["index"] + swing_right < last_index
    ]

    swing_lows = [
        item for item in all_lows
        if item["index"] + swing_right < last_index
    ]

    if len(swing_highs) < 2 or len(swing_lows) < 2:
        return _build_result(
            "INSUFFICIENT_DATA",
            len(data),
            swing_highs=swing_highs,
            swing_lows=swing_lows,
        )

    trend = _determine_trend(swing_highs, swing_lows)

    latest = data[-1]
    previous = data[-2]

    latest_close = latest["close"]
    previous_close = previous["close"]

    latest_high = latest["high"]
    latest_low = latest["low"]

    reference_high = swing_highs[-1]
    reference_low = swing_lows[-1]

    high_level = reference_high["price"]
    low_level = reference_low["price"]

    structure_event = None
    liquidity_sweeps = []

    # Confirmed close beyond a structural level.
    bullish_break = (
        previous_close <= high_level
        and latest_close > high_level
    )

    bearish_break = (
        previous_close >= low_level
        and latest_close < low_level
    )

    if bullish_break:
        event_type = "CHOCH" if trend == "BEARISH" else "BOS"

        structure_event = {
            "type": event_type,
            "direction": "BULLISH",
            "level": high_level,
            "close": latest_close,
            "timestamp": latest.get("timestamp"),
            "reference_swing_index": reference_high["index"],
        }

    elif bearish_break:
        event_type = "CHOCH" if trend == "BULLISH" else "BOS"

        structure_event = {
            "type": event_type,
            "direction": "BEARISH",
            "level": low_level,
            "close": latest_close,
            "timestamp": latest.get("timestamp"),
            "reference_swing_index": reference_low["index"],
        }

    # Liquidity sweeps require a wick through a level
    # and a close back on the original side of that level.
    # Do not count a sweep when the candle closes beyond the level.
    if (
        latest_high > high_level
        and latest_close < high_level
        and previous_close <= high_level
    ):
        liquidity_sweeps.append({
            "type": "BEARISH_SWEEP",
            "level": high_level,
            "high": latest_high,
            "close": latest_close,
            "timestamp": latest.get("timestamp"),
        })

    if (
        latest_low < low_level
        and latest_close > low_level
        and previous_close >= low_level
    ):
        liquidity_sweeps.append({
            "type": "BULLISH_SWEEP",
            "level": low_level,
            "low": latest_low,
            "close": latest_close,
            "timestamp": latest.get("timestamp"),
        })

    swing_count = len(swing_highs) + len(swing_lows)

    # Heuristic evidence score, not a calibrated probability.
    confidence = round(
        min(1.0, 0.4 + (0.6 * min(1.0, swing_count / 12))),
        2,
    )

    return {
        "status": "CALCULATED",
        "candles": len(data),
        "trend": trend,
        "structure_event": structure_event,
        "liquidity_sweeps": liquidity_sweeps,
        "swing_highs": swing_highs[-5:],
        "swing_lows": swing_lows[-5:],
        "levels": {
            "latest_swing_high": high_level,
            "latest_swing_low": low_level,
        },
        "confidence": confidence,
        "confidence_type": "HEURISTIC_NOT_CALIBRATED",
        "automatic_trading": False,
    }
