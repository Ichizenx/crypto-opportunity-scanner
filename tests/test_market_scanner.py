
import pytest

from discovery import market_scanner

from discovery.market_scanner import (
    _chunks,
    _safe_float,
    scan_exchange,
    scan_selected_exchanges,
    rank_scan_candidates,
    analyze_candidate_liquidity,
    analyze_top_candidate_liquidity,
    run_market_scan,
    attach_opportunity_scores,
    build_scoring_summary,
)


def test_chunks_splits_items():
    result = list(_chunks([1, 2, 3, 4, 5], 2))
    assert result == [[1, 2], [3, 4], [5]]


def test_safe_float_accepts_positive_number():
    assert _safe_float("12.5") == 12.5


def test_safe_float_rejects_invalid_values():
    assert _safe_float(None) is None
    assert _safe_float(0) is None
    assert _safe_float(-1) is None
    assert _safe_float("invalid") is None


def test_scan_exchange_rejects_non_spot():
    with pytest.raises(ValueError):
        scan_exchange("binance", market_type="futures")


def test_scan_exchange_returns_error_for_invalid_exchange():
    result = scan_exchange("invalid_exchange")

    assert result["exchange"] == "invalid_exchange"
    assert result["status"] == "ERROR"
    assert result["candidates"] == []
    assert result["errors"]


def test_rank_scan_candidates_empty_input():
    assert rank_scan_candidates([]) == []


def test_analyze_candidate_liquidity_rejects_missing_fields():
    result = analyze_candidate_liquidity({})

    assert result["status"] == "INVALID_CANDIDATE"


def test_analyze_top_candidate_liquidity_empty():
    assert analyze_top_candidate_liquidity([]) == []


def test_run_market_scan_has_expected_structure(monkeypatch):
    fake_scan = {
        "market_type": "spot",
        "selected_exchanges": ["binance"],
        "successful_exchanges": 1,
        "exchange_results": [],
        "status": "OK",
    }

    monkeypatch.setattr(
        "discovery.market_scanner.scan_selected_exchanges",
        lambda exchange_ids=None: fake_scan,
    )

    monkeypatch.setattr(
        "discovery.market_scanner.rank_scan_candidates",
        lambda results: [],
    )

    monkeypatch.setattr(
        "discovery.market_scanner.group_assets",
        lambda candidates: {},
    )

    monkeypatch.setattr(
        "discovery.market_scanner.summarize_asset_groups",
        lambda groups: {},
    )

    result = run_market_scan(analyze_liquidity=False)

    assert result["market_type"] == "spot"
    assert result["status"] == "OK"
    assert result["total_candidates"] == 0
    assert result["automatic_trading"] is False
    assert result["telegram_sent"] is False
    assert result["liquidity_results"] == []
    assert result["ranked_opportunities"] == []

    assert result["scoring_summary"] == {
        "total": 0,
        "calculated": 0,
        "not_calculated": 0,
        "insufficient_data": 0,
    }


def test_full_scan_pipeline_with_mock_market_data(monkeypatch):
    fake_scan = {
        "market_type": "spot",
        "selected_exchanges": ["binance"],
        "successful_exchanges": 1,
        "status": "OK",
        "exchange_results": [
            {
                "exchange": "binance",
                "market_type": "spot",
                "status": "OK",
                "tickers": {
                    "BTC/USDT": {
                        "last": 60000,
                        "quoteVolume": 100000,
                    },
                    "ETH/USDT": {
                        "last": 3000,
                        "quoteVolume": 2000000,
                    },
                    "ADA/USDC": {
                        "last": 0.5,
                        "quoteVolume": 1500000,
                    },
                },
                "market_metadata": {},
            }
        ],
    }

    monkeypatch.setattr(
        "discovery.market_scanner.scan_selected_exchanges",
        lambda exchange_ids=None: fake_scan,
    )

    result = run_market_scan(analyze_liquidity=False)

    assert result["status"] == "OK"
    assert result["successful_exchanges"] == 1
    assert result["total_candidates"] == 3

    candidates = result["candidates"]

    assert candidates[0]["symbol"] == "ETH/USDT"
    assert candidates[1]["symbol"] == "ADA/USDC"
    assert candidates[2]["symbol"] == "BTC/USDT"

    assert candidates[0]["quote_volume_usd"] == 2000000
    assert candidates[1]["quote_volume_usd"] == 1500000

    for candidate in candidates:
        assert candidate["scoring"]["status"] == "INSUFFICIENT_DATA"
        assert candidate["scoring"]["final_score"] is None

    assert result["scoring_summary"] == {
        "total": 3,
        "calculated": 0,
        "not_calculated": 0,
        "insufficient_data": 3,
    }

    assert result["ranked_opportunities"] == []
    assert result["automatic_trading"] is False
    assert result["telegram_sent"] is False


