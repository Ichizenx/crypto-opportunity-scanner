
from __future__ import annotations

import math
from typing import Any

from technical_analysis.multi_timeframe import _normalize_candles


MINIMUM_CANDLES = 4
DEFAULT_OB_LOOKBACK = 10

# Heuristic quality weights. These are not win probabilities.
FVG_QUALITY_WEIGHTS = {
    "impulse_strength": 25.0,
    "zone_size": 15.0,
    "fill_condition": 20.0,
    "freshness": 20.0,
    "validity": 20.0,
}

OB_QUALITY_WEIGHTS = {
    "impulse_strength": 30.0,
    "zone_size": 15.0,
    "mitigation_condition": 15.0,
    "freshness": 20.0,
    "validity": 20.0,
}


def _safe_number(value: Any) -> float | None:
    """Return a finite float, or None for invalid input."""
    if isinstance(value, bool):
        return None

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not math.isfinite(number):
        return None

    return number


def _normalize_input(candles: Any) -> list[dict[str, Any]]:
    """Normalize supported OHLCV candle formats."""
    try:
        normalized = _normalize_candles(candles)
    except (TypeError, ValueError, KeyError, IndexError):
        return []

    if not isinstance(normalized, list):
        return []

    return normalized


def _invalid_fvg_result() -> dict[str, Any]:
    return {
        "status": "INVALID_INPUT",
        "candle_count": 0,
        "fvg_count": 0,
        "fvgs": [],
        "latest_fvg": None,
        "automatic_trading": False,
    }


def _invalid_ob_result() -> dict[str, Any]:
    return {
        "status": "INVALID_INPUT",
        "candle_count": 0,
        "order_block_count": 0,
        "order_blocks": [],
        "latest_order_block": None,
        "automatic_trading": False,
    }


def _body_percent(candle: dict[str, Any]) -> float | None:
    """Calculate candle body size as a percentage of its open."""
    open_price = _safe_number(candle.get("open"))
    close = _safe_number(candle.get("close"))

    if open_price is None or close is None or open_price <= 0:
        return None

    return abs(close - open_price) / open_price * 100.0


def _strength_score(
    value: float | None,
    target_percent: float = 2.0,
) -> float | None:
    """Convert a measured percentage into a bounded heuristic score."""
    if value is None or target_percent <= 0:
        return None

    if value < 0:
        return None

    return round(min(100.0, value / target_percent * 100.0), 2)


def _zone_size_score(size_percent: float | None) -> float | None:
    """Score relative zone size without assuming larger is always better."""
    if size_percent is None or size_percent < 0:
        return None

    # A zone around 1% of its midpoint reaches the size-score ceiling.
    return round(min(100.0, size_percent / 1.0 * 100.0), 2)


def _freshness_score(
    formation_index: int,
    candle_count: int,
) -> float | None:
    """Score how recently a zone was formed."""
    if candle_count <= 0 or formation_index < 0:
        return None

    if formation_index >= candle_count:
        return None

    age = candle_count - 1 - formation_index
    maximum_age = max(1, candle_count - 1)

    score = 100.0 * (1.0 - age / maximum_age)

    return round(min(100.0, max(0.0, score)), 2)


def _status_validity_score(status: str) -> float:
    """Return a heuristic status score."""
    scores = {
        "ACTIVE": 100.0,
        "MITIGATED": 70.0,
        "FILLED": 50.0,
        "INVALIDATED": 0.0,
    }

    return scores.get(status, 0.0)


def _calculate_quality(
    components: dict[str, float | None],
    weights: dict[str, float],
    *,
    status: str,
) -> dict[str, Any]:
    """
    Calculate a weighted heuristic quality score.

    Missing components reduce coverage and are excluded from the
    weighted average. Invalidated zones receive a strict score cap.

    This score is not a probability of trade success.
    """
    available = {
        name: value
        for name, value in components.items()
        if (
            value is not None
            and _safe_number(value) is not None
        )
    }

    total_weight = sum(weights.values())

    available_weight = sum(
        weights[name]
        for name in available
        if name in weights
    )

    coverage = (
        available_weight / total_weight
        if total_weight > 0
        else 0.0
    )

    if available_weight > 0:
        weighted_score = sum(
            float(available[name]) * weights[name]
            for name in available
            if name in weights
        ) / available_weight
    else:
        weighted_score = 0.0

    if status == "INVALIDATED":
        weighted_score = min(weighted_score, 25.0)

    weighted_score = min(100.0, max(0.0, weighted_score))

    return {
        "quality_score": round(weighted_score, 2),
        "quality_coverage": round(coverage, 4),
        "quality_components": {
            name: round(float(value), 2)
            for name, value in available.items()
        },
        "quality_model": "heuristic_v1",
        "quality_is_probability": False,
    }


