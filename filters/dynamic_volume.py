
import math
from statistics import mean, pstdev


# ==========================================
# DEFAULT SCORING CONFIGURATION
# ==========================================

LIQUIDITY_WEIGHTS = {
    "relative_volume": 25,
    "spread": 25,
    "order_book_depth": 25,
    "order_book_balance": 10,
    "volume_stability": 15,
}

DEFAULT_MAX_SPREAD_PERCENT = 0.50
DEFAULT_ORDER_BOOK_BAND_PERCENT = 1.0
DEFAULT_DEPTH_REFERENCE_USD = 100000.0

MIN_DATA_COVERAGE = 60.0
MIN_CONFIDENCE = 0.50


# ==========================================
# VALIDATION HELPERS
# ==========================================

def _safe_float(value):
    """Return a finite float or None."""

    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not math.isfinite(result):
        return None

    return result


def _positive_float(value):
    result = _safe_float(value)

    if result is None or result <= 0:
        return None

    return result


def _valid_volumes(volumes):
    if not isinstance(volumes, (list, tuple)):
        return []

    return [
        value
        for item in volumes
        if (value := _positive_float(item)) is not None
    ]


# ==========================================
# RELATIVE VOLUME
# ==========================================

def calculate_relative_volume(current_volume, historical_volumes):
    """
    Compare current volume with historical average volume.
    """

    current = _positive_float(current_volume)
    history = _valid_volumes(historical_volumes)

    if current is None or not history:
        return None

    average_volume = mean(history)

    if average_volume <= 0:
        return None

    return round(current / average_volume, 2)


def _score_relative_volume(relative_volume):
    """
    Convert relative volume into a 0-100 score.
    A ratio of 3 or higher receives the maximum score.
    """

    value = _positive_float(relative_volume)

    if value is None:
        return None

    return round(min(value / 3.0, 1.0) * 100, 2)


# ==========================================
# SPREAD
# ==========================================

def calculate_spread_percent(bid, ask):
    """Calculate bid-ask spread as a percentage of midpoint."""

    bid_value = _positive_float(bid)
    ask_value = _positive_float(ask)

    if bid_value is None or ask_value is None:
        return None

    if ask_value < bid_value:
        return None

    mid_price = (bid_value + ask_value) / 2

    if mid_price <= 0:
        return None

    return ((ask_value - bid_value) / mid_price) * 100


def check_spread(bid, ask, max_spread_percent=DEFAULT_MAX_SPREAD_PERCENT):
    """Return whether the spread is within the allowed limit."""

    spread = calculate_spread_percent(bid, ask)
    maximum = _positive_float(max_spread_percent)

    if spread is None or maximum is None:
        return False

    return spread <= maximum


def _score_spread(spread_percent, max_spread_percent):
    """Narrower spreads receive higher scores."""

    spread = _safe_float(spread_percent)
    maximum = _positive_float(max_spread_percent)

    if spread is None or spread < 0 or maximum is None:
        return None

    score = 100 * (1 - spread / maximum)

    return round(max(0.0, min(100.0, score)), 2)


# ==========================================
# ORDER BOOK DEPTH
# ==========================================

def calculate_order_book_depth(
    order_book,
    bid=None,
    ask=None,
    band_percent=DEFAULT_ORDER_BOOK_BAND_PERCENT,
):
    """
    Calculate bid and ask notional depth inside a price band.

    If bid and ask are not supplied, the best available
    bid and ask from the order book are used.

    Returns values in quote-currency notional.
    """

    if not isinstance(order_book, dict):
        return None

    bids = order_book.get("bids") or []
    asks = order_book.get("asks") or []

    if not bids or not asks:
        return None

    best_bid = _positive_float(bid)
    best_ask = _positive_float(ask)

    if best_bid is None:
        try:
            best_bid = _positive_float(bids[0][0])
        except (IndexError, TypeError):
            return None

    if best_ask is None:
        try:
            best_ask = _positive_float(asks[0][0])
        except (IndexError, TypeError):
            return None

    if best_ask < best_bid:
        return None

    midpoint = (best_bid + best_ask) / 2
    band = _positive_float(band_percent)

    if midpoint <= 0 or band is None:
        return None

    lower_price = midpoint * (1 - band / 100)
    upper_price = midpoint * (1 + band / 100)

    bid_depth = 0.0
    ask_depth = 0.0

    for level in bids:
        try:
            price = _positive_float(level[0])
            amount = _positive_float(level[1])
        except (IndexError, TypeError):
            continue

        if price is not None and amount is not None:
            if lower_price <= price <= midpoint:
                bid_depth += price * amount

    for level in asks:
        try:
            price = _positive_float(level[0])
            amount = _positive_float(level[1])
        except (IndexError, TypeError):
            continue

        if price is not None and amount is not None:
            if midpoint <= price <= upper_price:
                ask_depth += price * amount

    total_depth = bid_depth + ask_depth

    return {
        "bid_depth": round(bid_depth, 8),
        "ask_depth": round(ask_depth, 8),
        "total_depth": round(total_depth, 8),
        "band_percent": band,
        "mid_price": midpoint,
    }