def test_attach_opportunity_scores_does_not_fake_scores():
    candidates = [
        {"exchange": "binance", "symbol": "BTC/USDT"},
        {"exchange": "binance", "symbol": "ETH/USDT"},
    ]

    result = attach_opportunity_scores(candidates)

    assert len(result) == 2

    for candidate in result:
        assert candidate["scoring"]["status"] == "INSUFFICIENT_DATA"
        assert candidate["scoring"]["final_score"] is None


def test_attach_opportunity_scores_does_not_modify_original():
    candidates = [
        {"exchange": "binance", "symbol": "BTC/USDT"},
    ]

    result = attach_opportunity_scores(candidates)

    assert "scoring" not in candidates[0]
    assert "scoring" in result[0]


def test_build_scoring_summary():
    candidates = [
        {"scoring": {"status": "CALCULATED"}},
        {"scoring": {"status": "INSUFFICIENT_DATA"}},
        {"scoring": {"status": "NOT_CALCULATED"}},
    ]

    result = build_scoring_summary(candidates)

    assert result == {
        "total": 3,
        "calculated": 1,
        "not_calculated": 1,
        "insufficient_data": 1,
    }


# ---------------------------------------------------------
# Market Structure integration tests
# ---------------------------------------------------------


def make_mock_candles(count=5):
    """Create valid dictionary-shaped OHLCV candles."""

    return [
        {
            "timestamp": index,
            "open": 100.0,
            "high": 105.0,
            "low": 95.0,
            "close": 101.0,
            "volume": 100.0 + index,
        }
        for index in range(count)
    ]


class FakeMarketDataClient:
    """Mock market client without external requests."""

    def __init__(self, fail_timeframes=None):
        self.fail_timeframes = set(fail_timeframes or [])
        self.calls = {}
        self.candles = make_mock_candles()

    def get_ohlcv(self, symbol, timeframe="1h", limit=None):
        self.calls[timeframe] = self.calls.get(timeframe, 0) + 1

        if timeframe in self.fail_timeframes:
            raise RuntimeError(
                f"Mock error for {timeframe}"
            )

        return self.candles

    def get_ticker(self, symbol):
        return {
            "bid": 99.9,
            "ask": 100.1,
        }

    def get_order_book(self, symbol, limit=20):
        return {
            "bids": [[99.9, 10.0]],
            "asks": [[100.1, 10.0]],
        }