def _calculate_fill(
    direction: str,
    lower: float,
    upper: float,
    candles_after_formation: list[dict[str, Any]],
) -> float:
    """Calculate the deepest penetration into an FVG."""
    width = upper - lower

    if width <= 0:
        return 0.0

    deepest_fill = 0.0

    for candle in candles_after_formation:
        if direction == "BULLISH":
            price = _safe_number(candle.get("low"))

            if price is None:
                continue

            if price <= lower:
                fill = 100.0
            elif price >= upper:
                fill = 0.0
            else:
                fill = ((upper - price) / width) * 100.0

        elif direction == "BEARISH":
            price = _safe_number(candle.get("high"))

            if price is None:
                continue

            if price >= upper:
                fill = 100.0
            elif price <= lower:
                fill = 0.0
            else:
                fill = ((price - lower) / width) * 100.0

        else:
            continue

        deepest_fill = max(deepest_fill, fill)

    return min(100.0, max(0.0, deepest_fill))


def _build_fvg(
    candles: list[dict[str, Any]],
    index: int,
    direction: str,
    lower: float,
    upper: float,
) -> dict[str, Any]:
    """Build a normalized FVG result with quality evidence."""
    later_candles = candles[index + 1:]

    fill_percent = _calculate_fill(
        direction=direction,
        lower=lower,
        upper=upper,
        candles_after_formation=later_candles,
    )

    last_candle = candles[-1]
    current_price = _safe_number(last_candle.get("close"))

    if direction == "BULLISH":
        invalidated = any(
            (
                (close := _safe_number(candle.get("close"))) is not None
                and close < lower
            )
            for candle in later_candles
        )
    else:
        invalidated = any(
            (
                (close := _safe_number(candle.get("close"))) is not None
                and close > upper
            )
            for candle in later_candles
        )

    if invalidated:
        status = "INVALIDATED"
    elif fill_percent >= 100.0:
        status = "FILLED"
    else:
        status = "ACTIVE"

    midpoint = (lower + upper) / 2.0
    size = upper - lower

    size_percent = (
        (size / midpoint) * 100.0
        if midpoint > 0
        else None
    )

    impulse = _strength_score(
        _body_percent(candles[index])
    )

    zone_size = _zone_size_score(size_percent)

    fill_condition = max(0.0, 100.0 - fill_percent)

    freshness = _freshness_score(
        formation_index=index,
        candle_count=len(candles),
    )

    validity = _status_validity_score(status)

    quality = _calculate_quality(
        {
            "impulse_strength": impulse,
            "zone_size": zone_size,
            "fill_condition": fill_condition,
            "freshness": freshness,
            "validity": validity,
        },
        FVG_QUALITY_WEIGHTS,
        status=status,
    )

    result = {
        "type": "FVG",
        "direction": direction,
        "status": status,
        "lower": lower,
        "upper": upper,
        "midpoint": midpoint,
        "size": size,
        "size_percent": size_percent,
        "fill_percent": round(fill_percent, 2),
        "current_price": current_price,
        "formation_index": index,
        "formation_timestamp": candles[index].get("timestamp"),
        "first_candle_timestamp": candles[index - 2].get("timestamp"),
        "third_candle_timestamp": candles[index].get("timestamp"),
        "automatic_trading": False,
    }

    result.update(quality)

    return result


