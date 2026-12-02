
"""
Multi-timeframe technical analysis engine.

Analyzes OHLCV candles across multiple timeframes.
No order execution and no fabricated market data.
"""

from __future__ import annotations

import math
from typing import Any


DEFAULT_TIMEFRAMES = ("15m", "1h", "4h", "1d")


def _number(value: Any) -> float | None:
    """Return a finite float or None."""
    if isinstance(value, bool):
        return None

    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    return result if math.isfinite(result) else None


def _normalize_candles(candles: Any) -> list[dict]:
    """
    Normalize OHLCV input.

    Accepted formats:
    - CCXT candles: [timestamp, open, high, low, close, volume]
    - Dictionaries with open/high/low/close/volume keys.
    """
    if not isinstance(candles, (list, tuple)):
        return []

    normalized = []

    for candle in candles:
        if isinstance(candle, dict):
            raw = {
                key: candle.get(key)
                for key in ("open", "high", "low", "close", "volume")
            }
            timestamp = candle.get("timestamp")
        elif isinstance(candle, (list, tuple)) and len(candle) >= 6:
            timestamp = candle[0]
            raw = {
                "open": candle[1],
                "high": candle[2],
                "low": candle[3],
                "close": candle[4],
                "volume": candle[5],
            }
        else:
            continue

        values = {key: _number(value) for key, value in raw.items()}

        if any(value is None for value in values.values()):
            continue

        if (
            values["open"] <= 0
            or values["high"] <= 0
            or values["low"] <= 0
            or values["close"] <= 0
            or values["volume"] < 0
        ):
            continue

        if values["high"] < max(values["open"], values["close"]):
            continue

        if values["low"] > min(values["open"], values["close"]):
            continue

        if values["high"] < values["low"]:
            continue

        normalized.append({
            "timestamp": timestamp,
            **values,
        })

    return normalized


