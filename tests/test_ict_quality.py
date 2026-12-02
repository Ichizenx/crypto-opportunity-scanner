import pytest

from technical_analysis.ict import (
    detect_fvg,
    detect_order_blocks,
)


def make_candles(count=5):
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


def make_bullish_order_block():
    candles = make_candles(5)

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


def assert_quality_fields(item):
    assert "quality_score" in item
    assert "quality_coverage" in item
    assert "quality_components" in item

    assert 0.0 <= item["quality_score"] <= 100.0
    assert 0.0 <= item["quality_coverage"] <= 1.0

    assert isinstance(item["quality_components"], dict)


def test_fvg_has_quality_score():
    result = detect_fvg(
        make_bullish_fvg(),
        include_forming_candle=True,
    )

    assert result["fvg_count"] >= 1
    assert_quality_fields(result["fvgs"][0])


def test_order_block_has_quality_score():
    result = detect_order_blocks(
        make_bullish_order_block(),
        include_forming_candle=True,
    )

    assert result["order_block_count"] >= 1
    assert_quality_fields(result["order_blocks"][0])


def test_fvg_quality_score_is_finite():
    result = detect_fvg(
        make_bullish_fvg(),
        include_forming_candle=True,
    )

    score = result["fvgs"][0]["quality_score"]

    assert score == pytest.approx(score)
    assert score not in (float("inf"), float("-inf"))


def test_order_block_quality_score_is_finite():
    result = detect_order_blocks(
        make_bullish_order_block(),
        include_forming_candle=True,
    )

    score = result["order_blocks"][0]["quality_score"]

    assert score == pytest.approx(score)
    assert score not in (float("inf"), float("-inf"))


def test_invalidated_fvg_has_no_high_quality_score():
    candles = make_bullish_fvg()

    candles[-1].update({
        "open": 100.0,
        "high": 101.0,
        "low": 99.0,
        "close": 100.0,
    })

    result = detect_fvg(
        candles,
        include_forming_candle=True,
    )

    fvg = result["fvgs"][0]

    assert fvg["status"] == "INVALIDATED"
    assert_quality_fields(fvg)
    assert fvg["quality_score"] < 50.0


def test_invalidated_order_block_has_no_high_quality_score():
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
    assert_quality_fields(block)
    assert block["quality_score"] < 50.0


def test_quality_is_not_probability():
    result = detect_fvg(
        make_bullish_fvg(),
        include_forming_candle=True,
    )

    fvg = result["fvgs"][0]

    assert "probability" not in fvg
    assert "win_probability" not in fvg
    assert fvg["automatic_trading"] is False


def test_older_fvg_has_lower_freshness_score():
    fresh_candles = make_bullish_fvg()
    old_candles = make_bullish_fvg()

    old_candles.append({
        "timestamp": 5,
        "open": 112.0,
        "high": 115.0,
        "low": 111.0,
        "close": 113.0,
        "volume": 1000.0,
    })

    fresh_result = detect_fvg(
        fresh_candles,
        include_forming_candle=True,
    )

    old_result = detect_fvg(
        old_candles,
        include_forming_candle=True,
    )

    fresh_fvg = fresh_result["fvgs"][0]
    old_fvg = old_result["fvgs"][0]

    assert (
        fresh_fvg["quality_components"]["freshness"]
        >= old_fvg["quality_components"]["freshness"]
    ) 
def test_older_order_block_has_lower_freshness_score():
    fresh_candles = make_bullish_order_block()
    old_candles = make_bullish_order_block()

    old_candles.append({
        "timestamp": 5,
        "open": 107.0,
        "high": 110.0,
        "low": 106.0,
        "close": 109.0,
        "volume": 1000.0,
    })

    fresh_result = detect_order_blocks(
        fresh_candles,
        include_forming_candle=True,
    )

    old_result = detect_order_blocks(
        old_candles,
        include_forming_candle=True,
    )

    fresh_block = fresh_result["order_blocks"][0]
    old_block = old_result["order_blocks"][0]

    assert (
        fresh_block["quality_components"]["freshness"]
        >= old_block["quality_components"]["freshness"]
    )