def detect_fvg(
    candles: Any,
    *,
    include_forming_candle: bool = False,
    min_gap_percent: float = 0.0,
) -> dict[str, Any]:
    """Detect Fair Value Gaps using three-candle patterns."""
    if not isinstance(include_forming_candle, bool):
        return _invalid_fvg_result()

    min_gap = _safe_number(min_gap_percent)

    if min_gap is None or min_gap < 0:
        return _invalid_fvg_result()

    normalized = _normalize_input(candles)

    if not include_forming_candle and normalized:
        normalized = normalized[:-1]

    if len(normalized) < MINIMUM_CANDLES:
        return {
            "status": "INSUFFICIENT_DATA",
            "candle_count": len(normalized),
            "fvg_count": 0,
            "fvgs": [],
            "latest_fvg": None,
            "automatic_trading": False,
        }

    fvgs = []

    for index in range(2, len(normalized)):
        first = normalized[index - 2]
        third = normalized[index]

        first_high = _safe_number(first.get("high"))
        first_low = _safe_number(first.get("low"))
        third_high = _safe_number(third.get("high"))
        third_low = _safe_number(third.get("low"))

        if None in (first_high, first_low, third_high, third_low):
            continue

        direction = None
        lower = None
        upper = None

        if third_low > first_high:
            direction = "BULLISH"
            lower = first_high
            upper = third_low

        elif third_high < first_low:
            direction = "BEARISH"
            lower = third_high
            upper = first_low

        if direction is None:
            continue

        midpoint = (lower + upper) / 2.0

        if midpoint <= 0:
            continue

        gap_percent = ((upper - lower) / midpoint) * 100.0

        if gap_percent < min_gap:
            continue

        fvgs.append(
            _build_fvg(
                candles=normalized,
                index=index,
                direction=direction,
                lower=lower,
                upper=upper,
            )
        )

    return {
        "status": "CALCULATED",
        "candle_count": len(normalized),
        "fvg_count": len(fvgs),
        "fvgs": fvgs,
        "latest_fvg": fvgs[-1] if fvgs else None,
        "automatic_trading": False,
    }


def _build_order_block(
    candles: list[dict[str, Any]],
    block_index: int,
    displacement_index: int,
    direction: str,
) -> dict[str, Any]:
    """Build an Order Block result with quality evidence."""
    block = candles[block_index]
    later_candles = candles[displacement_index + 1:]

    open_price = _safe_number(block.get("open"))
    high = _safe_number(block.get("high"))
    low = _safe_number(block.get("low"))
    close = _safe_number(block.get("close"))

    if None in (open_price, high, low, close):
        return {}

    if direction == "BULLISH":
        lower = low
        upper = open_price

        invalidated = any(
            (
                (price := _safe_number(candle.get("close"))) is not None
                and price < lower
            )
            for candle in later_candles
        )

        mitigated = any(
            (
                (price := _safe_number(candle.get("low"))) is not None
                and price <= upper
            )
            for candle in later_candles
        )

    else:
        lower = open_price
        upper = high

        invalidated = any(
            (
                (price := _safe_number(candle.get("close"))) is not None
                and price > upper
            )
            for candle in later_candles
        )

        mitigated = any(
            (
                (price := _safe_number(candle.get("high"))) is not None
                and price >= lower
            )
            for candle in later_candles
        )

    if invalidated:
        status = "INVALIDATED"
    elif mitigated:
        status = "MITIGATED"
    else:
        status = "ACTIVE"

    midpoint = (lower + upper) / 2.0
    size = upper - lower

    size_percent = (
        (size / midpoint) * 100.0
        if midpoint > 0
        else None
    )

    impulse = _strength_score(
        _body_percent(candles[displacement_index])
    )

    zone_size = _zone_size_score(size_percent)

    mitigation_condition = {
        "ACTIVE": 100.0,
        "MITIGATED": 40.0,
        "INVALIDATED": 0.0,
    }.get(status)

    freshness = _freshness_score(
        formation_index=block_index,
        candle_count=len(candles),
    )

    validity = _status_validity_score(status)

    quality = _calculate_quality(
        {
            "impulse_strength": impulse,
            "zone_size": zone_size,
            "mitigation_condition": mitigation_condition,
            "freshness": freshness,
            "validity": validity,
        },
        OB_QUALITY_WEIGHTS,
        status=status,
    )

    result = {
        "type": "ORDER_BLOCK",
        "direction": direction,
        "status": status,
        "lower": lower,
        "upper": upper,
        "midpoint": midpoint,
        "size": size,
        "size_percent": size_percent,
        "formation_index": block_index,
        "formation_timestamp": block.get("timestamp"),
        "displacement_index": displacement_index,
        "displacement_timestamp": candles[displacement_index].get(
            "timestamp"
        ),
        "current_price": _safe_number(candles[-1].get("close")),
        "automatic_trading": False,
    }

    result.update(quality)

    return result