def prepare_mock_analysis(monkeypatch, client):
    """Replace analysis functions with deterministic mock results."""

    structure_calls = []

    def fake_structure_analysis(candles):
        structure_calls.append(len(candles))

        return {
            "status": "CALCULATED",
            "trend": "BULLISH",
            "structure_event": None,
            "liquidity_sweeps": [],
            "confidence": 0.75,
            "confidence_type": "HEURISTIC_NOT_CALIBRATED",
            "automatic_trading": False,
        }

    def fake_multi_timeframe_analysis(market_data):
        return {
            "overall": {
                "status": "CALCULATED",
                "score": 70.0,
                "confidence": 0.70,
            },
            "timeframes": {},
        }

    monkeypatch.setattr(
        market_scanner,
        "analyze_market_structure",
        fake_structure_analysis,
    )

    monkeypatch.setattr(
        market_scanner,
        "analyze_multiple_timeframes",
        fake_multi_timeframe_analysis,
    )

    monkeypatch.setattr(
        market_scanner,
        "evaluate_volume",
        lambda *args, **kwargs: {
            "status": "PASS",
            "scoring_status": "INSUFFICIENT_DATA",
            "liquidity_score": None,
        },
    )

    return structure_calls


def test_market_structure_analyzes_all_four_timeframes(monkeypatch):
    client = FakeMarketDataClient()

    structure_calls = prepare_mock_analysis(
        monkeypatch,
        client,
    )

    candidate = {
        "exchange": "binance",
        "symbol": "BTC/USDT",
    }

    result = market_scanner._analyze_one_candidate(
        candidate,
        client,
    )

    expected_timeframes = {"15m", "1h", "4h", "1d"}

    assert set(result["market_structure_analysis"]) == expected_timeframes

    for timeframe in expected_timeframes:
        assert result["market_structure_analysis"][timeframe]["trend"] == "BULLISH"
        assert result["market_structure_analysis"][timeframe]["status"] == "CALCULATED"

    assert len(structure_calls) == 4


def test_market_structure_error_does_not_stop_other_timeframes(monkeypatch):
    client = FakeMarketDataClient(
        fail_timeframes={"15m"}
    )

    structure_calls = prepare_mock_analysis(
        monkeypatch,
        client,
    )

    candidate = {
        "exchange": "binance",
        "symbol": "BTC/USDT",
    }

    result = market_scanner._analyze_one_candidate(
        candidate,
        client,
    )

    assert result["market_structure_analysis"]["15m"] is None
    assert "15m" in result["market_structure_errors"]

    for timeframe in ("1h", "4h", "1d"):
        assert result["market_structure_analysis"][timeframe]["status"] == "CALCULATED"

    assert len(structure_calls) == 3


def test_market_structure_is_saved_in_candidate(monkeypatch):
    candidate = {
        "exchange": "binance",
        "symbol": "BTC/USDT",
    }

    fake_analysis = {
        "status": "INSUFFICIENT_DATA",
        "liquidity_score": None,
        "scoring_status": "INSUFFICIENT_DATA",
        "technical_analysis": None,
        "market_structure_analysis": {
            "15m": {
                "status": "CALCULATED",
                "trend": "BULLISH",
                "confidence_type": "HEURISTIC_NOT_CALIBRATED",
            },
            "1h": {
                "status": "CALCULATED",
                "trend": "BEARISH",
                "confidence_type": "HEURISTIC_NOT_CALIBRATED",
            },
        },
        "market_structure_errors": {},
    }

    monkeypatch.setattr(
        market_scanner,
        "rank_candidates",
        lambda candidates: candidates,
    )

    monkeypatch.setattr(
        market_scanner,
        "analyze_candidate_liquidity",
        lambda candidate: fake_analysis,
    )

    result = analyze_top_candidate_liquidity(
        [candidate],
        limit=1,
    )

    assert len(result) == 1

    saved_structure = result[0]["market_structure_analysis"]

    assert saved_structure["15m"]["trend"] == "BULLISH"
    assert saved_structure["1h"]["trend"] == "BEARISH"


