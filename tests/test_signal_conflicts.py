
import pytest

from technical_analysis.signal_engine import (
    DEFAULT_TIMEFRAMES,
    analyze_evidence,
)


def make_evidence():
    """Create deterministic synthetic evidence for conflict tests."""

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

    return {
        "timeframes": timeframes,
        "ichimoku": ichimoku,
        "market_structure": market_structure,
        "ict": ict,
    }


def test_aligned_timeframes_have_no_mtf_conflict():
    result = analyze_evidence(make_evidence())

    assert result["mtf_conflicts"] == []
    assert result["conflict_severity"] == "NONE"


def test_single_low_timeframe_opposition_is_detected():
    evidence = make_evidence()
    evidence["timeframes"]["15m"]["trend"] = "BEARISH"

    result = analyze_evidence(evidence)

    assert "15m" in result["mtf_conflicts"]
    assert result["conflict_severity"] == "LOW"


def test_high_timeframe_opposition_is_detected():
    evidence = make_evidence()
    evidence["timeframes"]["1d"]["trend"] = "BEARISH"

    result = analyze_evidence(evidence)

    assert "1d" in result["mtf_conflicts"]
    assert result["conflict_severity"] == "HIGH"
    assert result["signal"] == "NO_TRADE"


def test_multiple_high_timeframe_conflicts_are_critical():
    evidence = make_evidence()
    evidence["timeframes"]["4h"]["trend"] = "BEARISH"
    evidence["timeframes"]["1d"]["trend"] = "BEARISH"

    result = analyze_evidence(evidence)

    assert set(result["mtf_conflicts"]) == {"4h", "1d"}
    assert result["conflict_severity"] == "CRITICAL"
    assert result["signal"] == "NO_TRADE"


def test_mtf_conflict_penalty_is_reported():
    evidence = make_evidence()
    evidence["timeframes"]["15m"]["trend"] = "BEARISH"

    result = analyze_evidence(evidence)

    assert result["adjusted_evidence_score"] <= result["evidence_score"]
    assert result["conflict_penalty"] >= 0


def test_ichimoku_structure_opposition_is_reported():
    evidence = make_evidence()

    evidence["market_structure"]["1h"].update({
        "trend": "BEARISH",
        "structure_event": {
            "type": "BOS",
            "direction": "BEARISH",
            "level": 101,
        },
    })

    result = analyze_evidence(evidence)

    assert "1h" in result["conflicting_timeframes"]
    assert result["signal"] == "NO_TRADE"


def test_ict_opposition_is_reported_separately():
    evidence = make_evidence()

    evidence["ict"]["1h"]["fvg"]["fvgs"] = [
        {
            "type": "FVG",
            "direction": "BEARISH",
            "status": "ACTIVE",
            "lower": 99,
            "upper": 101,
            "quality_score": 90,
            "quality_coverage": 1.0,
        }
    ]

    result = analyze_evidence(evidence)

    assert "1h" in result["ict_conflicting_timeframes"]
    assert result["signal"] == "NO_TRADE"


def test_missing_timeframe_is_not_counted_as_conflict():
    evidence = make_evidence()
    evidence["timeframes"]["1d"]["status"] = "ERROR"

    result = analyze_evidence(evidence)

    assert "1d" not in result["mtf_conflicts"]


def test_neutral_timeframe_is_not_counted_as_conflict():
    evidence = make_evidence()
    evidence["timeframes"]["15m"]["trend"] = "NEUTRAL"

    result = analyze_evidence(evidence)

    assert "15m" not in result["mtf_conflicts"]


def test_conflict_does_not_create_probability_or_trade_levels():
    evidence = make_evidence()
    evidence["timeframes"]["1d"]["trend"] = "BEARISH"

    result = analyze_evidence(evidence)

    assert result["probability_of_success"] is None
    assert result["entry"] is None
    assert result["stop_loss"] is None
    assert result["targets"] == []
    assert result["risk_reward"] is None
    assert result["automatic_trading"] is False