def check_order_book_depth(order_book, minimum_depth=0):
    """
    Preserve the original boolean depth-check interface.

    This legacy check uses all valid visible levels.
    """

    if not isinstance(order_book, dict):
        return False

    bids = order_book.get("bids") or []
    asks = order_book.get("asks") or []

    if not bids or not asks:
        return False

    bid_depth = 0.0
    ask_depth = 0.0

    for level in bids:
        try:
            price = _positive_float(level[0])
            amount = _positive_float(level[1])
        except (IndexError, TypeError):
            continue

        if price is not None and amount is not None:
            bid_depth += price * amount

    for level in asks:
        try:
            price = _positive_float(level[0])
            amount = _positive_float(level[1])
        except (IndexError, TypeError):
            continue

        if price is not None and amount is not None:
            ask_depth += price * amount

    minimum = _safe_float(minimum_depth)

    if minimum is None or minimum < 0:
        return False

    return (bid_depth + ask_depth) >= minimum


def _score_order_book_depth(
    total_depth,
    reference_usd=DEFAULT_DEPTH_REFERENCE_USD,
):
    """
    Logarithmic depth score.

    The reference value is a configurable scoring benchmark,
    not a universal liquidity threshold.
    """

    depth = _safe_float(total_depth)
    reference = _positive_float(reference_usd)

    if depth is None or depth <= 0 or reference is None:
        return None

    score = (
        math.log1p(depth) /
        math.log1p(reference)
    ) * 100

    return round(max(0.0, min(100.0, score)), 2)


# ==========================================
# ORDER BOOK BALANCE
# ==========================================

def _score_order_book_balance(bid_depth, ask_depth):
    """
    Score bid/ask depth balance.

    100 means balanced visible depth.
    This is not a prediction of price direction.
    """

    bid_value = _positive_float(bid_depth)
    ask_value = _positive_float(ask_depth)

    if bid_value is None or ask_value is None:
        return None

    total = bid_value + ask_value

    if total <= 0:
        return None

    imbalance = abs(bid_value - ask_value) / total

    return round((1 - imbalance) * 100, 2)


# ==========================================
# VOLUME STABILITY
# ==========================================

def _score_volume_stability(historical_volumes):
    """
    Evaluate historical volume consistency using
    the coefficient of variation.

    At least three valid historical observations are required.
    """

    values = _valid_volumes(historical_volumes)

    if len(values) < 3:
        return None

    average = mean(values)

    if average <= 0:
        return None

    coefficient = pstdev(values) / average

    # CV <= 0.25: strong stability
    # CV >= 1.50: very unstable
    score = 100 * (1 - coefficient / 1.50)

    return round(max(0.0, min(100.0, score)), 2)


# ==========================================
# LIQUIDITY SCORE
# ==========================================