def test_market_structure_does_not_create_opportunity_score():
    candidates = [
        {
            "exchange": "binance",
            "symbol": "BTC/USDT",
        }
    ]

    structure_analysis = {
        "15m": {
            "status": "CALCULATED",
            "trend": "BULLISH",
            "score": 100.0,
            "confidence": 1.0,
            "confidence_type": "HEURISTIC_NOT_CALIBRATED",
        },
        "1h": {
            "status": "CALCULATED",
            "trend": "BULLISH",
            "score": 100.0,
            "confidence": 1.0,
            "confidence_type": "HEURISTIC_NOT_CALIBRATED",
        },
    }

    liquidity_results = [
        {
            "exchange": "binance",
            "symbol": "BTC/USDT",
            "liquidity_analysis": {
                "status": "INSUFFICIENT_DATA",
                "scoring_status": "INSUFFICIENT_DATA",
                "liquidity_score": None,
                "confidence": None,
                "market_structure_analysis": structure_analysis,
                "market_structure_errors": {},
            },
        }
    ]

    result = attach_opportunity_scores(
        candidates,
        liquidity_results=liquidity_results,
    )

    assert result[0]["market_structure_analysis"] == structure_analysis
    assert result[0]["scoring_evidence"] == {}
    assert result[0]["scoring"]["status"] == "INSUFFICIENT_DATA"
    assert result[0]["scoring"]["final_score"] is None


# ---------------------------------------------------------
# ICT integration tests: FVG and Order Blocks
# ---------------------------------------------------------


def test_ict_analyzes_fvg_and_order_blocks_on_all_timeframes(monkeypatch):
    client = FakeMarketDataClient()
    prepare_mock_analysis(monkeypatch, client)

    fvg_calls = []
    order_block_calls = []

    def fake_fvg(candles, **kwargs):
        fvg_calls.append(len(candles))
        return {
            "status": "CALCULATED",
            "fair_value_gaps": [],
            "automatic_trading": False,
        }

    def fake_order_blocks(candles, **kwargs):
        order_block_calls.append(len(candles))
        return {
            "status": "CALCULATED",
            "order_blocks": [],
            "automatic_trading": False,
        }

    monkeypatch.setattr(
        market_scanner,
        "analyze_fvg",
        fake_fvg,
    )

    monkeypatch.setattr(
        market_scanner,
        "analyze_order_blocks",
        fake_order_blocks,
    )

    result = market_scanner._analyze_one_candidate(
        {
            "exchange": "binance",
            "symbol": "BTC/USDT",
        },
        client,
    )

    expected_timeframes = {"15m", "1h", "4h", "1d"}

    assert set(result["ict_analysis"]) == expected_timeframes
    assert result["ict_errors"] == {}

    for timeframe in expected_timeframes:
        analysis = result["ict_analysis"][timeframe]

        assert analysis["status"] == "CALCULATED"
        assert analysis["fvg"]["status"] == "CALCULATED"
        assert analysis["order_blocks"]["status"] == "CALCULATED"

    assert len(fvg_calls) == 4
    assert len(order_block_calls) == 4


def test_ict_error_does_not_stop_other_timeframes(monkeypatch):
    client = FakeMarketDataClient()
    prepare_mock_analysis(monkeypatch, client)

    fvg_calls = []

    def fake_fvg(candles, **kwargs):
        fvg_calls.append(len(fvg_calls))

        if len(fvg_calls) == 1:
            raise RuntimeError("Mock FVG error")

        return {
            "status": "CALCULATED",
            "fair_value_gaps": [],
            "automatic_trading": False,
        }

    def fake_order_blocks(candles, **kwargs):
        return {
            "status": "CALCULATED",
            "order_blocks": [],
            "automatic_trading": False,
        }

    monkeypatch.setattr(
        market_scanner,
        "analyze_fvg",
        fake_fvg,
    )

    monkeypatch.setattr(
        market_scanner,
        "analyze_order_blocks",
        fake_order_blocks,
    )

    result = market_scanner._analyze_one_candidate(
        {
            "exchange": "binance",
            "symbol": "BTC/USDT",
        },
        client,
    )

    assert len(fvg_calls) == 4

    assert result["ict_analysis"]["15m"]["fvg"] is None
    assert "15m" in result["ict_errors"]

    for timeframe in ("1h", "4h", "1d"):
        assert result["ict_analysis"][timeframe]["fvg"]["status"] == "CALCULATED"
        assert result["ict_analysis"][timeframe]["order_blocks"]["status"] == "CALCULATED"


