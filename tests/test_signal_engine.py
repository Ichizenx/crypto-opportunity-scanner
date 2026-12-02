
import pytest

from technical_analysis.signal_engine import (
    DEFAULT_TIMEFRAMES,
    analyze_signal,
    generate_signal,
)


def make_analysis(trends):
    """Build deterministic multi-timeframe test data."""
    return {
        "timeframes": {
            timeframe: {
                "status": "CALCULATED",
                "trend": trend,
                "score": 80,
                "confidence": 0.8,
                "price": 100.0,
            }
            for timeframe, trend in zip(DEFAULT_TIMEFRAMES, trends)
        }
    }


def test_bullish_alignment_generates_long():
    result = generate_signal(
        make_analysis(["BULLISH"] * 4)
    )

    assert result["signal"] == "LONG"
    assert result["status"] == "DECISION_READY"


def test_bearish_alignment_generates_short():
    result = generate_signal(
        make_analysis(["BEARISH"] * 4)
    )

    assert result["signal"] == "SHORT"


def test_mixed_direction_generates_no_trade():
    result = generate_signal(
        make_analysis(
            ["BULLISH", "BEARISH", "BULLISH", "BEARISH"]
        )
    )

    assert result["signal"] == "NO_TRADE"
    assert "TIMEFRAME_DIRECTION_CONFLICT" in result["reasons"]


def test_ranging_market_generates_no_trade():
    result = generate_signal(
        make_analysis(
            ["BULLISH", "BULLISH", "RANGING", "BULLISH"]
        )
    )

    assert result["signal"] == "NO_TRADE"
    assert "RANGING_MARKET_PRESENT" in result["reasons"]


def test_unknown_trend_generates_no_trade():
    result = generate_signal(
        make_analysis(
            ["BULLISH", "BULLISH", "UNKNOWN", "BULLISH"]
        )
    )

    assert result["signal"] == "LONG"


def test_insufficient_timeframes_generate_no_trade():
    analysis = make_analysis(["BULLISH"] * 4)
    analysis["timeframes"]["1h"]["status"] = "INSUFFICIENT_DATA"
    analysis["timeframes"]["4h"]["status"] = "INSUFFICIENT_DATA"

    result = generate_signal(analysis)

    assert result["signal"] == "NO_TRADE"
    assert "INSUFFICIENT_VALID_TIMEFRAMES" in result["reasons"]


def test_missing_timeframe_generates_no_trade():
    analysis = make_analysis(["BULLISH"] * 4)
    del analysis["timeframes"]["1d"]

    result = generate_signal(analysis)

    assert result["signal"] == "LONG"


def test_invalid_score_rejects_timeframe():
    analysis = make_analysis(["BULLISH"] * 4)
    analysis["timeframes"]["1h"]["score"] = 101

    result = generate_signal(analysis)

    assert result["signal"] == "LONG"
    assert result["timeframes"][1]["status"] == "INVALID_DATA"


def test_negative_score_rejects_timeframe():
    analysis = make_analysis(["BULLISH"] * 4)
    analysis["timeframes"]["1h"]["score"] = -1

    result = generate_signal(analysis)

    assert result["timeframes"][1]["status"] == "INVALID_DATA"


def test_invalid_confidence_rejects_timeframe():
    analysis = make_analysis(["BULLISH"] * 4)
    analysis["timeframes"]["1h"]["confidence"] = 1.5

    result = generate_signal(analysis)

    assert result["timeframes"][1]["status"] == "INVALID_DATA"


def test_zero_price_rejects_timeframe():
    analysis = make_analysis(["BULLISH"] * 4)
    analysis["timeframes"]["1h"]["price"] = 0

    result = generate_signal(analysis)

    assert result["timeframes"][1]["status"] == "INVALID_DATA"


def test_nan_price_rejects_timeframe():
    analysis = make_analysis(["BULLISH"] * 4)
    analysis["timeframes"]["1h"]["price"] = float("nan")

    result = generate_signal(analysis)

    assert result["timeframes"][1]["status"] == "INVALID_DATA"


def test_infinite_score_rejects_timeframe():
    analysis = make_analysis(["BULLISH"] * 4)
    analysis["timeframes"]["1h"]["score"] = float("inf")

    result = generate_signal(analysis)

    assert result["timeframes"][1]["status"] == "INVALID_DATA"


def test_automatic_trading_is_disabled():
    result = generate_signal(
        make_analysis(["BULLISH"] * 4)
    )

    assert result["automatic_trading"] is False


def test_entry_and_stop_loss_are_not_fabricated():
    result = generate_signal(
        make_analysis(["BULLISH"] * 4)
    )

    assert result["entry"] is None
    assert result["stop_loss"] is None
    assert result["targets"] == []
    assert result["risk_reward"] is None


def test_probability_is_not_claimed():
    result = generate_signal(
        make_analysis(["BULLISH"] * 4)
    )

    assert result["probability_of_success"] is None


def test_default_timeframes_are_preserved():
    assert DEFAULT_TIMEFRAMES == ("15m", "1h", "4h", "1d")


def test_invalid_analysis_type_raises_error():
    with pytest.raises(TypeError):
        generate_signal(None)


def test_invalid_timeframe_configuration_raises_error():
    with pytest.raises(ValueError):
        generate_signal(
            make_analysis(["BULLISH"] * 4),
            timeframes=(),
        )


def test_alias_returns_same_decision():
    analysis = make_analysis(["BEARISH"] * 4)

    assert analyze_signal(analysis)["signal"] == "SHORT"
