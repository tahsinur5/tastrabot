from __future__ import annotations

import logging

from trading_bot.adapters.storage.store import PortfolioHolding
from trading_bot.services.ibkr_portfolio_sync import sync_portfolio_from_ibkr


class _FakeClient:
    def __init__(self, positions: list[PortfolioHolding]) -> None:
        self._positions = positions

    def fetch_positions(self) -> list[PortfolioHolding]:
        return list(self._positions)


class _FakeStore:
    def __init__(self) -> None:
        self.replaced: list[PortfolioHolding] | None = None

    def replace_portfolio(self, holdings: list[PortfolioHolding]) -> None:
        self.replaced = list(holdings)


def test_sync_portfolio_from_ibkr_replaces_store(caplog) -> None:
    store = _FakeStore()
    holdings = [
        PortfolioHolding(ticker="AAPL", quantity=10.0, avg_cost=123.45),
        PortfolioHolding(ticker="NVDA", quantity=4.0),
    ]
    client = _FakeClient(holdings)
    logger = logging.getLogger("test.ibkr_sync")

    with caplog.at_level(logging.INFO, logger="test.ibkr_sync"):
        result = sync_portfolio_from_ibkr(
            store=store,  # type: ignore[arg-type]
            client=client,  # type: ignore[arg-type]
            logger=logger,
        )

    assert result == holdings
    assert store.replaced == holdings
    assert "ibkr_portfolio_synced" in caplog.text