def test_ict_order_block_error_does_not_stop_fvg(monkeypatch):
    client = FakeMarketDataClient()
    prepare_mock_analysis(monkeypatch, client)

    def fake_fvg(candles, **kwargs):
        return {
            "status": "CALCULATED",
            "fair_value_gaps": [],
            "automatic_trading": False,
        }

    def fake_order_blocks(candles, **kwargs):
        raise RuntimeError("Mock order block error")

    monkeypatch.setattr(
        market_scanner,
        "analyze_fvg",
        fake_fvg,
    )

    monkeypatch.setattr(
        market_scanner,
        "analyze_order_blocks",
        fake_order_blocks,
    )

    result = market_scanner._analyze_one_candidate(
        {
            "exchange": "binance",
            "symbol": "BTC/USDT",
        },
        client,
    )

    for timeframe in ("15m", "1h", "4h", "1d"):
        analysis = result["ict_analysis"][timeframe]

        assert analysis["fvg"]["status"] == "CALCULATED"
        assert analysis["order_blocks"] is None
        assert timeframe in result["ict_errors"]


def test_ict_analysis_is_saved_in_candidate(monkeypatch):
    candidate = {
        "exchange": "binance",
        "symbol": "BTC/USDT",
    }

    fake_ict = {
        "15m": {
            "status": "CALCULATED",
            "fvg": {
                "status": "CALCULATED",
                "fair_value_gaps": [],
            },
            "order_blocks": {
                "status": "CALCULATED",
                "order_blocks": [],
            },
        },
        "1h": {
            "status": "CALCULATED",
            "fvg": None,
            "order_blocks": None,
        },
    }

    fake_analysis = {
        "status": "INSUFFICIENT_DATA",
        "liquidity_score": None,
        "scoring_status": "INSUFFICIENT_DATA",
        "technical_analysis": None,
        "market_structure_analysis": {},
        "market_structure_errors": {},
        "ict_analysis": fake_ict,
        "ict_errors": {},
    }

    monkeypatch.setattr(
        market_scanner,
        "rank_candidates",
        lambda candidates: candidates,
    )

    monkeypatch.setattr(
        market_scanner,
        "analyze_candidate_liquidity",
        lambda candidate: fake_analysis,
    )

    result = analyze_top_candidate_liquidity(
        [candidate],
        limit=1,
    )

    assert len(result) == 1
    assert result[0]["ict_analysis"] == fake_ict
    assert result[0]["ict_errors"] == {}


def test_ict_does_not_create_opportunity_score():
    candidates = [
        {
            "exchange": "binance",
            "symbol": "BTC/USDT",
        }
    ]

    ict_analysis = {
        "15m": {
            "status": "CALCULATED",
            "fvg": {
                "status": "CALCULATED",
                "fair_value_gaps": [],
            },
            "order_blocks": {
                "status": "CALCULATED",
                "order_blocks": [],
            },
        }
    }

    liquidity_results = [
        {
            "exchange": "binance",
            "symbol": "BTC/USDT",
            "liquidity_analysis": {
                "status": "INSUFFICIENT_DATA",
                "scoring_status": "INSUFFICIENT_DATA",
                "liquidity_score": None,
                "confidence": None,
                "ict_analysis": ict_analysis,
                "ict_errors": {},
            },
        }
    ]

    result = attach_opportunity_scores(
        candidates,
        liquidity_results=liquidity_results,
    )

    assert result[0]["ict_analysis"] == ict_analysis
    assert result[0]["scoring_evidence"] == {}

    assert result[0]["scoring"]["status"] == "INSUFFICIENT_DATA"
    assert result[0]["scoring"]["final_score"] is None
