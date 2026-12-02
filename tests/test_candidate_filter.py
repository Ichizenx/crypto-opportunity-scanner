
import unittest

from discovery.candidate_filter import (
    filter_and_rank_candidates,
    rank_candidates,
)


class TestCandidateFilter(unittest.TestCase):

    def setUp(self):
        self.scan_results = [
            {
                "exchange": "binance",
                "market_type": "spot",
                "tickers": {
                    "BTC/USDT": {
                        "last": 90000,
                        "quoteVolume": 1000000,
                    },
                    "ETH/USDT": {
                        "last": 3000,
                        "quoteVolume": 500000,
                    },
                    "ABC/USDT": {
                        "last": 1,
                        "quoteVolume": 10000,
                    },
                },
                "market_metadata": {},
            }
        ]

    def test_candidates_are_returned(self):
        result = filter_and_rank_candidates(self.scan_results)
        self.assertEqual(len(result), 3)

    def test_candidates_are_ranked_by_volume(self):
        result = filter_and_rank_candidates(self.scan_results)

        self.assertGreaterEqual(
            result[0]["quote_volume_usd"],
            result[1]["quote_volume_usd"],
        )

    def test_invalid_price_is_rejected(self):
        data = [{
            "exchange": "binance",
            "market_type": "spot",
            "tickers": {
                "BTC/USDT": {
                    "last": 0,
                    "quoteVolume": 1000,
                }
            },
        }]

        self.assertEqual(filter_and_rank_candidates(data), [])

    def test_invalid_volume_is_rejected(self):
        data = [{
            "exchange": "binance",
            "market_type": "spot",
            "tickers": {
                "BTC/USDT": {
                    "last": 90000,
                    "quoteVolume": -100,
                }
            },
        }]

        self.assertEqual(filter_and_rank_candidates(data), [])

    def test_unknown_asset_is_preserved(self):
        result = filter_and_rank_candidates(self.scan_results)

        unknown = [
            item for item in result
            if item["symbol"] == "ABC/USDT"
        ]

        self.assertEqual(len(unknown), 1)
        self.assertEqual(unknown[0]["asset_category"], "UNKNOWN")

    def test_market_type_is_preserved(self):
        result = filter_and_rank_candidates(self.scan_results)

        self.assertTrue(
            all(item["market_type"] == "spot" for item in result)
        )

    def test_exchange_name_is_normalized(self):
        data = [{
            "exchange": "BINANCE",
            "market_type": "spot",
            "tickers": {
                "BTC/USDT": {
                    "last": 90000,
                    "quoteVolume": 1000,
                }
            },
        }]

        result = filter_and_rank_candidates(data)
        self.assertEqual(result[0]["exchange"], "binance")

    def test_duplicate_candidate_is_removed(self):
        data = [
            self.scan_results[0],
            self.scan_results[0],
        ]

        result = filter_and_rank_candidates(data)
        self.assertEqual(len(result), 3)

    def test_btc_quote_volume_conversion(self):
        data = [{
            "exchange": "binance",
            "market_type": "spot",
            "tickers": {
                "BTC/USDT": {
                    "last": 90000,
                    "quoteVolume": 1000,
                },
                "ETH/BTC": {
                    "last": 0.03,
                    "quoteVolume": 10,
                },
            },
        }]

        result = filter_and_rank_candidates(data)

        eth = next(
            item for item in result
            if item["symbol"] == "ETH/BTC"
        )

        self.assertAlmostEqual(
            eth["quote_volume_usd"],
            900000,
        )

    def test_missing_btc_conversion_is_rejected(self):
        data = [{
            "exchange": "binance",
            "market_type": "spot",
            "tickers": {
                "ETH/BTC": {
                    "last": 0.03,
                    "quoteVolume": 10,
                }
            },
        }]

        self.assertEqual(filter_and_rank_candidates(data), [])

    def test_invalid_input(self):
        self.assertEqual(filter_and_rank_candidates(None), [])
        self.assertEqual(filter_and_rank_candidates({}), [])

    def test_rank_candidates(self):
        candidates = [
            {"symbol": "ETH/USDT", "quote_volume_usd": 500},
            {"symbol": "BTC/USDT", "quote_volume_usd": 1000},
        ]

        result = rank_candidates(candidates)

        self.assertEqual(result[0]["symbol"], "BTC/USDT")

    def test_rank_candidates_rejects_invalid_volume(self):
        candidates = [
            {"symbol": "BTC/USDT", "quote_volume_usd": 0},
            {"symbol": "ETH/USDT", "quote_volume_usd": 500},
        ]

        result = rank_candidates(candidates)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["symbol"], "ETH/USDT")


if __name__ == "__main__":
    unittest.main()
