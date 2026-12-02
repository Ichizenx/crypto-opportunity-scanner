
"""
Candidate filtering and ranking for Crypto Opportunity Scanner.

This module validates exchange ticker data, classifies assets,
normalizes quote volume and ranks candidates.

It does not execute trades or generate trading signals.
"""

import math

from discovery.asset_classifier import (
    classify_asset,
    UNKNOWN,
)


SUPPORTED_QUOTES = {
    "USDT",
    "USDC",
    "FDUSD",
    "BUSD",
    "USD",
    "BTC",
}


def _positive_number(value):
    """Return a finite positive float, or None."""

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    if not math.isfinite(number) or number <= 0:
        return None

    return number


def _get_quote_currency(symbol):
    """Extract quote currency from a unified market symbol."""

    if not isinstance(symbol, str) or "/" not in symbol:
        return None

    market = symbol.split(":")[0]
    parts = market.split("/")

    if len(parts) != 2:
        return None

    quote = parts[1].strip().upper()
    return quote or None


def _get_btc_usd_rate(scan_results):
    """
    Estimate BTC/USD conversion from available BTC/USDT or BTC/USDC tickers.

    Returns None when no usable conversion rate is available.
    """

    for result in scan_results:
        if not isinstance(result, dict):
            continue

        tickers = result.get("tickers", {})

        if not isinstance(tickers, dict):
            continue

        for symbol, ticker in tickers.items():
            if not isinstance(ticker, dict):
                continue

            normalized = str(symbol).upper().split(":")[0]

            if normalized not in ("BTC/USDT", "BTC/USDC"):
                continue

            price = _positive_number(ticker.get("last"))

            if price is not None:
                return price

    return None


def _market_metadata(result, symbol):
    """Return metadata for one market when available."""

    metadata = result.get("market_metadata", {})

    if not isinstance(metadata, dict):
        return {}

    market = metadata.get(symbol, {})

    return market if isinstance(market, dict) else {}


def _build_candidate(
    exchange,
    market_type,
    symbol,
    ticker,
    result,
    btc_usd_rate,
):
    """Validate and normalize one ticker."""

    if not isinstance(ticker, dict):
        return None

    if not isinstance(symbol, str) or not symbol.strip():
        return None

    symbol = symbol.strip().upper()

    if ":" in symbol:
        unified_symbol = symbol.split(":")[0]
    else:
        unified_symbol = symbol

    parts = unified_symbol.split("/")

    if len(parts) != 2:
        return None

    base_asset = parts[0].strip()
    quote_currency = parts[1].strip()

    if not base_asset or quote_currency not in SUPPORTED_QUOTES:
        return None

    price = _positive_number(ticker.get("last"))
    quote_volume = _positive_number(ticker.get("quoteVolume"))

    if price is None or quote_volume is None:
        return None

    if quote_currency == "BTC":
        if btc_usd_rate is None:
            return None
        quote_volume_usd = quote_volume * btc_usd_rate
    else:
        quote_volume_usd = quote_volume

    if not math.isfinite(quote_volume_usd) or quote_volume_usd <= 0:
        return None

    classification = classify_asset(
        unified_symbol,
        market_type=market_type,
        metadata=_market_metadata(result, symbol),
    )

    metadata = _market_metadata(result, symbol)

    return {
        "exchange": str(exchange).lower(),
        "market_type": str(market_type).lower(),
        "symbol": unified_symbol,
        "last": price,
        "quote_volume_24h": quote_volume,
        "quote_currency": quote_currency,
        "quote_volume_usd": quote_volume_usd,
        "asset_category": classification["category"],
        "asset_base": base_asset,
        "is_crypto": classification["category"] == "CRYPTO",
        "is_stablecoin": classification["category"] == "STABLECOIN",
        "is_leveraged": bool(
            metadata.get("contract") and metadata.get("linear") is False
        ),
        "asset_confidence": classification["confidence"],
        "asset_verification": classification["verified"],
        "asset_verification_reason": classification["reason"],
    }


def filter_and_rank_candidates(scan_results):
    """
    Filter ticker data from multiple exchange scan results.

    Expected input:
        [
            {
                "exchange": "binance",
                "market_type": "spot",
                "tickers": {"BTC/USDT": {...}},
                "market_metadata": {}
            }
        ]

    Returns candidates sorted by 24-hour USD quote volume.
    """

    if not isinstance(scan_results, (list, tuple)):
        return []

    btc_usd_rate = _get_btc_usd_rate(scan_results)
    candidates = []
    seen = set()

    for result in scan_results:
        if not isinstance(result, dict):
            continue

        exchange = result.get("exchange")
        market_type = result.get("market_type", "spot")
        tickers = result.get("tickers", {})

        if not exchange or not isinstance(tickers, dict):
            continue

        for symbol, ticker in tickers.items():
            candidate = _build_candidate(
                exchange=exchange,
                market_type=market_type,
                symbol=symbol,
                ticker=ticker,
                result=result,
                btc_usd_rate=btc_usd_rate,
            )

            if candidate is None:
                continue

            identity = (
                candidate["exchange"],
                candidate["market_type"],
                candidate["symbol"],
            )

            if identity in seen:
                continue

            seen.add(identity)
            candidates.append(candidate)

    candidates.sort(
        key=lambda item: item["quote_volume_usd"],
        reverse=True,
    )

    return candidates


def rank_candidates(candidates):
    """Sort an existing candidate list by USD quote volume."""

    if not isinstance(candidates, (list, tuple)):
        return []

    valid = [
        item
        for item in candidates
        if isinstance(item, dict)
        and _positive_number(item.get("quote_volume_usd")) is not None
    ]

    return sorted(
        valid,
        key=lambda item: float(item["quote_volume_usd"]),
        reverse=True,
    )
