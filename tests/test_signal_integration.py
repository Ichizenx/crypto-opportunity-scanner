
"""End-to-end tests for scanner-to-signal-engine integration.

Uses deterministic synthetic evidence only.
No exchange connections, network requests, or trade execution.
"""

from technical_analysis.signal_engine import DEFAULT_TIMEFRAMES
from discovery.market_scanner import attach_opportunity_scores


def make_scanner_analysis():
    """Build scanner-shaped analysis with aligned bullish evidence."""

    timeframe_results = {}
    market_structure = {}
    ict_analysis = {}

    for timeframe in DEFAULT_TIMEFRAMES:
        timeframe_results[timeframe] = {
            "status": "CALCULATED",
            "trend": "BULLISH",
            "score": 80,
            "confidence": 0.8,
            "price": 100,
            "indicators": {
                "ichimoku": {
                    "trend": "BULLISH",
                    "tenkan": 101,
                    "kijun": 100,
                    "senkou_a": 102,
                    "senkou_b": 99,
                }
            },
        }

        market_structure[timeframe] = {
            "status": "CALCULATED",
            "trend": "NEUTRAL",
            "structure_event": None,
            "liquidity_sweeps": [],
        }

        ict_analysis[timeframe] = {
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
        "technical_analysis": {
            "timeframes": timeframe_results,
        },
        "market_structure_analysis": market_structure,
        "ict_analysis": ict_analysis,
    }


def test_scanner_pipeline_generates_long_signal():
    """Scanner evidence must reach the real signal engine."""

    analysis = make_scanner_analysis()

    candidates = [
        {
            "exchange": "binance",
            "symbol": "BTC/USDT",
        }
    ]

    liquidity_results = [
        {
            "exchange": "binance",
            "symbol": "BTC/USDT",
            "liquidity_analysis": {
                "status": "INSUFFICIENT_DATA",
                "scoring_status": "INSUFFICIENT_DATA",
                "liquidity_score": None,
                "confidence": None,
                **analysis,
                "market_structure_errors": {},
                "ict_errors": {},
            },
        }
    ]

    result = attach_opportunity_scores(
        candidates,
        liquidity_results=liquidity_results,
    )

    assert len(result) == 1

    signal = result[0]["signal_analysis"]

    assert signal["signal"] == "LONG"
    assert signal["status"] == "DECISION_READY"
    assert "BULLISH_EVIDENCE_ALIGNMENT" in signal["reasons"]

    assert result[0]["technical_analysis"] == analysis["technical_analysis"]
    assert result[0]["market_structure_analysis"] == analysis[
        "market_structure_analysis"
    ]
    assert result[0]["ict_analysis"] == analysis["ict_analysis"]

    assert signal["automatic_trading"] is False
    assert signal["entry"] is None
    assert signal["stop_loss"] is None
    assert signal["targets"] == []
    assert signal["risk_reward"] is None
    assert signal["probability_of_success"] is None


def test_scanner_pipeline_returns_no_trade_without_evidence():
    """Missing scanner evidence must not produce a fabricated signal."""

    candidates = [
        {
            "exchange": "binance",
            "symbol": "BTC/USDT",
        }
    ]

    result = attach_opportunity_scores(candidates)

    signal = result[0]["signal_analysis"]

    assert signal["signal"] == "NO_TRADE"
    assert signal["automatic_trading"] is False
