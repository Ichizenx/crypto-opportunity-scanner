
"""
Asset classification for Crypto Opportunity Scanner.

Categories:
- CRYPTO
- STABLECOIN
- TOKENIZED_STOCK
- TOKENIZED_COMMODITY
- UNKNOWN
"""

import re


CRYPTO = "CRYPTO"
STABLECOIN = "STABLECOIN"
TOKENIZED_STOCK = "TOKENIZED_STOCK"
TOKENIZED_COMMODITY = "TOKENIZED_COMMODITY"
UNKNOWN = "UNKNOWN"


STABLECOIN_BASES = {
    "USDT", "USDC", "BUSD", "FDUSD", "TUSD",
    "DAI", "USDE", "USDS", "USDP", "PYUSD",
    "FRAX", "LUSD", "GUSD", "EURC", "EURT",
}

TOKENIZED_STOCK_BASES = {
    "NVDA", "TSLA", "AAPL", "MSFT", "AMZN",
    "GOOGL", "META", "COIN", "MSTR", "SPY",
    "QQQ", "NFLX", "AMD",
}

TOKENIZED_COMMODITY_BASES = {
    "XAU", "XAG", "PAXG", "XAUT", "GOLD",
    "SILVER", "OIL", "BRENT", "WTI",
}

KNOWN_CRYPTO_BASES = {
    "BTC", "ETH", "BNB", "SOL", "XRP", "ADA",
    "DOGE", "TRX", "TON", "LINK", "AVAX", "DOT",
    "LTC", "BCH", "UNI", "NEAR", "APT", "SUI",
    "ETC", "ATOM", "FIL", "ARB", "OP", "INJ",
    "AAVE", "ICP", "HBAR", "XLM", "XMR", "ZEC",
    "SHIB", "PEPE", "WIF", "FET", "RENDER",
}


def _extract_base_asset(symbol):
    """Extract the base asset from a market symbol."""

    if not isinstance(symbol, str):
        return None

    value = symbol.strip().upper()

    if not value:
        return None

    value = value.split(":")[0]
    value = value.replace("-", "/").replace("_", "/")

    if "/" in value:
        return value.split("/")[0].strip()

    for quote in ("USDT", "USDC", "FDUSD", "BUSD", "BTC", "ETH"):
        if value.endswith(quote) and len(value) > len(quote):
            return value[:-len(quote)]

    return value


def classify_asset(symbol, market_type=None, metadata=None):
    """
    Classify an asset using conservative symbol-based rules.

    Unknown assets remain UNKNOWN rather than being assumed to be crypto.
    """

    base = _extract_base_asset(symbol)

    result = {
        "category": UNKNOWN,
        "base_asset": base,
        "confidence": "LOW",
        "verified": False,
        "reason": "Asset could not be confidently classified.",
    }

    if not base:
        result["reason"] = "Invalid or empty market symbol."
        return result

    if base in STABLECOIN_BASES:
        result.update(
            category=STABLECOIN,
            confidence="HIGH",
            verified=True,
            reason="Base asset matches the known stablecoin list.",
        )
        return result

    if base in TOKENIZED_STOCK_BASES:
        result.update(
            category=TOKENIZED_STOCK,
            confidence="MEDIUM",
            verified=False,
            reason="Base asset matches a known stock-related ticker.",
        )
        return result

    if base in TOKENIZED_COMMODITY_BASES:
        result.update(
            category=TOKENIZED_COMMODITY,
            confidence="MEDIUM",
            verified=False,
            reason="Base asset matches a known commodity-related ticker.",
        )
        return result

    if base in KNOWN_CRYPTO_BASES:
        result.update(
            category=CRYPTO,
            confidence="HIGH",
            verified=True,
            reason="Base asset matches the known cryptocurrency list.",
        )
        return result

    if re.fullmatch(r"[A-Z0-9]{2,20}", base):
        result["reason"] = (
            "Valid-looking ticker, but asset identity requires verification."
        )

    return result


def get_asset_category(symbol, market_type=None, metadata=None):
    """Return only the asset category."""

    return classify_asset(
        symbol,
        market_type=market_type,
        metadata=metadata,
    )["category"]
