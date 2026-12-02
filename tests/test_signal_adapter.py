
from __future__ import annotations

import pytest

from technical_analysis.signal_adapter import (
    analyze_candidate_signal,
    build_signal_evidence,
)


TIMEFRAMES = ("15m", "1h", "4h", "1d")


def make_scanner_analysis() -> dict:
    """Create deterministic scanner-shaped analysis data for testing."""

    timeframes = {}
    ichimoku = {
        "tenkan": 105.0,
        "kijun": 102.0,
        "senkou_a": 103.0,
        "senkou_b": 100.0,
        "trend": "BULLISH",
    }

    for timeframe in TIMEFRAMES:
        timeframes[timeframe] = {
            "status": "CALCULATED",
            "candles": 100,
            "price": 110.0,
            "trend": "BULLISH",
            "score": 90.0,
            "confidence": 0.9,
            "indicators": {
                "ema_20": 108.0,
                "ema_50": 105.0,
                "rsi_14": 60.0,
                "ichimoku": dict(ichimoku),
            },
        }

    market_structure = {
        timeframe: {
            "status": "CALCULATED",
            "trend": "BULLISH",
            "structure_event": {
                "type": "BOS",
                "direction": "BULLISH",
                "level": 109.0,
                "close": 110.0,
            },
        }
        for timeframe in TIMEFRAMES
    }

    ict = {
        timeframe: {
            "status": "CALCULATED",
            "fvg": {
                "status": "CALCULATED",
                "fvgs": [],
                "latest_fvg": None,
            },
            "order_blocks": {
                "status": "CALCULATED",
                "order_blocks": [],
                "latest_order_block": None,
            },
        }
        for timeframe in TIMEFRAMES
    }

    return {
        "technical_analysis": {
            "timeframes": timeframes,
        },
        "market_structure_analysis": market_structure,
        "ict_analysis": ict,
    }


def make_ict_zone(
    zone_type: str,
    quality_score: float,
    status: str = "ACTIVE",
) -> dict:
    """Create a deterministic ICT zone containing the current price."""

    return {
        "type": zone_type,
        "direction": "BULLISH",
        "status": status,
        "lower": 109.0,
        "upper": 111.0,
        "quality_score": quality_score,
        "quality_coverage": 1.0,
        "quality_model": "heuristic_v1",
        "quality_is_probability": False,
    }


def test_adapter_maps_mtf_and_ichimoku_evidence():
    analysis = make_scanner_analysis()

    evidence = build_signal_evidence(analysis)

    assert evidence["timeframes"]["1h"] == (
        analysis["technical_analysis"]["timeframes"]["1h"]
    )

    assert evidence["ichimoku"]["1h"] == (
        analysis["technical_analysis"]["timeframes"]["1h"]
        ["indicators"]["ichimoku"]
    )


def test_adapter_preserves_market_structure_and_ict():
    analysis = make_scanner_analysis()

    evidence = build_signal_evidence(analysis)

    assert evidence["market_structure"]["4h"] == (
        analysis["market_structure_analysis"]["4h"]
    )

    assert evidence["ict"]["4h"]["fvg"] == (
        analysis["ict_analysis"]["4h"]["fvg"]
    )

    assert evidence["ict"]["4h"]["order_blocks"] == (
        analysis["ict_analysis"]["4h"]["order_blocks"]
    )


def test_missing_evidence_becomes_empty_mappings():
    evidence = build_signal_evidence({})

    assert set(evidence) == {
        "timeframes",
        "ichimoku",
        "market_structure",
        "ict",
    }

    for timeframe in TIMEFRAMES:
        assert evidence["timeframes"][timeframe] == {}
        assert evidence["ichimoku"][timeframe] == {}
        assert evidence["market_structure"][timeframe] == {}
        assert evidence["ict"][timeframe] == {
            "fvg": {},
            "order_blocks": {},
        }


def test_missing_evidence_generates_no_trade():
    result = analyze_candidate_signal({})

    assert result["signal"] == "NO_TRADE"
    assert result["automatic_trading"] is False


def test_non_mapping_analysis_raises_type_error():
    with pytest.raises(TypeError):
        build_signal_evidence(None)

    with pytest.raises(TypeError):
        analyze_candidate_signal([])


def test_analyze_candidate_signal_uses_evidence_engine():
    analysis = make_scanner_analysis()

    result = analyze_candidate_signal(analysis)

    assert result["signal"] == "LONG"
    assert result["automatic_trading"] is False
    assert result["entry"] is None
    assert result["stop_loss"] is None
    assert result["probability_of_success"] is None


def test_custom_timeframes_are_respected():
    analysis = make_scanner_analysis()
    selected_timeframes = ("1h", "4h")

    evidence = build_signal_evidence(
        analysis,
        timeframes=selected_timeframes,
    )

    assert set(evidence["timeframes"]) == set(selected_timeframes)
    assert set(evidence["ichimoku"]) == set(selected_timeframes)
    assert set(evidence["market_structure"]) == set(selected_timeframes)
    assert set(evidence["ict"]) == set(selected_timeframes)


def test_fvg_quality_reaches_signal_engine_through_adapter():
    high_quality = make_scanner_analysis()
    low_quality = make_scanner_analysis()

    high_zone = make_ict_zone("FVG", 90.0)
    low_zone = make_ict_zone("FVG", 20.0)

    high_quality["ict_analysis"]["1h"]["fvg"]["fvgs"] = [
        high_zone
    ]
    low_quality["ict_analysis"]["1h"]["fvg"]["fvgs"] = [
        low_zone
    ]

    high_result = analyze_candidate_signal(high_quality)
    low_result = analyze_candidate_signal(low_quality)

    assert (
        high_result["component_scores"]["ict"]
        > low_result["component_scores"]["ict"]
    )


def test_order_block_quality_reaches_signal_engine_through_adapter():
    high_quality = make_scanner_analysis()
    low_quality = make_scanner_analysis()

    high_zone = make_ict_zone("ORDER_BLOCK", 90.0)
    low_zone = make_ict_zone("ORDER_BLOCK", 20.0)

    high_quality["ict_analysis"]["1h"]["order_blocks"][
        "order_blocks"
    ] = [high_zone]

    low_quality["ict_analysis"]["1h"]["order_blocks"][
        "order_blocks"
    ] = [low_zone]

    high_result = analyze_candidate_signal(high_quality)
    low_result = analyze_candidate_signal(low_quality)

    assert (
        high_result["component_scores"]["ict"]
        > low_result["component_scores"]["ict"]
    )


def test_invalidated_ict_zone_is_not_used_as_active_evidence():
    analysis = make_scanner_analysis()

    invalidated_zone = make_ict_zone(
        "FVG",
        quality_score=100.0,
        status="INVALIDATED",
    )

    analysis["ict_analysis"]["1h"]["fvg"]["fvgs"] = [
        invalidated_zone
    ]

    result = analyze_candidate_signal(analysis)

    assert result["timeframe_details"]["1h"][
        "relevant_ict_zones"
    ] == []

    assert result["component_scores"]["ict"] == 0.0
    assert result["automatic_trading"] is False