def _ema(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None

    multiplier = 2 / (period + 1)
    result = sum(values[:period]) / period

    for value in values[period:]:
        result = (value - result) * multiplier + result

    return result


def _rsi(values: list[float], period: int = 14) -> float | None:
    if len(values) <= period:
        return None

    changes = [
        values[index] - values[index - 1]
        for index in range(1, len(values))
    ]

    gains = [max(change, 0) for change in changes]
    losses = [max(-change, 0) for change in changes]

    average_gain = sum(gains[:period]) / period
    average_loss = sum(losses[:period]) / period

    for index in range(period, len(changes)):
        average_gain = (
            average_gain * (period - 1) + gains[index]
        ) / period

        average_loss = (
            average_loss * (period - 1) + losses[index]
        ) / period

    if average_loss == 0:
        return 100.0 if average_gain > 0 else 50.0

    relative_strength = average_gain / average_loss

    return 100 - (100 / (1 + relative_strength))


def _ichimoku(candles: list[dict]) -> dict:
    highs = [candle["high"] for candle in candles]
    lows = [candle["low"] for candle in candles]
    closes = [candle["close"] for candle in candles]

    def midpoint(period: int) -> float | None:
        if len(candles) < period:
            return None

        highest = max(highs[-period:])
        lowest = min(lows[-period:])

        return (highest + lowest) / 2

    tenkan = midpoint(9)
    kijun = midpoint(26)
    senkou_b = midpoint(52)

    if len(candles) >= 26:
        recent_high = max(highs[-26:])
        recent_low = min(lows[-26:])
        senkou_a = (
            ((tenkan + kijun) / 2)
            if tenkan is not None and kijun is not None
            else None
        )
    else:
        senkou_a = None
        recent_high = None
        recent_low = None

    price = closes[-1] if closes else None

    if (
        price is None
        or senkou_a is None
        or senkou_b is None
    ):
        trend = "INSUFFICIENT_DATA"
    elif price > max(senkou_a, senkou_b):
        trend = "BULLISH"
    elif price < min(senkou_a, senkou_b):
        trend = "BEARISH"
    else:
        trend = "NEUTRAL"

    return {
        "tenkan": tenkan,
        "kijun": kijun,
        "senkou_a": senkou_a,
        "senkou_b": senkou_b,
        "trend": trend,
    }


def analyze_timeframe(candles: Any) -> dict:
    """Analyze one timeframe using supplied OHLCV candles."""
    data = _normalize_candles(candles)

    if len(data) < 52:
        return {
            "status": "INSUFFICIENT_DATA",
            "candles": len(data),
            "trend": "UNKNOWN",
            "score": None,
            "confidence": 0.0,
            "indicators": {},
        }

    closes = [candle["close"] for candle in data]

    price = closes[-1]
    ema_20 = _ema(closes, 20)
    ema_50 = _ema(closes, 50)
    rsi = _rsi(closes)
    ichimoku = _ichimoku(data)

    bullish_points = 0
    bearish_points = 0
    available_points = 0

    if ema_20 is not None and ema_50 is not None:
        available_points += 1

        if ema_20 > ema_50:
            bullish_points += 1
        elif ema_20 < ema_50:
            bearish_points += 1

    if ema_20 is not None:
        available_points += 1

        if price > ema_20:
            bullish_points += 1
        elif price < ema_20:
            bearish_points += 1

    if rsi is not None:
        available_points += 1

        if rsi > 55:
            bullish_points += 1
        elif rsi < 45:
            bearish_points += 1

    if ichimoku["trend"] != "INSUFFICIENT_DATA":
        available_points += 1

        if ichimoku["trend"] == "BULLISH":
            bullish_points += 1
        elif ichimoku["trend"] == "BEARISH":
            bearish_points += 1

    if available_points == 0:
        return {
            "status": "INSUFFICIENT_DATA",
            "candles": len(data),
            "trend": "UNKNOWN",
            "score": None,
            "confidence": 0.0,
            "indicators": {},
        }

    score = (
        50
        + 50 * (bullish_points - bearish_points) / available_points
    )

    if bullish_points > bearish_points:
        trend = "BULLISH"
    elif bearish_points > bullish_points:
        trend = "BEARISH"
    else:
        trend = "NEUTRAL"

    return {
        "status": "CALCULATED",
        "candles": len(data),
        "price": price,
        "trend": trend,
        "score": round(max(0, min(100, score)), 2),
        "confidence": round(available_points / 4, 2),
        "indicators": {
            "ema_20": ema_20,
            "ema_50": ema_50,
            "rsi_14": rsi,
            "ichimoku": ichimoku,
        },
        "automatic_trading": False,
    }


def analyze_multiple_timeframes(
    market_data: dict,
    timeframes: tuple[str, ...] = DEFAULT_TIMEFRAMES,
) -> dict:
    """
    Analyze multiple timeframes.

    market_data format:
    {
        "15m": [...OHLCV candles...],
        "1h": [...OHLCV candles...],
        "4h": [...OHLCV candles...],
        "1d": [...OHLCV candles...],
    }
    """
    if not isinstance(market_data, dict):
        raise TypeError("market_data must be a dictionary")

    results = {}

    for timeframe in timeframes:
        results[timeframe] = analyze_timeframe(
            market_data.get(timeframe, [])
        )

    valid_results = [
        result
        for result in results.values()
        if result["status"] == "CALCULATED"
    ]

    if not valid_results:
        overall = {
            "status": "INSUFFICIENT_DATA",
            "trend": "UNKNOWN",
            "score": None,
            "confidence": 0.0,
        }
    else:
        average_score = sum(
            result["score"] for result in valid_results
        ) / len(valid_results)

        average_confidence = sum(
            result["confidence"] for result in valid_results
        ) / len(valid_results)

        if average_score >= 60:
            trend = "BULLISH"
        elif average_score <= 40:
            trend = "BEARISH"
        else:
            trend = "NEUTRAL"

        overall = {
            "status": "CALCULATED",
            "trend": trend,
            "score": round(average_score, 2),
            "confidence": round(average_confidence, 2),
        }

    return {
        "timeframes": results,
        "overall": overall,
        "automatic_trading": False,
    }
