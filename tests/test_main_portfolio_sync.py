from __future__ import annotations

from unittest.mock import MagicMock, patch

from trading_bot.adapters.storage.store import PortfolioHolding
from trading_bot.broker.flex import FlexError
from trading_bot.broker.trading212 import Trading212Error
from trading_bot.config import Settings
from trading_bot.main import main


def test_sync_portfolio_requires_configured_broker() -> None:
    settings = Settings(store_backend="sqlite", sqlite_path=":memory:")
    fake_store = MagicMock()
    with patch("trading_bot.main.Settings.from_env", return_value=settings):
        with patch("trading_bot.main.build_store", return_value=fake_store):
            rc = main(["--sync-portfolio"])
    assert rc == 2


def test_sync_portfolio_fetches_configured_brokers_and_merges() -> None:
    settings = Settings(
        store_backend="sqlite",
        sqlite_path=":memory:",
        ibkr_flex_token="token",
        ibkr_flex_query_id="123",
        t212_api_key="key",
        t212_api_secret="secret",
        t212_symbol_map={"SPYLA_EQ": "SPYL.AS"},
    )
    fake_store = MagicMock()
    ibkr_client = MagicMock()
    ibkr_client.fetch_positions.return_value = [
        PortfolioHolding(ticker="AAPL", quantity=2.0, avg_cost=100.0)
    ]
    t212_client = MagicMock()
    t212_client.fetch_positions.return_value = [
        PortfolioHolding(ticker="SPYL.AS", quantity=26.0, avg_cost=16.0)
    ]

    with patch("trading_bot.main.Settings.from_env", return_value=settings):
        with patch("trading_bot.main.build_store", return_value=fake_store):
            with patch(
                "trading_bot.main.FlexClient", return_value=ibkr_client
            ) as mock_flex_cls:
                with patch(
                    "trading_bot.main.Trading212Client", return_value=t212_client
                ) as mock_t212_cls:
                    with patch("trading_bot.main.sync_portfolio") as mock_sync:
                        mock_sync.return_value = []
                        rc = main(["--sync-portfolio"])

    assert rc == 0
    mock_flex_cls.assert_called_once()
    mock_t212_cls.assert_called_once()
    holdings_by_source = mock_sync.call_args.kwargs["holdings_by_source"]
    assert holdings_by_source == {
        "ibkr": [PortfolioHolding(ticker="AAPL", quantity=2.0, avg_cost=100.0)],
        "trading212": [
            PortfolioHolding(ticker="SPYL.AS", quantity=26.0, avg_cost=16.0)
        ],
    }


def test_sync_portfolio_aborts_when_t212_fails() -> None:
    settings = Settings(
        store_backend="sqlite",
        sqlite_path=":memory:",
        ibkr_flex_token="token",
        ibkr_flex_query_id="123",
        t212_api_key="key",
        t212_api_secret="secret",
    )
    fake_store = MagicMock()
    ibkr_client = MagicMock()
    ibkr_client.fetch_positions.return_value = [
        PortfolioHolding(ticker="AAPL", quantity=2.0, avg_cost=100.0)
    ]
    t212_client = MagicMock()
    t212_client.fetch_positions.side_effect = Trading212Error("failed")

    with patch("trading_bot.main.Settings.from_env", return_value=settings):
        with patch("trading_bot.main.build_store", return_value=fake_store):
            with patch("trading_bot.main.FlexClient", return_value=ibkr_client):
                with patch(
                    "trading_bot.main.Trading212Client", return_value=t212_client
                ):
                    with patch("trading_bot.main.sync_portfolio") as mock_sync:
                        rc = main(["--sync-portfolio"])

    assert rc == 1
    mock_sync.assert_not_called()


def test_sync_portfolio_aborts_when_ibkr_fails() -> None:
    settings = Settings(
        store_backend="sqlite",
        sqlite_path=":memory:",
        ibkr_flex_token="token",
        ibkr_flex_query_id="123",
        t212_api_key="key",
        t212_api_secret="secret",
    )
    fake_store = MagicMock()
    ibkr_client = MagicMock()
    ibkr_client.fetch_positions.side_effect = FlexError("failed")
    t212_client = MagicMock()

    with patch("trading_bot.main.Settings.from_env", return_value=settings):
        with patch("trading_bot.main.build_store", return_value=fake_store):
            with patch("trading_bot.main.FlexClient", return_value=ibkr_client):
                with patch(
                    "trading_bot.main.Trading212Client", return_value=t212_client
                ) as mock_t212_cls:
                    with patch("trading_bot.main.sync_portfolio") as mock_sync:
                        rc = main(["--sync-portfolio"])

    assert rc == 1
    mock_t212_cls.assert_not_called()
    mock_sync.assert_not_called()
