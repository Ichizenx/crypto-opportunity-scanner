
import pytest

from technical_analysis.ict import (
    analyze_fvg,
    detect_fvg,
    analyze_order_blocks,
    detect_order_blocks,
)


def make_candles(count=5):
    """Create valid neutral OHLCV candles."""
    return [
        {
            "timestamp": index,
            "open": 100.0,
            "high": 102.0,
            "low": 98.0,
            "close": 100.0,
            "volume": 1000.0,
        }
        for index in range(count)
    ]


def make_bullish_fvg():
    candles = make_candles(5)

    candles[0].update({
        "open": 100.0,
        "high": 102.0,
        "low": 99.0,
        "close": 101.0,
    })

    candles[1].update({
        "open": 103.0,
        "high": 108.0,
        "low": 102.0,
        "close": 107.0,
    })

    candles[2].update({
        "open": 108.0,
        "high": 112.0,
        "low": 105.0,
        "close": 110.0,
    })

    candles[3].update({
        "open": 110.0,
        "high": 113.0,
        "low": 108.0,
        "close": 111.0,
    })

    candles[4].update({
        "open": 111.0,
        "high": 114.0,
        "low": 109.0,
        "close": 112.0,
    })

    return candles


def make_bearish_fvg():
    candles = make_candles(5)

    candles[0].update({
        "open": 110.0,
        "high": 112.0,
        "low": 108.0,
        "close": 109.0,
    })

    candles[1].update({
        "open": 107.0,
        "high": 108.0,
        "low": 102.0,
        "close": 103.0,
    })

    candles[2].update({
        "open": 103.0,
        "high": 105.0,
        "low": 98.0,
        "close": 100.0,
    })

    candles[3].update({
        "open": 100.0,
        "high": 103.0,
        "low": 97.0,
        "close": 99.0,
    })

    candles[4].update({
        "open": 99.0,
        "high": 102.0,
        "low": 96.0,
        "close": 98.0,
    })

    return candles


def make_bullish_order_block():
    candles = make_candles(5)

    candles[0].update({
        "open": 100.0,
        "high": 102.0,
        "low": 98.0,
        "close": 100.0,
    })

    # Last bearish candle before bullish displacement.
    candles[1].update({
        "open": 101.0,
        "high": 102.0,
        "low": 98.0,
        "close": 99.0,
    })

    candles[2].update({
        "open": 100.0,
        "high": 103.0,
        "low": 99.0,
        "close": 100.0,
    })

    # Bullish displacement closes above previous highs.
    candles[3].update({
        "open": 100.0,
        "high": 107.0,
        "low": 100.0,
        "close": 106.0,
    })

    candles[4].update({
        "open": 106.0,
        "high": 108.0,
        "low": 104.0,
        "close": 107.0,
    })

    return candles


def make_bearish_order_block():
    candles = make_candles(5)

    candles[0].update({
        "open": 100.0,
        "high": 102.0,
        "low": 98.0,
        "close": 100.0,
    })

    # Last bullish candle before bearish displacement.
    candles[1].update({
        "open": 99.0,
        "high": 102.0,
        "low": 98.0,
        "close": 101.0,
    })

    candles[2].update({
        "open": 100.0,
        "high": 101.0,
        "low": 97.0,
        "close": 100.0,
    })

    # Bearish displacement closes below previous lows.
    candles[3].update({
        "open": 100.0,
        "high": 100.0,
        "low": 93.0,
        "close": 94.0,
    })

    candles[4].update({
        "open": 94.0,
        "high": 96.0,
        "low": 92.0,
        "close": 93.0,
    })

    return candles


# ---------------------------------------------------------
# FVG TESTS
# ---------------------------------------------------------


def test_detect_bullish_fvg():
    result = detect_fvg(
        make_bullish_fvg(),
        include_forming_candle=True,
    )

    assert result["status"] == "CALCULATED"
    assert result["fvg_count"] >= 1

    fvg = result["fvgs"][0]

    assert fvg["direction"] == "BULLISH"
    assert fvg["type"] == "FVG"
    assert fvg["lower"] == 102.0
    assert fvg["upper"] == 105.0
    assert fvg["status"] == "ACTIVE"


def test_detect_bearish_fvg():
    result = detect_fvg(
        make_bearish_fvg(),
        include_forming_candle=True,
    )

    assert result["status"] == "CALCULATED"
    assert result["fvg_count"] >= 1

    fvg = result["fvgs"][0]

    assert fvg["direction"] == "BEARISH"
    assert fvg["lower"] == 105.0
    assert fvg["upper"] == 108.0
    assert fvg["status"] == "ACTIVE"