def calculate_liquidity_score(
    current_volume,
    historical_volumes,
    bid,
    ask,
    order_book,
    max_spread_percent=DEFAULT_MAX_SPREAD_PERCENT,
    band_percent=DEFAULT_ORDER_BOOK_BAND_PERCENT,
    depth_reference_usd=DEFAULT_DEPTH_REFERENCE_USD,
):
    """
    Calculate an evidence-based liquidity score.

    Missing components are excluded from the weighted average.
    Final score is withheld when coverage or confidence is low.
    """

    relative_volume = calculate_relative_volume(
        current_volume,
        historical_volumes,
    )

    spread_percent = calculate_spread_percent(bid, ask)

    depth_data = calculate_order_book_depth(
        order_book,
        bid=bid,
        ask=ask,
        band_percent=band_percent,
    )

    if depth_data is not None:
        total_depth = depth_data["total_depth"]
        bid_depth = depth_data["bid_depth"]
        ask_depth = depth_data["ask_depth"]
    else:
        total_depth = None
        bid_depth = None
        ask_depth = None

    component_scores = {
        "relative_volume": _score_relative_volume(relative_volume),
        "spread": _score_spread(
            spread_percent,
            max_spread_percent,
        ),
        "order_book_depth": _score_order_book_depth(
            total_depth,
            depth_reference_usd,
        ),
        "order_book_balance": _score_order_book_balance(
            bid_depth,
            ask_depth,
        ),
        "volume_stability": _score_volume_stability(
            historical_volumes,
        ),
    }

    available = {
        key: value
        for key, value in component_scores.items()
        if value is not None
    }

    total_weight = sum(
        LIQUIDITY_WEIGHTS[key]
        for key in available
    )

    data_coverage = round(
        total_weight / sum(LIQUIDITY_WEIGHTS.values()) * 100,
        2,
    )

    if total_weight > 0:
        weighted_score = sum(
            component_scores[key] * LIQUIDITY_WEIGHTS[key]
            for key in available
        ) / total_weight
    else:
        weighted_score = None

    # Confidence reflects the amount and quality of available evidence.
    confidence_factors = []

    if relative_volume is not None:
        history_count = len(_valid_volumes(historical_volumes))
        confidence_factors.append(
            min(1.0, history_count / 10.0)
        )

    if spread_percent is not None:
        confidence_factors.append(1.0)

    if depth_data is not None:
        confidence_factors.append(1.0)

    if (
        component_scores["volume_stability"] is not None
    ):
        confidence_factors.append(
            min(1.0, len(_valid_volumes(historical_volumes)) / 10.0)
        )

    if component_scores["order_book_balance"] is not None:
        confidence_factors.append(1.0)

    confidence = (
        round(mean(confidence_factors), 2)
        if confidence_factors
        else 0.0
    )

    score_available = (
        weighted_score is not None
        and data_coverage >= MIN_DATA_COVERAGE
        and confidence >= MIN_CONFIDENCE
    )

    return {
        "liquidity_score": (
            round(weighted_score, 2)
            if score_available
            else None
        ),
        "component_scores": component_scores,
        "data_coverage": data_coverage,
        "confidence": confidence,
        "available_components": list(available.keys()),
        "missing_components": [
            key
            for key, value in component_scores.items()
            if value is None
        ],
        "evidence": {
            "relative_volume": relative_volume,
            "spread_percent": (
                round(spread_percent, 6)
                if spread_percent is not None
                else None
            ),
            "bid_depth": bid_depth,
            "ask_depth": ask_depth,
            "total_depth": total_depth,
            "depth_band_percent": band_percent,
            "depth_reference_usd": depth_reference_usd,
        },
        "status": (
            "CALCULATED"
            if score_available
            else "INSUFFICIENT_DATA"
        ),
        "automatic_trading": False,
    }


# ==========================================
# LEGACY VOLUME EVALUATION
# ==========================================

def evaluate_volume(
    current_volume,
    historical_volumes,
    bid,
    ask,
    order_book,
    relative_volume_min=1.5,
    max_spread_percent=DEFAULT_MAX_SPREAD_PERCENT,
):
    """
    Evaluate volume and liquidity conditions.

    Existing status and return keys are preserved.
    New liquidity scoring information is added.
    """

    relative_volume = calculate_relative_volume(
        current_volume,
        historical_volumes,
    )

    spread_ok = check_spread(
        bid,
        ask,
        max_spread_percent,
    )

    depth_ok = check_order_book_depth(order_book)

    if relative_volume is None:
        status = "INSUFFICIENT_DATA"

    elif (
        relative_volume >= relative_volume_min
        and spread_ok
        and depth_ok
    ):
        status = "PASS"

    else:
        status = "REJECT"

    scoring = calculate_liquidity_score(
        current_volume=current_volume,
        historical_volumes=historical_volumes,
        bid=bid,
        ask=ask,
        order_book=order_book,
        max_spread_percent=max_spread_percent,
    )

    return {
        "relative_volume": relative_volume,
        "spread_ok": spread_ok,
        "depth_ok": depth_ok,
        "status": status,
        "liquidity_score": scoring["liquidity_score"],
        "component_scores": scoring["component_scores"],
        "data_coverage": scoring["data_coverage"],
        "confidence": scoring["confidence"],
        "scoring_status": scoring["status"],
        "liquidity_evidence": scoring["evidence"],
    }
