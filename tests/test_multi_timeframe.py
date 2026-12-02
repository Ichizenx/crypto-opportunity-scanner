
import pytest

from technical_analysis.multi_timeframe import (
    _ema,
    _ichimoku,
    _normalize_candles,
    _rsi,
    analyze_timeframe,
    analyze_multiple_timeframes,
)


def make_candles(count=100, trend="up"):
    candles = []

    for index in range(count):
        if trend == "up":
            close = 100 + index
        elif trend == "down":
            close = 200 - index
        else:
            close = 100

        candles.append([
            index * 60000,
            close - 0.5,
            close + 1,
            close - 1,
            close,
            1000,
        ])

    return candles


def test_normalize_ccxt_candles():
    result = _normalize_candles(make_candles(3))

    assert len(result) == 3
    assert result[0]["close"] == 100


def test_normalize_rejects_invalid_candles():
    candles = [
        [1, 100, 101, 99, 100, 10],
        [2, 100, 99, 101, 100, 10],
        [3, "invalid", 101, 99, 100, 10],
    ]

    result = _normalize_candles(candles)

    assert len(result) == 1


def test_ema_calculation():
    result = _ema([1, 2, 3, 4, 5], 3)

    assert result is not None
    assert result == pytest.approx(4)


def test_ema_insufficient_data():
    assert _ema([1, 2], 3) is None


def test_rsi_uptrend():
    values = list(range(1, 31))

    result = _rsi(values)

    assert result == pytest.approx(100)


def test_rsi_downtrend():
    values = list(range(30, 0, -1))

    result = _rsi(values)

    assert result == pytest.approx(0)


def test_rsi_insufficient_data():
    assert _rsi([1, 2, 3], 14) is None


def test_ichimoku_insufficient_data():
    result = _ichimoku(
        _normalize_candles(make_candles(30))
    )

    assert result["trend"] == "INSUFFICIENT_DATA"


def test_ichimoku_uptrend():
    result = _ichimoku(
        _normalize_candles(make_candles(100, "up"))
    )

    assert result["trend"] == "BULLISH"


def test_analyze_timeframe_insufficient_data():
    result = analyze_timeframe(make_candles(30))

    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["score"] is None


def test_analyze_timeframe_uptrend():
    result = analyze_timeframe(make_candles(100, "up"))

    assert result["status"] == "CALCULATED"
    assert result["trend"] == "BULLISH"
    assert result["score"] > 50
    assert result["automatic_trading"] is False


def test_analyze_timeframe_downtrend():
    result = analyze_timeframe(make_candles(100, "down"))

    assert result["status"] == "CALCULATED"
    assert result["trend"] == "BEARISH"
    assert result["score"] < 50


def test_analyze_multiple_timeframes():
    market_data = {
        "15m": make_candles(100, "up"),
        "1h": make_candles(100, "up"),
        "4h": make_candles(100, "down"),
        "1d": make_candles(100, "up"),
    }

    result = analyze_multiple_timeframes(market_data)

    assert result["overall"]["status"] == "CALCULATED"
    assert result["timeframes"]["15m"]["status"] == "CALCULATED"
    assert result["timeframes"]["1h"]["status"] == "CALCULATED"
    assert result["timeframes"]["4h"]["status"] == "CALCULATED"
    assert result["timeframes"]["1d"]["status"] == "CALCULATED"
    assert result["automatic_trading"] is False


def test_analyze_multiple_timeframes_without_data():
    result = analyze_multiple_timeframes({})

    assert result["overall"]["status"] == "INSUFFICIENT_DATA"
    assert result["overall"]["score"] is None


def test_market_data_must_be_dictionary():
    with pytest.raises(TypeError):
        analyze_multiple_timeframes([])


def test_custom_timeframes():
    result = analyze_multiple_timeframes(
        {"1h": make_candles(100, "up")},
        timeframes=("1h",),
    )

    assert list(result["timeframes"]) == ["1h"]
    assert result["overall"]["trend"] == "BULLISH"
