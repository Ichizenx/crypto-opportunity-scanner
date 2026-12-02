
import unittest

from discovery.asset_classifier import (
    CRYPTO,
    STABLECOIN,
    TOKENIZED_STOCK,
    TOKENIZED_COMMODITY,
    UNKNOWN,
    classify_asset,
    get_asset_category,
)


class TestAssetClassifier(unittest.TestCase):

    def test_bitcoin(self):
        result = classify_asset("BTC/USDT")
        self.assertEqual(result["category"], CRYPTO)
        self.assertEqual(result["confidence"], "HIGH")

    def test_ethereum(self):
        self.assertEqual(
            get_asset_category("ETH/USDT"),
            CRYPTO,
        )

    def test_stablecoin(self):
        result = classify_asset("USDT/USDT")
        self.assertEqual(result["category"], STABLECOIN)

    def test_tokenized_stock(self):
        result = classify_asset("NVDA/USDT")
        self.assertEqual(result["category"], TOKENIZED_STOCK)
        self.assertEqual(result["confidence"], "MEDIUM")

    def test_tokenized_commodity(self):
        result = classify_asset("XAU/USDT")
        self.assertEqual(result["category"], TOKENIZED_COMMODITY)

    def test_unknown_asset(self):
        result = classify_asset("ABC/USDT")
        self.assertEqual(result["category"], UNKNOWN)
        self.assertEqual(result["confidence"], "LOW")

    def test_invalid_symbol(self):
        result = classify_asset("")
        self.assertEqual(result["category"], UNKNOWN)
        self.assertIsNone(result["base_asset"])

    def test_none_symbol(self):
        result = classify_asset(None)
        self.assertEqual(result["category"], UNKNOWN)

    def test_lowercase_symbol(self):
        self.assertEqual(
            get_asset_category("btc/usdt"),
            CRYPTO,
        )

    def test_futures_symbol(self):
        result = classify_asset("BTC/USDT:USDT", market_type="futures")
        self.assertEqual(result["category"], CRYPTO)

    def test_result_structure(self):
        result = classify_asset("BTC/USDT")

        required_keys = {
            "category",
            "base_asset",
            "confidence",
            "verified",
            "reason",
        }

        self.assertTrue(required_keys.issubset(result.keys()))

    def test_unknown_is_not_verified(self):
        result = classify_asset("ABC/USDT")
        self.assertFalse(result["verified"])


if __name__ == "__main__":
    unittest.main()