def detect_order_blocks(
    candles: Any,
    *,
    include_forming_candle: bool = False,
    lookback: int = DEFAULT_OB_LOOKBACK,
    min_displacement_percent: float = 0.5,
) -> dict[str, Any]:
    """
    Detect simplified bullish and bearish Order Blocks.

    Bullish:
        A bearish candle before bullish displacement that closes
        above the highest high preceding the Order Block.

    Bearish:
        A bullish candle before bearish displacement that closes
        below the lowest low preceding the Order Block.

    The implementation is a deterministic approximation, not a
    complete institutional order-flow model.
    """
    if not isinstance(include_forming_candle, bool):
        return _invalid_ob_result()

    if isinstance(lookback, bool):
        return _invalid_ob_result()

    try:
        lookback = int(lookback)
    except (TypeError, ValueError, OverflowError):
        return _invalid_ob_result()

    if lookback < 2:
        return _invalid_ob_result()

    min_displacement = _safe_number(min_displacement_percent)

    if min_displacement is None or min_displacement < 0:
        return _invalid_ob_result()

    normalized = _normalize_input(candles)

    if not include_forming_candle and normalized:
        normalized = normalized[:-1]

    if len(normalized) < MINIMUM_CANDLES:
        return {
            "status": "INSUFFICIENT_DATA",
            "candle_count": len(normalized),
            "order_block_count": 0,
            "order_blocks": [],
            "latest_order_block": None,
            "automatic_trading": False,
        }

    order_blocks = []
    seen_blocks = set()

    for displacement_index in range(2, len(normalized)):
        displacement = normalized[displacement_index]

        displacement_open = _safe_number(displacement.get("open"))
        displacement_close = _safe_number(displacement.get("close"))

        if (
            displacement_open is None
            or displacement_close is None
            or displacement_open <= 0
        ):
            continue

        body_percent = (
            abs(displacement_close - displacement_open)
            / displacement_open
        ) * 100.0

        if body_percent < min_displacement:
            continue

        search_start = max(0, displacement_index - lookback - 1)

        if displacement_index - search_start < 2:
            continue

        candidates = []

        for block_index in range(search_start + 1, displacement_index):
            block = normalized[block_index]

            block_open = _safe_number(block.get("open"))
            block_close = _safe_number(block.get("close"))

            if block_open is None or block_close is None:
                continue

            prior_candles = normalized[search_start:block_index]

            prior_highs = [
                _safe_number(candle.get("high"))
                for candle in prior_candles
            ]
            prior_lows = [
                _safe_number(candle.get("low"))
                for candle in prior_candles
            ]

            prior_highs = [
                value for value in prior_highs
                if value is not None
            ]
            prior_lows = [
                value for value in prior_lows
                if value is not None
            ]

            if not prior_highs or not prior_lows:
                continue

            if (
                block_close < block_open
                and displacement_close > displacement_open
            ):
                direction = "BULLISH"

                if displacement_close <= max(prior_highs):
                    continue

            elif (
                block_close > block_open
                and displacement_close < displacement_open
            ):
                direction = "BEARISH"

                if displacement_close >= min(prior_lows):
                    continue

            else:
                continue

            candidates.append((block_index, direction))

        if not candidates:
            continue

        # Use the last opposing candle before the displacement.
        block_index, direction = candidates[-1]

        if block_index in seen_blocks:
            continue

        result = _build_order_block(
            candles=normalized,
            block_index=block_index,
            displacement_index=displacement_index,
            direction=direction,
        )

        if result:
            order_blocks.append(result)
            seen_blocks.add(block_index)

    return {
        "status": "CALCULATED",
        "candle_count": len(normalized),
        "order_block_count": len(order_blocks),
        "order_blocks": order_blocks,
        "latest_order_block": (
            order_blocks[-1] if order_blocks else None
        ),
        "automatic_trading": False,
    }


def analyze_fvg(
    candles: Any,
    *,
    include_forming_candle: bool = False,
    min_gap_percent: float = 0.0,
) -> dict[str, Any]:
    """Public FVG analysis entry point."""
    return detect_fvg(
        candles,
        include_forming_candle=include_forming_candle,
        min_gap_percent=min_gap_percent,
    )


def analyze_order_blocks(
    candles: Any,
    *,
    include_forming_candle: bool = False,
    lookback: int = DEFAULT_OB_LOOKBACK,
    min_displacement_percent: float = 0.5,
) -> dict[str, Any]:
    """Public Order Block analysis entry point."""
    return detect_order_blocks(
        candles,
        include_forming_candle=include_forming_candle,
        lookback=lookback,
        min_displacement_percent=min_displacement_percent,
    )
