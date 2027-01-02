from __future__ import annotations

from unittest.mock import patch

import httpx
import pytest

from trading_bot.adapters.storage.store import PortfolioHolding
from trading_bot.broker.trading212 import (
    Trading212Client,
    Trading212Config,
    Trading212Error,
    resolve_t212_symbol,
)


def test_resolve_t212_symbol_strips_us_suffix() -> None:
    assert resolve_t212_symbol("AAPL_US_EQ") == "AAPL"


def test_resolve_t212_symbol_uses_symbol_map_case_insensitively() -> None:
    mapping = {"SPYLA_EQ": "SPYL.AS", "4GLDD_EQ": "4GLD.DE"}
    assert resolve_t212_symbol("SPYLa_EQ", mapping) == "SPYL.AS"
    assert resolve_t212_symbol("4GLDd_EQ", mapping) == "4GLD.DE"


def test_resolve_t212_symbol_falls_back_to_t212_ticker() -> None:
    assert resolve_t212_symbol("SOME_ETF_EQ") == "SOME_ETF_EQ"


def test_fetch_positions_parses_and_maps_tickers() -> None:
    payload = [
        {
            "instrument": {"ticker": "AAPL_US_EQ"},
            "quantity": 3,
            "averagePricePaid": 150.0,
        },
        {
            "instrument": {"ticker": "SPYLa_EQ"},
            "quantity": 26.0,
            "averagePricePaid": 16.00538462,
        },
        {
            "instrument": {"ticker": "4GLDd_EQ"},
            "quantity": 15.00108547,
            "averagePricePaid": 114.49238146,
        },
        {
            "instrument": {"ticker": "ZERO_US_EQ"},
            "quantity": 0,
            "averagePricePaid": 1.0,
        },
    ]
    captured: dict[str, object] = {}

    def fake_request(method, url, auth=None, headers=None, **kwargs):
        captured["method"] = method
        captured["url"] = url
        captured["auth"] = auth
        captured["headers"] = dict(headers or {})
        return httpx.Response(200, json=payload, request=httpx.Request(method, url))

    config = Trading212Config(
        api_key="key",
        api_secret="secret",
        symbol_map={
            "SPYLA_EQ": "SPYL.AS",
            "4GLDD_EQ": "4GLD.DE",
        },
    )
    with patch("trading_bot.broker.trading212.httpx.request", fake_request):
        positions = Trading212Client(config).fetch_positions()

    assert captured["method"] == "GET"
    assert captured["url"] == ("https://live.trading212.com/api/v0/equity/positions")
    assert captured["auth"] == ("key", "secret")
    assert captured["headers"]["User-Agent"] == "tastrabot/1.0"
    assert positions == [
        PortfolioHolding(ticker="4GLD.DE", quantity=15.00108547, avg_cost=114.49238146),
        PortfolioHolding(ticker="AAPL", quantity=3.0, avg_cost=150.0),
        PortfolioHolding(ticker="SPYL.AS", quantity=26.0, avg_cost=16.00538462),
    ]


def test_fetch_positions_does_not_leak_secrets_on_http_error() -> None:
    def fake_request(method, url, **kwargs):
        request = httpx.Request(method, url)
        return httpx.Response(500, content=b"error", request=request)

    with patch("trading_bot.broker.trading212.httpx.request", fake_request):
        client = Trading212Client(
            Trading212Config(api_key="super-key", api_secret="super-secret")
        )
        with pytest.raises(Trading212Error) as exc_info:
            client.fetch_positions()

    assert "HTTP 500" in str(exc_info.value)
    assert "super-key" not in str(exc_info.value)
    assert "super-secret" not in str(exc_info.value)


def test_fetch_positions_rejects_unexpected_payload() -> None:
    def fake_request(method, url, **kwargs):
        request = httpx.Request(method, url)
        return httpx.Response(200, json={"not": "a list"}, request=request)

    with patch("trading_bot.broker.trading212.httpx.request", fake_request):
        client = Trading212Client(Trading212Config(api_key="key", api_secret="secret"))
        with pytest.raises(Trading212Error, match="unexpected payload"):
            client.fetch_positions()
