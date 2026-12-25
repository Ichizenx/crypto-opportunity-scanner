"""Keyless CoinMarketCap public API client.

Uses only documented public endpoints. No API key is required.
The keyless API is rate-limited and intended for evaluation/prototyping;
callers must preserve partial results and report coverage explicitly.
"""

from __future__ import annotations

import time
from typing import Any

import requests


BASE_URL = "https://pro-api.coinmarketcap.com/public-api"
DEFAULT_TIMEOUT = 20
DEFAULT_PAGE_SIZE = 200
MAX_PAGES = 100
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class CoinMarketCapPublicClient:
    """Read-only client for selected CoinMarketCap keyless endpoints."""

    def __init__(
        self,
        timeout: int = DEFAULT_TIMEOUT,
        max_retries: int = 4,
        request_delay: float = 0.5,
        session: requests.Session | None = None,
    ) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative")
        if request_delay < 0:
            raise ValueError("request_delay cannot be negative")

        self.timeout = timeout
        self.max_retries = max_retries
        self.request_delay = request_delay
        self.session = session or requests.Session()
        self.last_errors: list[dict[str, Any]] = []
        self.last_status: dict[str, Any] = {}

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict:
        url = f"{BASE_URL}/{path.lstrip('/')}"
        last_error: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                response = self.session.get(
                    url,
                    params=params or {},
                    headers={"Accept": "application/json"},
                    timeout=self.timeout,
                )

                if response.status_code in RETRYABLE_STATUS_CODES:
                    if attempt < self.max_retries:
                        retry_after = response.headers.get("Retry-After")
                        try:
                            delay = float(retry_after)
                        except (TypeError, ValueError):
                            delay = min(2 ** attempt, 30)
                        time.sleep(max(delay, 0))
                        continue

                response.raise_for_status()
                payload = response.json()

                if not isinstance(payload, dict):
                    raise ValueError("CMC response must be a JSON object")

                status = payload.get("status", {})
                if isinstance(status, dict):
                    self.last_status = status
                    error_code = status.get("error_code", 0)
                    if str(error_code) not in ("0", "None", ""):
                        raise RuntimeError(
                            status.get("error_message")
                            or f"CMC API error code: {error_code}"
                        )

                time.sleep(self.request_delay)
                return payload

            except (requests.RequestException, ValueError, RuntimeError) as error:
                last_error = error
                status_code = getattr(
                    getattr(error, "response", None),
                    "status_code",
                    None,
                )
                if (
                    status_code not in RETRYABLE_STATUS_CODES
                    or attempt >= self.max_retries
                ):
                    break
                time.sleep(min(2 ** attempt, 30))

        raise RuntimeError(f"CoinMarketCap request failed: {last_error}")

    @staticmethod
    def _records(payload: dict) -> list[dict]:
        """Normalize common CMC list response envelopes."""
        data = payload.get("data", [])
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        if isinstance(data, dict):
            for key in ("data", "items", "listings", "pairs", "tokens"):
                value = data.get(key)
                if isinstance(value, list):
                    return [item for item in value if isinstance(item, dict)]
        return []

    def fetch_all_listings(
        self,
        page_size: int = DEFAULT_PAGE_SIZE,
        max_pages: int = MAX_PAGES,
        convert: str = "USD",
    ) -> dict[str, Any]:
        """Fetch all active CMC listings using start/limit pagination.

        Returns partial data and explicit errors if the keyless API
        rate-limits or the safety page cap is reached.
        """
        if not 1 <= page_size <= 500:
            raise ValueError("page_size must be between 1 and 500")
        if max_pages <= 0:
            raise ValueError("max_pages must be positive")

        assets: list[dict] = []
        errors: list[dict[str, Any]] = []
        start = 1
        complete = False

        for page_number in range(1, max_pages + 1):
            try:
                payload = self._get(
                    "/v3/cryptocurrency/listings/latest",
                    {
                        "start": start,
                        "limit": page_size,
                        "convert": convert,
                    },
                )
                batch = self._records(payload)
            except Exception as error:
                errors.append({
                    "page": page_number,
                    "start": start,
                    "error": str(error),
                })
                break

            if not batch:
                complete = True
                break

            assets.extend(batch)

            if len(batch) < page_size:
                complete = True
                break

            start += page_size

        return {
            "source": "coinmarketcap_keyless",
            "assets": assets,
            "asset_count": len(assets),
            "pages_requested": min(
                max_pages,
                ((len(assets) + page_size - 1) // page_size) + (1 if errors else 0),
            ),
            "complete": complete,
            "page_cap_reached": (
                not complete and not errors and len(assets) >= page_size * max_pages
            ),
            "errors": errors,
            "automatic_trading": False,
        }

    def fetch_latest_dex_pairs(
        self,
        page_size: int = 100,
        max_pages: int = 20,
    ) -> dict[str, Any]:
        """Fetch recent DEX pairs from the keyless CMC DEX endpoint.

        DEX coverage is endpoint-dependent; this method reports the
        exact returned count and never claims it is every pool on-chain.
        """
        if not 1 <= page_size <= 500:
            raise ValueError("page_size must be between 1 and 500")
        if max_pages <= 0:
            raise ValueError("max_pages must be positive")

        pairs: list[dict] = []
        errors: list[dict[str, Any]] = []
        start = 1
        complete = False

        for page_number in range(1, max_pages + 1):
            try:
                payload = self._get(
                    "/v4.1/dex/spot-pairs/latest",
                    {"start": start, "limit": page_size},
                )
                batch = self._records(payload)
            except Exception as error:
                errors.append({
                    "page": page_number,
                    "start": start,
                    "error": str(error),
                })
                break

            if not batch:
                complete = True
                break

            pairs.extend(batch)

            if len(batch) < page_size:
                complete = True
                break

            start += page_size

        return {
            "source": "coinmarketcap_keyless_dex",
            "pairs": pairs,
            "pair_count": len(pairs),
            "complete": complete,
            "page_cap_reached": (
                not complete and not errors and len(pairs) >= page_size * max_pages
            ),
            "errors": errors,
            "automatic_trading": False,
        }

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "CoinMarketCapPublicClient":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        self.close()
        return False