def test_bullish_fvg_fill_percentage():
    candles = make_bullish_fvg()

    candles[-1].update({
        "open": 104.0,
        "high": 105.0,
        "low": 103.5,
        "close": 104.0,
    })

    result = detect_fvg(
        candles,
        include_forming_candle=True,
    )

    assert result["fvgs"][0]["fill_percent"] == pytest.approx(50.0)


def test_bearish_fvg_fill_percentage():
    candles = make_bearish_fvg()

    candles[-1].update({
        "open": 106.0,
        "high": 106.5,
        "low": 105.0,
        "close": 106.0,
    })

    result = detect_fvg(
        candles,
        include_forming_candle=True,
    )

    assert result["fvgs"][0]["fill_percent"] == pytest.approx(50.0)


def test_fully_filled_bullish_fvg():
    candles = make_bullish_fvg()

    candles[-1].update({
        "open": 103.0,
        "high": 104.0,
        "low": 101.0,
        "close": 102.5,
    })

    result = detect_fvg(
        candles,
        include_forming_candle=True,
    )

    fvg = result["fvgs"][0]

    assert fvg["status"] == "FILLED"
    assert fvg["fill_percent"] == 100.0


def test_fully_filled_bearish_fvg():
    candles = make_bearish_fvg()

    candles[-1].update({
        "open": 107.5,
        "high": 109.0,
        "low": 106.5,
        "close": 107.5,
    })

    result = detect_fvg(
        candles,
        include_forming_candle=True,
    )

    fvg = result["fvgs"][0]

    assert fvg["status"] == "FILLED"
    assert fvg["fill_percent"] == 100.0


def test_invalidated_bullish_fvg():
    candles = make_bullish_fvg()

    candles[-1].update({
        "open": 103.0,
        "high": 104.0,
        "low": 100.0,
        "close": 101.0,
    })

    result = detect_fvg(
        candles,
        include_forming_candle=True,
    )

    assert result["fvgs"][0]["status"] == "INVALIDATED"


def test_invalidated_bearish_fvg():
    candles = make_bearish_fvg()

    candles[-1].update({
        "open": 108.5,
        "high": 110.0,
        "low": 107.0,
        "close": 109.0,
    })

    result = detect_fvg(
        candles,
        include_forming_candle=True,
    )

    assert result["fvgs"][0]["status"] == "INVALIDATED"


def test_minimum_gap_percent_filters_small_gaps():
    result = detect_fvg(
        make_bullish_fvg(),
        include_forming_candle=True,
        min_gap_percent=10.0,
    )

    assert result["status"] == "CALCULATED"
    assert result["fvg_count"] == 0


def test_default_excludes_last_forming_candle():
    result = detect_fvg(make_bullish_fvg())

    assert result["candle_count"] == 4


def test_include_forming_candle():
    result = detect_fvg(
        make_bullish_fvg(),
        include_forming_candle=True,
    )

    assert result["candle_count"] == 5


def test_insufficient_data():
    result = detect_fvg(
        make_candles(2),
        include_forming_candle=True,
    )

    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["fvg_count"] == 0


@pytest.mark.parametrize(
    "min_gap",
    [-1, float("nan"), float("inf"), None, "invalid"],
)
def test_invalid_minimum_gap(min_gap):
    result = detect_fvg(
        make_bullish_fvg(),
        include_forming_candle=True,
        min_gap_percent=min_gap,
    )

    assert result["status"] == "INVALID_INPUT"
    assert result["fvg_count"] == 0


def test_invalid_forming_candle_argument():
    result = detect_fvg(
        make_bullish_fvg(),
        include_forming_candle=1,
    )

    assert result["status"] == "INVALID_INPUT"


def test_analyze_fvg_is_public_entry_point():
    result = analyze_fvg(
        make_bullish_fvg(),
        include_forming_candle=True,
    )

    assert result["status"] == "CALCULATED"
    assert result["fvg_count"] >= 1


def test_fvg_automatic_trading_is_disabled():
    result = detect_fvg(
        make_bullish_fvg(),
        include_forming_candle=True,
    )

    assert result["automatic_trading"] is False

    for fvg in result["fvgs"]:
        assert fvg["automatic_trading"] is False


# ---------------------------------------------------------
# ORDER BLOCK TESTS
# ---------------------------------------------------------


