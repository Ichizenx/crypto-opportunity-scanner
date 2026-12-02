
import pytest

from technical_analysis import market_structure


def make_candles(count=30):
    return [
        {
            "timestamp": index,
            "open": 100.0,
            "high": 105.0,
            "low": 95.0,
            "close": 100.0,
            "volume": 1000.0,
        }
        for index in range(count)
    ]


def fake_swings_bullish(candles, left=3, right=3):
    return (
        [
            {"index": 10, "price": 105.0, "timestamp": 10},
            {"index": 15, "price": 110.0, "timestamp": 15},
        ],
        [
            {"index": 11, "price": 85.0, "timestamp": 11},
            {"index": 16, "price": 90.0, "timestamp": 16},
        ],
    )


def fake_swings_bearish(candles, left=3, right=3):
    return (
        [
            {"index": 10, "price": 110.0, "timestamp": 10},
            {"index": 15, "price": 105.0, "timestamp": 15},
        ],
        [
            {"index": 11, "price": 90.0, "timestamp": 11},
            {"index": 16, "price": 85.0, "timestamp": 16},
        ],
    )


def test_find_swings_returns_two_lists():
    highs, lows = market_structure._find_swings(make_candles())
    assert isinstance(highs, list)
    assert isinstance(lows, list)


def test_find_swings_empty_when_not_enough_candles():
    highs, lows = market_structure._find_swings(make_candles(5))
    assert highs == []
    assert lows == []


def test_determine_trend_bullish():
    highs = [{"price": 110}, {"price": 120}]
    lows = [{"price": 90}, {"price": 100}]
    assert market_structure._determine_trend(highs, lows) == "BULLISH"


def test_determine_trend_bearish():
    highs = [{"price": 120}, {"price": 110}]
    lows = [{"price": 100}, {"price": 90}]
    assert market_structure._determine_trend(highs, lows) == "BEARISH"


def test_determine_trend_ranging():
    highs = [{"price": 110}, {"price": 115}]
    lows = [{"price": 90}, {"price": 85}]
    assert market_structure._determine_trend(highs, lows) == "RANGING"


def test_determine_trend_unknown_with_insufficient_swings():
    assert market_structure._determine_trend([], []) == "UNKNOWN"


def test_analyze_market_structure_insufficient_data():
    result = market_structure.analyze_market_structure(make_candles(10))
    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["automatic_trading"] is False


@pytest.mark.parametrize(
    "left,right",
    [
        (0, 3),
        (3, 0),
        (-1, 3),
        (3, -1),
        (True, 3),
        (3, False),
        (1.5, 3),
        (3, 1.5),
    ],
)
def test_invalid_swing_periods_raise_value_error(left, right):
    with pytest.raises(ValueError):
        market_structure.analyze_market_structure(
            make_candles(),
            swing_left=left,
            swing_right=right,
        )


def test_bullish_bos_detection(monkeypatch):
    candles = make_candles()
    candles[-2]["high"] = 110.0
    candles[-2]["close"] = 109.0

    candles[-1].update({
        "open": 109.0,
        "high": 112.0,
        "low": 108.0,
        "close": 111.0,
    })

    monkeypatch.setattr(
        market_structure, "_find_swings", fake_swings_bullish
    )

    result = market_structure.analyze_market_structure(candles)

    assert result["status"] == "CALCULATED"
    assert result["trend"] == "BULLISH"
    assert result["structure_event"]["type"] == "BOS"
    assert result["structure_event"]["direction"] == "BULLISH"
    assert result["structure_event"]["level"] == 110.0


def test_bullish_choch_detection(monkeypatch):
    candles = make_candles()
    candles[-2]["close"] = 104.0

    candles[-1].update({
        "open": 104.0,
        "high": 107.0,
        "low": 103.0,
        "close": 106.0,
    })

    monkeypatch.setattr(
        market_structure, "_find_swings", fake_swings_bearish
    )

    result = market_structure.analyze_market_structure(candles)

    assert result["trend"] == "BEARISH"
    assert result["structure_event"]["type"] == "CHOCH"
    assert result["structure_event"]["direction"] == "BULLISH"


def test_bearish_bos_detection(monkeypatch):
    candles = make_candles()
    candles[-2].update({
        "open": 86.0,
        "high": 105.0,
        "low": 85.0,
        "close": 86.0,
    })

    candles[-1].update({
        "open": 86.0,
        "high": 87.0,
        "low": 83.0,
        "close": 84.0,
    })

    monkeypatch.setattr(
        market_structure, "_find_swings", fake_swings_bearish
    )

    result = market_structure.analyze_market_structure(candles)

    assert result["trend"] == "BEARISH"
    assert result["structure_event"]["type"] == "BOS"
    assert result["structure_event"]["direction"] == "BEARISH"
    assert result["structure_event"]["level"] == 85.0


def test_bearish_choch_detection(monkeypatch):
    candles = make_candles()
    candles[-2].update({
        "open": 100.0,
        "high": 112.0,
        "low": 95.0,
        "close": 111.0,
    })

    candles[-1].update({
        "open": 111.0,
        "high": 112.0,
        "low": 88.0,
        "close": 89.0,
    })

    monkeypatch.setattr(
        market_structure, "_find_swings", fake_swings_bullish
    )

    result = market_structure.analyze_market_structure(candles)

    assert result["trend"] == "BULLISH"
    assert result["structure_event"]["type"] == "CHOCH"
    assert result["structure_event"]["direction"] == "BEARISH"


def test_bearish_liquidity_sweep_detection(monkeypatch):
    candles = make_candles()
    candles[-1].update({
        "high": 112.0,
        "low": 98.0,
        "close": 109.0,
    })

    monkeypatch.setattr(
        market_structure, "_find_swings", fake_swings_bullish
    )

    result = market_structure.analyze_market_structure(candles)

    assert len(result["liquidity_sweeps"]) == 1
    assert result["liquidity_sweeps"][0]["type"] == "BEARISH_SWEEP"
    assert result["liquidity_sweeps"][0]["level"] == 110.0


def test_bullish_liquidity_sweep_detection(monkeypatch):
    candles = make_candles()
    candles[-1].update({
        "high": 102.0,
        "low": 88.0,
        "close": 92.0,
    })

    monkeypatch.setattr(
        market_structure, "_find_swings", fake_swings_bullish
    )

    result = market_structure.analyze_market_structure(candles)

    assert len(result["liquidity_sweeps"]) == 1
    assert result["liquidity_sweeps"][0]["type"] == "BULLISH_SWEEP"
    assert result["liquidity_sweeps"][0]["level"] == 90.0


def test_no_event_when_price_does_not_break_structure(monkeypatch):
    candles = make_candles()

    monkeypatch.setattr(
        market_structure, "_find_swings", fake_swings_bullish
    )

    result = market_structure.analyze_market_structure(candles)

    assert result["structure_event"] is None
    assert result["liquidity_sweeps"] == []


def test_analysis_confidence_is_marked_as_heuristic(monkeypatch):
    candles = make_candles()

    monkeypatch.setattr(
        market_structure, "_find_swings", fake_swings_bullish
    )

    result = market_structure.analyze_market_structure(candles)

    assert 0.0 <= result["confidence"] <= 1.0
    assert result["confidence_type"] == "HEURISTIC_NOT_CALIBRATED"


def test_analysis_never_enables_automatic_trading(monkeypatch):
    candles = make_candles()

    monkeypatch.setattr(
        market_structure, "_find_swings", fake_swings_bullish
    )

    result = market_structure.analyze_market_structure(candles)

    assert result["automatic_trading"] is False
