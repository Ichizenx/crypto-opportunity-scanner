
import pytest

from technical_analysis.signal_engine import (
    DEFAULT_TIMEFRAMES,
    analyze_evidence,
)


def make_evidence():
    """Create deterministic synthetic evidence for unit tests."""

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
            "tenkan": 101,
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
        "level": 99,
    }

    return {
        "timeframes": timeframes,
        "ichimoku": ichimoku,
        "market_structure": market_structure,
        "ict": ict,
    }


def test_aligned_bullish_evidence_generates_long():
    result = analyze_evidence(make_evidence())

    assert result["signal"] == "LONG"
    assert result["status"] == "DECISION_READY"
    assert "BULLISH_EVIDENCE_ALIGNMENT" in result["reasons"]


def test_ranging_timeframe_blocks_signal():
    evidence = make_evidence()
    evidence["timeframes"]["1h"]["trend"] = "RANGING"

    result = analyze_evidence(evidence)

    assert result["signal"] == "NO_TRADE"
    assert "RANGING_MARKET_PRESENT" in result["reasons"]


def test_neutral_timeframe_does_not_block_signal():
    evidence = make_evidence()
    evidence["timeframes"]["1h"]["trend"] = "NEUTRAL"

    result = analyze_evidence(evidence)

    assert result["signal"] == "LONG"
    assert "BULLISH_EVIDENCE_ALIGNMENT" in result["reasons"]


def test_insufficient_valid_timeframes_blocks_signal():
    evidence = make_evidence()

    evidence["timeframes"]["15m"]["status"] = "ERROR"
    evidence["timeframes"]["1h"]["status"] = "ERROR"

    result = analyze_evidence(evidence)

    assert result["signal"] == "NO_TRADE"
    assert "INSUFFICIENT_VALID_TIMEFRAMES" in result["reasons"]


def test_conflicting_market_structure_blocks_signal():
    evidence = make_evidence()

    evidence["market_structure"]["1h"]["structure_event"] = {
        "type": "CHOCH",
        "direction": "BEARISH",
        "level": 101,
    }

    result = analyze_evidence(evidence)

    assert result["signal"] == "NO_TRADE"
    assert "CONFLICTING_EVIDENCE" in result["reasons"]
    assert "1h" in result["conflicting_timeframes"]


def test_active_bullish_fvg_can_confirm_structure():
    evidence = make_evidence()

    evidence["market_structure"]["1h"]["structure_event"] = None
    evidence["market_structure"]["1h"]["trend"] = "NEUTRAL"

    evidence["ict"]["1h"]["fvg"]["fvgs"] = [
        {
            "type": "FVG",
            "direction": "BULLISH",
            "status": "ACTIVE",
            "lower": 99,
            "upper": 101,
        }
    ]

    result = analyze_evidence(evidence)

    assert result["signal"] == "LONG"
    assert result["evidence_totals"]["structural_bullish_timeframes"] >= 1


def test_inactive_fvg_does_not_confirm_signal():
    evidence = make_evidence()

    evidence["market_structure"]["1h"]["structure_event"] = None
    evidence["market_structure"]["1h"]["trend"] = "NEUTRAL"

    evidence["ict"]["1h"]["fvg"]["fvgs"] = [
        {
            "type": "FVG",
            "direction": "BULLISH",
            "status": "FILLED",
            "lower": 99,
            "upper": 101,
        }
    ]

    result = analyze_evidence(evidence)

    assert result["signal"] == "NO_TRADE"
    assert "INSUFFICIENT_DIRECTIONAL_CONFLUENCE" in result["reasons"]


def test_opposing_active_ict_zones_create_conflict():
    evidence = make_evidence()

    evidence["ict"]["1h"]["fvg"]["fvgs"] = [
        {
            "type": "FVG",
            "direction": "BULLISH",
            "status": "ACTIVE",
            "lower": 99,
            "upper": 101,
        },
        {
            "type": "FVG",
            "direction": "BEARISH",
            "status": "ACTIVE",
            "lower": 98,
            "upper": 102,
        },
    ]

    result = analyze_evidence(evidence)

    assert result["signal"] == "NO_TRADE"
    assert "CONFLICTING_EVIDENCE" in result["reasons"]


def test_active_bullish_order_block_can_confirm_signal():
    evidence = make_evidence()

    evidence["market_structure"]["1h"]["structure_event"] = None
    evidence["market_structure"]["1h"]["trend"] = "NEUTRAL"

    evidence["ict"]["1h"]["order_blocks"]["order_blocks"] = [
        {
            "type": "ORDER_BLOCK",
            "direction": "BULLISH",
            "status": "ACTIVE",
            "lower": 99,
            "upper": 101,
        }
    ]

    result = analyze_evidence(evidence)

    assert result["signal"] == "LONG"


def test_signal_never_invents_entry_or_probability():
    result = analyze_evidence(make_evidence())

    assert result["entry"] is None
    assert result["stop_loss"] is None
    assert result["targets"] == []
    assert result["risk_reward"] is None
    assert result["probability_of_success"] is None
    assert result["automatic_trading"] is False


def test_invalid_evidence_type_raises_type_error():
    with pytest.raises(TypeError):
        analyze_evidence([])


def test_invalid_timeframe_configuration_raises_value_error():
    with pytest.raises(ValueError):
        analyze_evidence(
            make_evidence(),
            timeframes=("15m", "1h", "1h"),
        )


def test_conflicting_ichimoku_and_mtf_blocks_signal():
    evidence = make_evidence()

    evidence["ichimoku"]["1h"]["trend"] = "BEARISH"

    result = analyze_evidence(evidence)

    assert result["signal"] == "NO_TRADE"
    assert "CONFLICTING_EVIDENCE" in result["reasons"]
    assert "1h" in result["conflicting_timeframes"]
