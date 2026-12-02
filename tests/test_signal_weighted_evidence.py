
import pytest

from technical_analysis.signal_engine import (
    DEFAULT_TIMEFRAMES,
    analyze_evidence,
)


def make_weighted_evidence():
    """Build deterministic synthetic evidence for weighted-signal tests."""

    timeframes = {}
    ichimoku = {}
    market_structure = {}
    ict = {}

    for timeframe in DEFAULT_TIMEFRAMES:
        timeframes[timeframe] = {
            "status": "CALCULATED",
            "trend": "BULLISH",
            "score": 80,
            "confidence": 0.8,
            "price": 100,
        }

        ichimoku[timeframe] = {
            "trend": "BULLISH",
            "tenkan": 102,
            "kijun": 100,
            "senkou_a": 102,
            "senkou_b": 99,
        }

        market_structure[timeframe] = {
            "status": "CALCULATED",
            "trend": "NEUTRAL",
            "structure_event": None,
            "liquidity_sweeps": [],
        }

        ict[timeframe] = {
            "fvg": {
                "status": "CALCULATED",
                "fvgs": [],
            },
            "order_blocks": {
                "status": "CALCULATED",
                "order_blocks": [],
            },
        }

    market_structure["1h"]["trend"] = "BULLISH"
    market_structure["1h"]["structure_event"] = {
        "type": "BOS",
        "direction": "BULLISH",
        "level": 101,
    }

    ict["1h"]["fvg"]["fvgs"] = [
        {
            "type": "FVG",
            "direction": "BULLISH",
            "status": "ACTIVE",
            "lower": 99,
            "upper": 101,
        }
    ]

    return {
        "timeframes": timeframes,
        "ichimoku": ichimoku,
        "market_structure": market_structure,
        "ict": ict,
    }


def test_weighted_engine_returns_score_and_component_breakdown():
    result = analyze_evidence(make_weighted_evidence())

    assert result["signal"] == "LONG"
    assert result["version"] == "0.3.0"

    assert 0 <= result["evidence_score"] <= 100
    assert result["evidence_quality"] in {
        "HIGH",
        "MEDIUM",
        "LOW",
    }
    assert result["direction_alignment"] == "BULLISH"

    assert set(result["component_scores"]) == {
        "mtf",
        "ichimoku",
        "market_structure",
        "ict",
    }

    for score in result["component_scores"].values():
        assert 0 <= score <= 100


def test_component_weights_are_reported_and_sum_to_100():
    result = analyze_evidence(make_weighted_evidence())

    weights = result["component_weights"]

    assert weights == {
        "mtf": 30,
        "ichimoku": 25,
        "market_structure": 25,
        "ict": 20,
    }
    assert sum(weights.values()) == 100


def test_low_mtf_confidence_reduces_mtf_component_score():
    strong_evidence = make_weighted_evidence()
    weak_evidence = make_weighted_evidence()

    for timeframe in DEFAULT_TIMEFRAMES:
        weak_evidence["timeframes"][timeframe]["confidence"] = 0.2

    strong_result = analyze_evidence(strong_evidence)
    weak_result = analyze_evidence(weak_evidence)

    assert (
        weak_result["component_scores"]["mtf"]
        < strong_result["component_scores"]["mtf"]
    )


def test_ichimoku_internal_conflict_is_not_full_bullish_confirmation():
    aligned_evidence = make_weighted_evidence()
    conflicting_evidence = make_weighted_evidence()

    conflicting_evidence["ichimoku"]["1h"].update({
        "tenkan": 98,
        "kijun": 100,
        "senkou_a": 98,
        "senkou_b": 101,
    })

    aligned_result = analyze_evidence(aligned_evidence)
    conflicting_result = analyze_evidence(conflicting_evidence)

    assert (
        conflicting_result["component_scores"]["ichimoku"]
        < aligned_result["component_scores"]["ichimoku"]
    )


def test_opposing_choch_is_not_ignored_by_weighted_engine():
    evidence = make_weighted_evidence()

    evidence["market_structure"]["1h"]["structure_event"] = {
        "type": "CHOCH",
        "direction": "BEARISH",
        "level": 104,
    }

    result = analyze_evidence(evidence)

    assert result["signal"] == "NO_TRADE"
    assert "CONFLICTING_EVIDENCE" in result["reasons"]


def test_missing_ict_evidence_does_not_receive_full_component_score():
    complete_evidence = make_weighted_evidence()
    missing_evidence = make_weighted_evidence()

    for timeframe in DEFAULT_TIMEFRAMES:
        missing_evidence["ict"][timeframe] = {}

    complete_result = analyze_evidence(complete_evidence)
    missing_result = analyze_evidence(missing_evidence)

    assert (
        missing_result["component_scores"]["ict"]
        < complete_result["component_scores"]["ict"]
    )
    assert missing_result["evidence_coverage"] < 100


def test_weighted_score_is_not_a_success_probability():
    result = analyze_evidence(make_weighted_evidence())

    assert result["probability_of_success"] is None
    assert result["automatic_trading"] is False
    assert result["entry"] is None
    assert result["stop_loss"] is None
    assert result["targets"] == []
    assert result["risk_reward"] is None


def test_evidence_score_is_finite():
    result = analyze_evidence(make_weighted_evidence())

    assert isinstance(result["evidence_score"], (int, float))
    assert result["evidence_score"] == result["evidence_score"]
    assert result["evidence_score"] not in (
        float("inf"),
        float("-inf"),
    )
def test_higher_ict_quality_increases_ict_component_score():
    high_quality = make_weighted_evidence()
    low_quality = make_weighted_evidence()

    high_quality["ict"]["1h"]["fvg"]["fvgs"][0].update({
        "quality_score": 90,
        "quality_coverage": 1.0,
    })

    low_quality["ict"]["1h"]["fvg"]["fvgs"][0].update({
        "quality_score": 30,
        "quality_coverage": 1.0,
    })

    high_result = analyze_evidence(high_quality)
    low_result = analyze_evidence(low_quality)

    assert (
        high_result["component_scores"]["ict"]
        > low_result["component_scores"]["ict"]
    )


def test_lower_ict_quality_coverage_reduces_evidence_coverage():
    full_coverage = make_weighted_evidence()
    partial_coverage = make_weighted_evidence()

    full_coverage["ict"]["1h"]["fvg"]["fvgs"][0].update({
        "quality_score": 80,
        "quality_coverage": 1.0,
    })

    partial_coverage["ict"]["1h"]["fvg"]["fvgs"][0].update({
        "quality_score": 80,
        "quality_coverage": 0.25,
    })

    full_result = analyze_evidence(full_coverage)
    partial_result = analyze_evidence(partial_coverage)

    assert (
        partial_result["evidence_coverage"]
        < full_result["evidence_coverage"]
    )


def test_invalid_ict_quality_does_not_receive_full_quality_credit():
    evidence = make_weighted_evidence()

    evidence["ict"]["1h"]["fvg"]["fvgs"][0].update({
        "quality_score": 150,
        "quality_coverage": 1.0,
    })

    result = analyze_evidence(evidence)

    assert 0 <= result["component_scores"]["ict"] <= 100
    assert result["automatic_trading"] is False