
"""Evidence-based multi-timeframe signal decision engine.

Combines MTF, Ichimoku, ICT and market-structure evidence.
Analysis only: no order execution, fabricated prices or probabilities.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


DEFAULT_TIMEFRAMES = ("15m", "1h", "4h", "1d")
VALID_TRENDS = {"BULLISH", "BEARISH", "RANGING", "NEUTRAL", "UNKNOWN"}
DIRECTIONS = {"BULLISH", "BEARISH"}

MINIMUM_VALID_TIMEFRAMES = 3
MINIMUM_DIRECTIONAL_TIMEFRAMES = 3

COMPONENT_WEIGHTS = {
    "mtf": 30,
    "ichimoku": 25,
    "market_structure": 25,
    "ict": 20,
}


def _safe_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _clamp_score(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 2)


def _validate_configuration(
    timeframes: tuple[str, ...],
    minimum_valid_timeframes: int,
    minimum_directional_timeframes: int,
) -> None:
    if (
        not isinstance(timeframes, tuple)
        or not timeframes
        or any(not isinstance(tf, str) or not tf.strip() for tf in timeframes)
        or len(set(timeframes)) != len(timeframes)
    ):
        raise ValueError("timeframes must be a non-empty tuple of unique names")

    for name, value in (
        ("minimum_valid_timeframes", minimum_valid_timeframes),
        ("minimum_directional_timeframes", minimum_directional_timeframes),
    ):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not 1 <= value <= len(timeframes)
        ):
            raise ValueError(f"{name} is out of range")


def _normalize_trend(value: Any) -> str:
    if not isinstance(value, str):
        return "UNKNOWN"
    trend = value.strip().upper()
    return trend if trend in VALID_TRENDS else "UNKNOWN"


def _normalize_timeframe_result(
    timeframe: str,
    result: Any,
) -> dict[str, Any]:
    invalid = {
        "timeframe": timeframe,
        "status": "INVALID_DATA",
        "trend": "UNKNOWN",
        "score": None,
        "confidence": None,
        "price": None,
    }
    if not isinstance(result, Mapping):
        return invalid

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
        return invalid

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
    valid = [item for item in results if item["status"] == "CALCULATED"]
    bullish = sum(item["trend"] == "BULLISH" for item in valid)
    bearish = sum(item["trend"] == "BEARISH" for item in valid)
    return {
        "bullish": bullish,
        "bearish": bearish,
        "valid_timeframes": len(valid),
        "directional_score": (
            round(100 * max(bullish, bearish) / len(valid), 2)
            if valid else None
        ),
    }


def _normalize_zone(item: Any, expected_type: str) -> dict[str, Any] | None:
    if not isinstance(item, Mapping):
        return None
    if str(item.get("type", "")).upper() != expected_type:
        return None

    direction = str(item.get("direction", "")).upper()
    status = str(item.get("status", "")).upper()
    allowed_statuses = (
        {"ACTIVE", "FILLED", "INVALIDATED"}
        if expected_type == "FVG"
        else {"ACTIVE", "MITIGATED", "INVALIDATED"}
    )
    lower = _safe_number(item.get("lower"))
    upper = _safe_number(item.get("upper"))

    if (
        direction not in DIRECTIONS
        or status not in allowed_statuses
        or lower is None
        or upper is None
        or lower <= 0
        or upper <= lower
    ):
        return None

    raw_quality = _safe_number(item.get("quality_score"))
    raw_coverage = _safe_number(item.get("quality_coverage"))
    quality_score = (
        raw_quality if raw_quality is not None and 0 <= raw_quality <= 100
        else None
    )
    quality_coverage = (
        raw_coverage if raw_coverage is not None and 0 <= raw_coverage <= 1
        else None
    )
    return {
        "type": expected_type,
        "direction": direction,
        "status": status,
        "lower": lower,
        "upper": upper,
        "midpoint": (lower + upper) / 2,
        "quality_score": quality_score,
        "quality_coverage": quality_coverage,
    }


def _normalize_ichimoku(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        return {"status": "INVALID_DATA", "trend": "UNKNOWN"}
    trend = _normalize_trend(value.get("trend"))
    tenkan = _safe_number(value.get("tenkan"))
    kijun = _safe_number(value.get("kijun"))
    senkou_a = _safe_number(value.get("senkou_a"))
    senkou_b = _safe_number(value.get("senkou_b"))
    if (
        trend not in DIRECTIONS
        or any(
            item is None or item <= 0
            for item in (tenkan, kijun, senkou_a, senkou_b)
        )
    ):
        return {"status": "INVALID_DATA", "trend": "UNKNOWN"}
    return {
        "status": "CALCULATED",
        "trend": trend,
        "tenkan": tenkan,
        "kijun": kijun,
        "senkou_a": senkou_a,
        "senkou_b": senkou_b,
    }


def _normalize_market_structure(value: Any) -> dict[str, Any]:
    invalid = {
        "status": "INVALID_DATA",
        "trend": "UNKNOWN",
        "structure_event": None,
        "liquidity_sweeps": [],
    }
    if not isinstance(value, Mapping):
        return invalid

    status = str(value.get("status", "UNKNOWN")).upper()
    trend = _normalize_trend(value.get("trend"))
    if status != "CALCULATED" or trend not in (
        DIRECTIONS | {"RANGING", "NEUTRAL"}
    ):
        return invalid

    event = value.get("structure_event")
    normalized_event = None
    if isinstance(event, Mapping):
        event_type = str(event.get("type", "")).upper()
        event_direction = str(event.get("direction", "")).upper()
        level = _safe_number(event.get("level"))
        if (
            event_type in {"BOS", "CHOCH"}
            and event_direction in DIRECTIONS
            and level is not None
            and level > 0
        ):
            normalized_event = {
                "type": event_type,
                "direction": event_direction,
                "level": level,
            }

    sweeps = []
    raw_sweeps = value.get("liquidity_sweeps", [])
    if isinstance(raw_sweeps, list):
        for sweep in raw_sweeps:
            if not isinstance(sweep, Mapping):
                continue
            sweep_type = str(sweep.get("type", "")).upper()
            level = _safe_number(sweep.get("level"))
            if (
                sweep_type in {"BULLISH_SWEEP", "BEARISH_SWEEP"}
                and level is not None
                and level > 0
            ):
                sweeps.append({
                    "type": sweep_type,
                    "direction": (
                        "BULLISH" if sweep_type == "BULLISH_SWEEP"
                        else "BEARISH"
                    ),
                    "level": level,
                })

    return {
        "status": "CALCULATED",
        "trend": trend,
        "structure_event": normalized_event,
        "liquidity_sweeps": sweeps,
    }


def _normalize_ict(value: Any, key: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        return {"status": "INVALID_DATA", "zones": []}
    if str(value.get("status", "UNKNOWN")).upper() != "CALCULATED":
        return {"status": "INVALID_DATA", "zones": []}

    plural_key = "fvgs" if key == "FVG" else "order_blocks"
    raw_items = value.get(plural_key, [])
    if not isinstance(raw_items, list):
        return {"status": "INVALID_DATA", "zones": []}

    zones = []
    for item in raw_items:
        normalized = _normalize_zone(item, key)
        if normalized is not None:
            zones.append(normalized)
    return {"status": "CALCULATED", "zones": zones}


def _get_non_directional_reason(
    results: list[dict[str, Any]],
) -> str | None:
    trends = {
        item["trend"] for item in results
        if item["status"] == "CALCULATED"
    }
    return "RANGING_MARKET_PRESENT" if "RANGING" in trends else None


def _calculate_mtf_component(
    results: list[dict[str, Any]],
) -> tuple[float, float]:
    valid = [item for item in results if item["status"] == "CALCULATED"]
    if not valid:
        return 0.0, 0.0
    score = sum(
        item["score"] * item["confidence"] for item in valid
    ) / len(valid)
    coverage = 100.0 * len(valid) / len(results)
    return _clamp_score(score), _clamp_score(coverage)


def _calculate_ichimoku_component(
    details: Mapping[str, Any],
) -> tuple[float, float]:
    scores = []
    valid_count = 0
    for item in details.values():
        ichi = item["ichimoku"]
        if ichi["status"] != "CALCULATED":
            continue
        valid_count += 1
        if ichi["trend"] == "BULLISH":
            tenkan_aligned = ichi["tenkan"] > ichi["kijun"]
            cloud_aligned = ichi["senkou_a"] > ichi["senkou_b"]
        else:
            tenkan_aligned = ichi["tenkan"] < ichi["kijun"]
            cloud_aligned = ichi["senkou_a"] < ichi["senkou_b"]
        scores.append(
            50.0
            + (25.0 if tenkan_aligned else 0.0)
            + (25.0 if cloud_aligned else 0.0)
        )
    if not scores:
        return 0.0, 0.0
    return (
        _clamp_score(sum(scores) / len(scores)),
        _clamp_score(100.0 * valid_count / len(details)),
    )


def _calculate_structure_component(
    details: Mapping[str, Any],
) -> tuple[float, float]:
    scores = []
    valid_count = 0
    for item in details.values():
        structure = item["market_structure"]
        if structure["status"] != "CALCULATED":
            continue
        valid_count += 1
        trend = structure["trend"]
        event = structure["structure_event"]
        if event is not None:
            scores.append(100.0)
        elif trend in DIRECTIONS:
            scores.append(60.0)
        else:
            scores.append(50.0)
    if not scores:
        return 0.0, 0.0
    return (
        _clamp_score(sum(scores) / len(scores)),
        _clamp_score(100.0 * valid_count / len(details)),
    )


def _calculate_ict_component(
    details: Mapping[str, Any],
) -> tuple[float, float]:
    scores = []
    coverage_values = []
    for item in details.values():
        if (
            item["fvg"]["status"] != "CALCULATED"
            or item["order_blocks"]["status"] != "CALCULATED"
        ):
            continue
        relevant = item["relevant_ict_zones"]
        if not relevant:
            scores.append(0.0)
            coverage_values.append(1.0)
            continue

        zone_scores = []
        zone_coverages = []
        for zone in relevant:
            quality = zone.get("quality_score")
            quality_coverage = zone.get("quality_coverage")
            if quality is None or quality_coverage is None:
                zone_scores.append(50.0)
                zone_coverages.append(0.0)
            else:
                zone_scores.append(_clamp_score(float(quality)))
                zone_coverages.append(
                    max(0.0, min(1.0, float(quality_coverage)))
                )
        if zone_scores:
            scores.append(sum(zone_scores) / len(zone_scores))
            coverage_values.append(
                sum(zone_coverages) / len(zone_coverages)
            )

    if not scores:
        return 0.0, 0.0
    return (
        _clamp_score(sum(scores) / len(scores)),
        _clamp_score(100.0 * sum(coverage_values) / len(coverage_values)),
    )


def _weighted_evidence_quality(score: float, coverage: float) -> str:
    if coverage >= 75 and score >= 70:
        return "HIGH"
    if coverage >= 50 and score >= 45:
        return "MEDIUM"
    return "LOW"


def _detect_mtf_conflicts(
    results: list[dict[str, Any]],
) -> tuple[list[str], str]:
    """Find MTF outliers; timeframe order defines lower-to-higher priority."""
    valid = [
        item for item in results
        if item["status"] == "CALCULATED" and item["trend"] in DIRECTIONS
    ]
    if len(valid) < 2:
        return [], "NONE"

    bullish = sum(item["trend"] == "BULLISH" for item in valid)
    bearish = sum(item["trend"] == "BEARISH" for item in valid)

    if bullish == bearish:
        # On a tie, use the earliest available timeframe as the baseline.
        dominant = valid[0]["trend"]
        opposing = [item for item in valid if item["trend"] != dominant]
    else:
        dominant = "BULLISH" if bullish > bearish else "BEARISH"
        opposing = [item for item in valid if item["trend"] != dominant]

    if not opposing:
        return [], "NONE"

    conflicts = [item["timeframe"] for item in opposing]
    positions = {
        item["timeframe"]: index for index, item in enumerate(results)
    }
    high_positions = [
        positions[timeframe] for timeframe in conflicts
        if positions[timeframe] >= 2
    ]

    if len(high_positions) >= 2:
        severity = "CRITICAL"
    elif high_positions:
        severity = "HIGH"
    elif any(positions[tf] == 1 for tf in conflicts):
        severity = "MEDIUM"
    else:
        severity = "LOW"
    return conflicts, severity


def _conflict_penalty(severity: str) -> float:
    """Heuristic score deduction; it is not a calibrated probability."""
    return {
        "NONE": 0.0,
        "LOW": 5.0,
        "MEDIUM": 10.0,
        "HIGH": 15.0,
        "CRITICAL": 25.0,
    }.get(severity, 0.0)


def _merge_conflict_severity(*severities: str) -> str:
    ranking = {
        "NONE": 0,
        "LOW": 1,
        "MEDIUM": 2,
        "HIGH": 3,
        "CRITICAL": 4,
    }
    return max(
        severities,
        key=lambda value: ranking.get(value, 0),
        default="NONE",
    )


def analyze_evidence(
    evidence: Mapping[str, Any],
    *,
    timeframes: tuple[str, ...] = DEFAULT_TIMEFRAMES,
    minimum_valid_timeframes: int = MINIMUM_VALID_TIMEFRAMES,
    minimum_directional_timeframes: int = MINIMUM_DIRECTIONAL_TIMEFRAMES,
) -> dict[str, Any]:
    """Evaluate weighted evidence and return an analysis-only decision."""
    if not isinstance(evidence, Mapping):
        raise TypeError("evidence must be a mapping")
    _validate_configuration(
        timeframes,
        minimum_valid_timeframes,
        minimum_directional_timeframes,
    )

    raw_timeframes = evidence.get("timeframes", {})
    raw_ichimoku = evidence.get("ichimoku", {})
    raw_structure = evidence.get("market_structure", {})
    raw_ict = evidence.get("ict", {})
    if not isinstance(raw_timeframes, Mapping):
        raw_timeframes = {}
    if not isinstance(raw_ichimoku, Mapping):
        raw_ichimoku = {}
    if not isinstance(raw_structure, Mapping):
        raw_structure = {}
    if not isinstance(raw_ict, Mapping):
        raw_ict = {}

    results = []
    details = {}
    bullish_support = 0
    bearish_support = 0
    ichimoku_bullish = 0
    ichimoku_bearish = 0
    structural_confirmation_bullish = 0
    structural_confirmation_bearish = 0
    ranging_structure_timeframes = []
    conflicts = []

    for timeframe in timeframes:
        mtf = _normalize_timeframe_result(
            timeframe,
            raw_timeframes.get(timeframe),
        )
        ichimoku = _normalize_ichimoku(
            raw_ichimoku.get(timeframe)
        )
        structure = _normalize_market_structure(
            raw_structure.get(timeframe)
        )
        tf_ict = raw_ict.get(timeframe)
        if not isinstance(tf_ict, Mapping):
            tf_ict = {}

        fvg = _normalize_ict(tf_ict.get("fvg"), "FVG")
        order_blocks = _normalize_ict(
            tf_ict.get("order_blocks"),
            "ORDER_BLOCK",
        )
        price = mtf["price"]
        directions = []

        if mtf["status"] == "CALCULATED" and mtf["trend"] in DIRECTIONS:
            directions.append(("MTF", mtf["trend"]))

        if ichimoku["status"] == "CALCULATED":
            directions.append(("ICHIMOKU", ichimoku["trend"]))
            if ichimoku["trend"] == "BULLISH":
                ichimoku_bullish += 1
            else:
                ichimoku_bearish += 1

        structure_direction = None
        if structure["status"] == "CALCULATED":
            if structure["trend"] == "RANGING":
                ranging_structure_timeframes.append(timeframe)
            event = structure["structure_event"]
            if event is not None:
                structure_direction = event["direction"]
            elif structure["trend"] in DIRECTIONS:
                structure_direction = structure["trend"]
            if structure_direction is not None:
                directions.append(
                    ("MARKET_STRUCTURE", structure_direction)
                )

        all_zones = fvg["zones"] + order_blocks["zones"]
        relevant_zones = [
            zone for zone in all_zones
            if (
                zone["status"] == "ACTIVE"
                and price is not None
                and zone["lower"] <= price <= zone["upper"]
            )
        ]
        ict_directions = {
            zone["direction"] for zone in relevant_zones
        }
        if len(ict_directions) == 1:
            directions.append(
                ("ICT_ZONE", next(iter(ict_directions)))
            )
        elif len(ict_directions) > 1:
            conflicts.append(timeframe)

        bullish = sum(
            direction == "BULLISH" for _, direction in directions
        )
        bearish = sum(
            direction == "BEARISH" for _, direction in directions
        )
        if bullish and bearish and timeframe not in conflicts:
            conflicts.append(timeframe)

        bullish_support += bullish
        bearish_support += bearish
        if (
            structure_direction == "BULLISH"
            or "BULLISH" in ict_directions
        ):
            structural_confirmation_bullish += 1
        if (
            structure_direction == "BEARISH"
            or "BEARISH" in ict_directions
        ):
            structural_confirmation_bearish += 1

        results.append(mtf)
        details[timeframe] = {
            "mtf": mtf,
            "ichimoku": ichimoku,
            "market_structure": structure,
            "fvg": fvg,
            "order_blocks": order_blocks,
            "relevant_ict_zones": relevant_zones,
            "bullish_evidence_count": bullish,
            "bearish_evidence_count": bearish,
        }

    mtf_score, mtf_coverage = _calculate_mtf_component(results)
    ichi_score, ichi_coverage = _calculate_ichimoku_component(details)
    structure_score, structure_coverage = (
        _calculate_structure_component(details)
    )
    ict_score, ict_coverage = _calculate_ict_component(details)

    component_scores = {
        "mtf": mtf_score,
        "ichimoku": ichi_score,
        "market_structure": structure_score,
        "ict": ict_score,
    }
    component_coverages = {
        "mtf": mtf_coverage,
        "ichimoku": ichi_coverage,
        "market_structure": structure_coverage,
        "ict": ict_coverage,
    }
    evidence_score = _clamp_score(sum(
        component_scores[name] * COMPONENT_WEIGHTS[name]
        for name in COMPONENT_WEIGHTS
    ) / 100.0)
    evidence_coverage = _clamp_score(sum(
        component_coverages[name] * COMPONENT_WEIGHTS[name]
        for name in COMPONENT_WEIGHTS
    ) / 100.0)

    directional = _calculate_directional_evidence(results)
    mtf_conflicts, mtf_conflict_severity = _detect_mtf_conflicts(results)

    ict_conflicting_timeframes = []
    for timeframe, item in details.items():
        ict_directions = {
            zone["direction"] for zone in item["relevant_ict_zones"]
        }
        primary_directions = set()
        mtf = item["mtf"]
        ichi = item["ichimoku"]
        structure = item["market_structure"]

        if mtf["status"] == "CALCULATED" and mtf["trend"] in DIRECTIONS:
            primary_directions.add(mtf["trend"])
        if ichi["status"] == "CALCULATED":
            primary_directions.add(ichi["trend"])

        event = structure["structure_event"]
        if event is not None:
            primary_directions.add(event["direction"])
        elif (
            structure["status"] == "CALCULATED"
            and structure["trend"] in DIRECTIONS
        ):
            primary_directions.add(structure["trend"])

        if (
            len(ict_directions) > 1
            or (
                ict_directions
                and primary_directions
                and any(
                    direction not in primary_directions
                    for direction in ict_directions
                )
            )
        ):
            ict_conflicting_timeframes.append(timeframe)

    # An opposing CHOCH is explicit reversal evidence and must be retained.
    choch_conflicts = []
    for timeframe, item in details.items():
        event = item["market_structure"]["structure_event"]
        if event is None or event["type"] != "CHOCH":
            continue
        event_direction = event["direction"]
        mtf = item["mtf"]
        if (
            mtf["status"] == "CALCULATED"
            and mtf["trend"] in DIRECTIONS
            and mtf["trend"] != event_direction
        ):
            choch_conflicts.append(timeframe)
            continue
        ichi = item["ichimoku"]
        if (
            ichi["status"] == "CALCULATED"
            and ichi["trend"] != event_direction
        ):
            choch_conflicts.append(timeframe)

    for timeframe in choch_conflicts + ict_conflicting_timeframes:
        if timeframe not in conflicts:
            conflicts.append(timeframe)

    # MTF severity measures conflicts across timeframes only.
    # Internal evidence conflicts are handled separately by the signal gate.
    conflict_severity = mtf_conflict_severity
    conflict_penalty = _conflict_penalty(conflict_severity)
    adjusted_evidence_score = _clamp_score(
        evidence_score - conflict_penalty
    )
    evidence_quality = _weighted_evidence_quality(
        adjusted_evidence_score,
        evidence_coverage,
    )

    signal = "NO_TRADE"
    reasons = []
    non_directional_reason = _get_non_directional_reason(results)
    if non_directional_reason is None and ranging_structure_timeframes:
        non_directional_reason = "RANGING_MARKET_PRESENT"

    if directional["valid_timeframes"] < minimum_valid_timeframes:
        reasons.append("INSUFFICIENT_VALID_TIMEFRAMES")
    elif mtf_conflict_severity in {"HIGH", "CRITICAL"}:
        reasons.append("HIGH_TIMEFRAME_CONFLICT")
    elif conflicts or ict_conflicting_timeframes:
        reasons.append("CONFLICTING_EVIDENCE")
    elif non_directional_reason:
        reasons.append(non_directional_reason)
    elif (
        directional["bullish"] >= minimum_directional_timeframes
        and ichimoku_bullish >= 2
        and structural_confirmation_bullish >= 1
        and bullish_support > bearish_support
    ):
        signal = "LONG"
        reasons.append("BULLISH_EVIDENCE_ALIGNMENT")
    elif (
        directional["bearish"] >= minimum_directional_timeframes
        and ichimoku_bearish >= 2
        and structural_confirmation_bearish >= 1
        and bearish_support > bullish_support
    ):
        signal = "SHORT"
        reasons.append("BEARISH_EVIDENCE_ALIGNMENT")
    else:
        reasons.append("INSUFFICIENT_DIRECTIONAL_CONFLUENCE")

    if signal == "NO_TRADE" and evidence_coverage < 100:
        reasons.append("INCOMPLETE_EVIDENCE_COVERAGE")
    if choch_conflicts:
        reasons.append("OPPOSING_CHOCH_DETECTED")

    direction_alignment = "NEUTRAL"
    if bullish_support > bearish_support:
        direction_alignment = "BULLISH"
    elif bearish_support > bullish_support:
        direction_alignment = "BEARISH"

    return {
        "signal": signal,
        "status": (
            "DECISION_READY" if signal != "NO_TRADE" else "NO_TRADE"
        ),
        "version": "0.3.0",
        "directional_evidence": directional,
        "evidence_totals": {
            "bullish": bullish_support,
            "bearish": bearish_support,
            "ichimoku_bullish_timeframes": ichimoku_bullish,
            "ichimoku_bearish_timeframes": ichimoku_bearish,
            "structural_bullish_timeframes": (
                structural_confirmation_bullish
            ),
            "structural_bearish_timeframes": (
                structural_confirmation_bearish
            ),
        },
        "component_scores": component_scores,
        "component_weights": dict(COMPONENT_WEIGHTS),
        "component_coverages": component_coverages,
        "evidence_score": evidence_score,
        "adjusted_evidence_score": adjusted_evidence_score,
        "conflict_penalty": conflict_penalty,
        "conflict_severity": conflict_severity,
        "mtf_conflicts": mtf_conflicts,
        "ict_conflicting_timeframes": ict_conflicting_timeframes,
        "evidence_coverage": evidence_coverage,
        "evidence_quality": evidence_quality,
        "direction_alignment": direction_alignment,
        "timeframe_details": details,
        "conflicting_timeframes": conflicts,
        "ranging_structure_timeframes": ranging_structure_timeframes,
        "reasons": reasons,
        "entry": None,
        "stop_loss": None,
        "targets": [],
        "risk_reward": None,
        "probability_of_success": None,
        "automatic_trading": False,
    }


def generate_signal(
    analysis: Mapping[str, Any],
    *,
    timeframes: tuple[str, ...] = DEFAULT_TIMEFRAMES,
    minimum_valid_timeframes: int = MINIMUM_VALID_TIMEFRAMES,
    minimum_directional_timeframes: int = MINIMUM_DIRECTIONAL_TIMEFRAMES,
) -> dict[str, Any]:
    """Backward-compatible trend-only decision gate."""
    if not isinstance(analysis, Mapping):
        raise TypeError("analysis must be a mapping")
    _validate_configuration(
        timeframes,
        minimum_valid_timeframes,
        minimum_directional_timeframes,
    )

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
    directional = _calculate_directional_evidence(results)
    bullish = directional["bullish"]
    bearish = directional["bearish"]
    valid_count = directional["valid_timeframes"]

    signal = "NO_TRADE"
    reasons = []
    non_directional_reason = _get_non_directional_reason(results)
    if valid_count < minimum_valid_timeframes:
        reasons.append("INSUFFICIENT_VALID_TIMEFRAMES")
    elif non_directional_reason:
        reasons.append(non_directional_reason)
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
        "status": (
            "DECISION_READY" if signal != "NO_TRADE" else "NO_TRADE"
        ),
        "directional_evidence": directional,
        "timeframes": results,
        "reasons": reasons,
        "entry": None,
        "stop_loss": None,
        "targets": [],
        "risk_reward": None,
        "automatic_trading": False,
        "probability_of_success": None,
        "version": "0.1.2",
    }


def analyze_signal(
    analysis: Mapping[str, Any],
    **kwargs: Any,
) -> dict[str, Any]:
    """Backward-compatible public alias."""
    return generate_signal(analysis, **kwargs)