def test_detect_bullish_order_block():
    result = detect_order_blocks(
        make_bullish_order_block(),
        include_forming_candle=True,
    )

    assert result["status"] == "CALCULATED"
    assert result["order_block_count"] >= 1

    block = result["order_blocks"][0]

    assert block["type"] == "ORDER_BLOCK"
    assert block["direction"] == "BULLISH"
    assert block["lower"] == 98.0
    assert block["upper"] == 101.0
    assert block["formation_index"] == 1
    assert block["status"] == "ACTIVE"


def test_detect_bearish_order_block():
    result = detect_order_blocks(
        make_bearish_order_block(),
        include_forming_candle=True,
    )

    assert result["status"] == "CALCULATED"
    assert result["order_block_count"] >= 1

    block = result["order_blocks"][0]

    assert block["type"] == "ORDER_BLOCK"
    assert block["direction"] == "BEARISH"
    assert block["lower"] == 99.0
    assert block["upper"] == 102.0
    assert block["formation_index"] == 1
    assert block["status"] == "ACTIVE"


def test_bullish_order_block_is_mitigated():
    candles = make_bullish_order_block()

    candles[-1].update({
        "open": 101.0,
        "high": 102.0,
        "low": 100.0,
        "close": 101.0,
    })

    result = detect_order_blocks(
        candles,
        include_forming_candle=True,
    )

    block = result["order_blocks"][0]

    assert block["status"] == "MITIGATED"


def test_bearish_order_block_is_mitigated():
    candles = make_bearish_order_block()

    candles[-1].update({
        "open": 99.0,
        "high": 100.0,
        "low": 98.0,
        "close": 99.0,
    })

    result = detect_order_blocks(
        candles,
        include_forming_candle=True,
    )

    block = result["order_blocks"][0]

    assert block["status"] == "MITIGATED"


def test_bullish_order_block_is_invalidated():
    candles = make_bullish_order_block()

    candles[-1].update({
        "open": 97.0,
        "high": 98.0,
        "low": 96.0,
        "close": 97.0,
    })

    result = detect_order_blocks(
        candles,
        include_forming_candle=True,
    )

    block = result["order_blocks"][0]

    assert block["status"] == "INVALIDATED"


def test_bearish_order_block_is_invalidated():
    candles = make_bearish_order_block()

    candles[-1].update({
        "open": 103.0,
        "high": 104.0,
        "low": 102.0,
        "close": 103.0,
    })

    result = detect_order_blocks(
        candles,
        include_forming_candle=True,
    )

    block = result["order_blocks"][0]

    assert block["status"] == "INVALIDATED"


def test_order_block_default_excludes_forming_candle():
    result = detect_order_blocks(make_bullish_order_block())

    assert result["candle_count"] == 4


def test_order_block_include_forming_candle():
    result = detect_order_blocks(
        make_bullish_order_block(),
        include_forming_candle=True,
    )

    assert result["candle_count"] == 5


def test_order_block_insufficient_data():
    result = detect_order_blocks(
        make_candles(2),
        include_forming_candle=True,
    )

    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["order_block_count"] == 0


@pytest.mark.parametrize(
    "lookback",
    [0, 1, -1, None, "invalid"],
)
def test_invalid_order_block_lookback(lookback):
    result = detect_order_blocks(
        make_bullish_order_block(),
        include_forming_candle=True,
        lookback=lookback,
    )

    assert result["status"] == "INVALID_INPUT"
    assert result["order_block_count"] == 0


@pytest.mark.parametrize(
    "minimum",
    [-1, float("nan"), float("inf"), None, "invalid"],
)
def test_invalid_order_block_displacement(minimum):
    result = detect_order_blocks(
        make_bullish_order_block(),
        include_forming_candle=True,
        min_displacement_percent=minimum,
    )

    assert result["status"] == "INVALID_INPUT"
    assert result["order_block_count"] == 0


def test_invalid_order_block_forming_argument():
    result = detect_order_blocks(
        make_bullish_order_block(),
        include_forming_candle=1,
    )

    assert result["status"] == "INVALID_INPUT"


def test_analyze_order_blocks_is_public_entry_point():
    result = analyze_order_blocks(
        make_bullish_order_block(),
        include_forming_candle=True,
    )

    assert result["status"] == "CALCULATED"
    assert result["order_block_count"] >= 1


def test_order_block_automatic_trading_is_disabled():
    result = detect_order_blocks(
        make_bullish_order_block(),
        include_forming_candle=True,
    )

    assert result["automatic_trading"] is False

    for block in result["order_blocks"]:
        assert block["automatic_trading"] is False
