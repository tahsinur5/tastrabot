from __future__ import annotations

import logging

from trading_bot.adapters.storage.store import PortfolioHolding
from trading_bot.services.portfolio_sync import merge_holdings, sync_portfolio


class _FakeStore:
    def __init__(self) -> None:
        self.replaced: list[PortfolioHolding] | None = None

    def replace_portfolio(self, holdings: list[PortfolioHolding]) -> None:
        self.replaced = list(holdings)


def test_merge_holdings_sums_quantities_and_weighted_avg_cost() -> None:
    merged = merge_holdings(
        [
            PortfolioHolding(ticker="aapl", quantity=2.0, avg_cost=100.0),
            PortfolioHolding(ticker="AAPL", quantity=3.0, avg_cost=150.0),
            PortfolioHolding(ticker="NVDA", quantity=4.0),
        ]
    )
    assert merged == [
        PortfolioHolding(ticker="AAPL", quantity=5.0, avg_cost=130.0),
        PortfolioHolding(ticker="NVDA", quantity=4.0, avg_cost=None),
    ]


def test_merge_holdings_ignores_missing_cost_when_weighting() -> None:
    merged = merge_holdings(
        [
            PortfolioHolding(ticker="AAPL", quantity=2.0, avg_cost=100.0),
            PortfolioHolding(ticker="AAPL", quantity=2.0, avg_cost=None),
        ]
    )
    assert merged == [PortfolioHolding(ticker="AAPL", quantity=4.0, avg_cost=100.0)]


def test_sync_portfolio_replaces_store_and_logs_sources(caplog) -> None:
    store = _FakeStore()
    logger = logging.getLogger("test.portfolio_sync")

    with caplog.at_level(logging.INFO, logger="test.portfolio_sync"):
        result = sync_portfolio(
            store=store,  # type: ignore[arg-type]
            holdings_by_source={
                "ibkr": [PortfolioHolding(ticker="AAPL", quantity=2.0, avg_cost=100.0)],
                "trading212": [
                    PortfolioHolding(ticker="AAPL", quantity=1.0, avg_cost=130.0),
                    PortfolioHolding(ticker="SPYL.AS", quantity=26.0, avg_cost=16.0),
                ],
            },
            logger=logger,
        )

    assert result == [
        PortfolioHolding(ticker="AAPL", quantity=3.0, avg_cost=110.0),
        PortfolioHolding(ticker="SPYL.AS", quantity=26.0, avg_cost=16.0),
    ]
    assert store.replaced == result
    assert "portfolio_synced" in caplog.text
