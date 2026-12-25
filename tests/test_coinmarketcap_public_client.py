import pytest

from data_sources.coinmarketcap.public_client import (
    CoinMarketCapPublicClient,
)


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.headers = {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.calls = []
        self.closed = False

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({
            "url": url,
            "params": params,
            "headers": headers,
            "timeout": timeout,
        })
        return FakeResponse(self.payloads.pop(0))

    def close(self):
        self.closed = True


def test_fetch_all_listings_paginates_until_short_page():
    session = FakeSession([
        {"status": {"error_code": "0"}, "data": [{"id": 1}, {"id": 2}]},
        {"status": {"error_code": 0}, "data": [{"id": 3}]},
    ])
    client = CoinMarketCapPublicClient(
        session=session,
        request_delay=0,
        max_retries=0,
    )

    result = client.fetch_all_listings(page_size=2)

    assert result["asset_count"] == 3
    assert [item["id"] for item in result["assets"]] == [1, 2, 3]
    assert result["complete"] is True
    assert len(session.calls) == 2
    assert session.calls[0]["params"]["start"] == 1
    assert session.calls[1]["params"]["start"] == 3


def test_fetch_all_listings_returns_partial_data_on_failure():
    session = FakeSession([
        {"status": {"error_code": 0}, "data": [{"id": 1}, {"id": 2}]},
        {"status": {"error_code": 1001, "error_message": "rate limited"}, "data": []},
    ])
    client = CoinMarketCapPublicClient(
        session=session,
        request_delay=0,
        max_retries=0,
    )

    result = client.fetch_all_listings(page_size=2)

    assert result["asset_count"] == 2
    assert result["complete"] is False
    assert len(result["errors"]) == 1


def test_fetch_latest_dex_pairs_normalizes_data():
    session = FakeSession([
        {"status": {"error_code": "0"}, "data": [{"pair_id": "p1"}]},
    ])
    client = CoinMarketCapPublicClient(
        session=session,
        request_delay=0,
        max_retries=0,
    )

    result = client.fetch_latest_dex_pairs(page_size=10)

    assert result["pair_count"] == 1
    assert result["pairs"][0]["pair_id"] == "p1"
    assert result["complete"] is True


@pytest.mark.parametrize("page_size", [0, 501])
def test_listing_page_size_validation(page_size):
    client = CoinMarketCapPublicClient(request_delay=0)

    with pytest.raises(ValueError):
        client.fetch_all_listings(page_size=page_size)


def test_client_closes_injected_session():
    session = FakeSession([])
    client = CoinMarketCapPublicClient(session=session)

    client.close()

    assert session.closed is True
