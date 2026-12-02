
"""Evidence-based opportunity scoring engine.

Missing or invalid evidence is excluded from the score denominator.
The engine does not generate trading signals or execute trades.
"""

from math import isfinite


DEFAULT_WEIGHTS = {
    "technical": 30,
    "liquidity": 25,
    "onchain": 20,
    "fundamental": 15,
    "market_quality": 10,
}

MIN_COVERAGE_FOR_FINAL_SCORE = 0.60
MIN_CONFIDENCE_FOR_FINAL_SCORE = 0.50


def _valid_score(value):
    """Return a valid score between 0 and 100, otherwise None."""

    if isinstance(value, bool):
        return None

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not isfinite(number) or not 0 <= number <= 100:
        return None

    return number


def _valid_weight(value):
    """Return a positive finite weight, otherwise None."""

    if isinstance(value, bool):
        return None

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not isfinite(number) or number <= 0:
        return None

    return number


def _normalize_weights(weights):
    """Validate scoring weights."""

    if not isinstance(weights, dict) or not weights:
        return None

    normalized = {}

    for category, weight in weights.items():
        if not isinstance(category, str) or not category.strip():
            return None

        valid_weight = _valid_weight(weight)

        if valid_weight is None:
            return None

        normalized[category] = valid_weight

    return normalized


def score_opportunity(
    evidence,
    weights=None,
    min_coverage=MIN_COVERAGE_FOR_FINAL_SCORE,
    min_confidence=MIN_CONFIDENCE_FOR_FINAL_SCORE,
):
    """Calculate an evidence-based opportunity score.

    evidence example:
        {
            "technical": {"score": 80, "confidence": 0.9},
            "liquidity": {"score": 75, "confidence": 0.8},
            "onchain": None,
            "fundamental": {"score": 70, "confidence": 0.7},
            "market_quality": {"score": 90, "confidence": 0.95},
        }

    Missing categories are excluded from the denominator.
    A final score is returned only when coverage and confidence
    requirements are satisfied.
    """

    if not isinstance(evidence, dict):
        raise TypeError("evidence must be a dictionary.")

    active_weights = _normalize_weights(
        weights if weights is not None else DEFAULT_WEIGHTS
    )

    if active_weights is None:
        raise ValueError("Invalid scoring weights.")

    valid_coverage = _valid_score(min_coverage * 100)
    valid_confidence = _valid_score(min_confidence * 100)

    if valid_coverage is None or valid_confidence is None:
        raise ValueError("Coverage and confidence thresholds must be between 0 and 1.")

    total_weight = sum(active_weights.values())
    available_weight = 0.0
    weighted_score = 0.0
    weighted_confidence = 0.0
    details = {}

    for category, weight in active_weights.items():
        item = evidence.get(category)

        if not isinstance(item, dict):
            details[category] = {
                "status": "MISSING",
                "score": None,
                "confidence": None,
                "weight": weight,
            }
            continue

        score = _valid_score(item.get("score"))
        confidence = item.get("confidence")

        if isinstance(confidence, bool):
            confidence = None
        else:
            try:
                confidence = float(confidence)
            except (TypeError, ValueError, OverflowError):
                confidence = None

        if (
            score is None
            or confidence is None
            or not isfinite(confidence)
            or not 0 <= confidence <= 1
        ):
            details[category] = {
                "status": "INVALID",
                "score": None,
                "confidence": None,
                "weight": weight,
            }
            continue

        available_weight += weight
        weighted_score += score * weight
        weighted_confidence += confidence * weight

        details[category] = {
            "status": "VALID",
            "score": round(score, 2),
            "confidence": round(confidence, 4),
            "weight": weight,
        }

    coverage = available_weight / total_weight if total_weight else 0.0

    average_confidence = (
        weighted_confidence / available_weight
        if available_weight
        else 0.0
    )

    final_score = (
        weighted_score / available_weight
        if available_weight
        else None
    )

    sufficient_coverage = coverage >= valid_coverage / 100
    sufficient_confidence = (
        average_confidence >= valid_confidence / 100
    )

    calculated = (
        final_score is not None
        and sufficient_coverage
        and sufficient_confidence
    )

    if calculated:
        status = "CALCULATED"
    elif available_weight == 0:
        status = "INSUFFICIENT_DATA"
    else:
        status = "NOT_CALCULATED"

    return {
        "status": status,
        "final_score": (
            round(final_score, 2)
            if calculated
            else None
        ),
        "coverage": round(coverage, 4),
        "confidence": round(average_confidence, 4),
        "available_weight": round(available_weight, 2),
        "total_weight": round(total_weight, 2),
        "categories": details,
        "automatic_trading": False,
    }


def rank_opportunities(opportunities):
    """Rank opportunities with calculated scores first."""

    if not isinstance(opportunities, (list, tuple)):
        return []

    valid = [
        item
        for item in opportunities
        if isinstance(item, dict)
        and item.get("scoring", {}).get("status") == "CALCULATED"
        and _valid_score(
            item.get("scoring", {}).get("final_score")
        ) is not None
    ]

    return sorted(
        valid,
        key=lambda item: item["scoring"]["final_score"],
        reverse=True,
    )

