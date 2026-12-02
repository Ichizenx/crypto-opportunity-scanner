
import unittest

from discovery.asset_classifier import (
    CRYPTO,
    STABLECOIN,
    TOKENIZED_STOCK,
    TOKENIZED_COMMODITY,
    UNKNOWN,
)

from discovery.asset_groups import (
    ASSET_GROUPS,
    group_assets,
    summarize_asset_groups,
    count_asset_categories,
    get_asset_group,
)


class TestAssetGroups(unittest.TestCase):

    def setUp(self):
        self.candidates = [
            {"symbol": "BTC/USDT", "asset_category": CRYPTO},
            {"symbol": "USDT/USDT", "asset_category": STABLECOIN},
            {"symbol": "NVDA/USDT", "asset_category": TOKENIZED_STOCK},
            {"symbol": "XAU/USDT", "asset_category": TOKENIZED_COMMODITY},
            {"symbol": "ABC/USDT", "asset_category": UNKNOWN},
        ]

    def test_all_groups_exist(self):
        self.assertEqual(len(ASSET_GROUPS), 5)

    def test_group_assets(self):
        groups = group_assets(self.candidates)

        for category in ASSET_GROUPS:
            self.assertEqual(len(groups[category]), 1)

    def test_unknown_assets_are_preserved(self):
        groups = group_assets(self.candidates)
        self.assertEqual(len(groups[UNKNOWN]), 1)

    def test_summary(self):
        groups = group_assets(self.candidates)
        summary = summarize_asset_groups(groups)

        self.assertEqual(summary[CRYPTO], 1)
        self.assertEqual(summary[STABLECOIN], 1)
        self.assertEqual(summary[TOKENIZED_STOCK], 1)
        self.assertEqual(summary[TOKENIZED_COMMODITY], 1)
        self.assertEqual(summary[UNKNOWN], 1)

    def test_count_asset_categories(self):
        summary = count_asset_categories(self.candidates)
        self.assertEqual(sum(summary.values()), 5)

    def test_missing_category_goes_to_unknown(self):
        groups = group_assets([{"symbol": "ABC/USDT"}])
        self.assertEqual(len(groups[UNKNOWN]), 1)

    def test_invalid_category_goes_to_unknown(self):
        groups = group_assets([
            {"symbol": "ABC/USDT", "asset_category": "INVALID"}
        ])
        self.assertEqual(len(groups[UNKNOWN]), 1)

    def test_get_asset_group(self):
        self.assertEqual(
            get_asset_group(self.candidates[0]),
            CRYPTO,
        )


if __name__ == "__main__":
    unittest.main()
