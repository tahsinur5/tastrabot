from __future__ import annotations

from unittest.mock import MagicMock, patch

from trading_bot.config import Settings
from trading_bot.main import main


def test_sync_ibkr_requires_flex_config() -> None:
    settings = Settings(store_backend="sqlite", sqlite_path=":memory:")
    fake_store = MagicMock()
    with patch("trading_bot.main.Settings.from_env", return_value=settings):
        with patch("trading_bot.main.build_store", return_value=fake_store):
            rc = main(["--sync-ibkr"])
    assert rc == 2


def test_sync_ibkr_runs_sync_with_flex_credentials() -> None:
    settings = Settings(
        store_backend="sqlite",
        sqlite_path=":memory:",
        ibkr_flex_token="token",
        ibkr_flex_query_id="123",
    )
    fake_store = MagicMock()
    with patch("trading_bot.main.Settings.from_env", return_value=settings):
        with patch("trading_bot.main.build_store", return_value=fake_store):
            with patch("trading_bot.main.sync_portfolio_from_ibkr") as mock_sync:
                mock_sync.return_value = {"AAPL": 1.0}
                rc = main(["--sync-ibkr"])
    assert rc == 0
    mock_sync.assert_called_once()
