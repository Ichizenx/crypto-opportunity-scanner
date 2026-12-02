
"""
Asset grouping utilities for Crypto Opportunity Scanner.
"""

from collections import Counter

from discovery.asset_classifier import (
    CRYPTO,
    STABLECOIN,
    TOKENIZED_STOCK,
    TOKENIZED_COMMODITY,
    UNKNOWN,
)


ASSET_GROUPS = (
    CRYPTO,
    STABLECOIN,
    TOKENIZED_STOCK,
    TOKENIZED_COMMODITY,
    UNKNOWN,
)


def group_assets(candidates):
    """
    Group candidates by asset category.

    Unknown and unclassified candidates are preserved.
    """

    groups = {category: [] for category in ASSET_GROUPS}

    if not candidates:
        return groups

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue

        category = candidate.get("asset_category")

        if not category:
            category = candidate.get("category", UNKNOWN)

        if category not in ASSET_GROUPS:
            category = UNKNOWN

        groups[category].append(candidate)

    return groups


def summarize_asset_groups(groups):
    """Return the number of candidates in each asset group."""

    summary = {category: 0 for category in ASSET_GROUPS}

    if not isinstance(groups, dict):
        return summary

    for category in ASSET_GROUPS:
        items = groups.get(category, [])
        try:
            summary[category] = len(items)
        except TypeError:
            summary[category] = 0

    return summary


def count_asset_categories(candidates):
    """Count candidates by asset category."""

    groups = group_assets(candidates)
    return summarize_asset_groups(groups)


def get_asset_group(candidate):
    """Return the category of a single candidate."""

    if not isinstance(candidate, dict):
        return UNKNOWN

    category = candidate.get(
        "asset_category",
        candidate.get("category", UNKNOWN),
    )

    return category if category in ASSET_GROUPS else UNKNOWN
