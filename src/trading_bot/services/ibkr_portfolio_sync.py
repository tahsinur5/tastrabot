from __future__ import annotations

import logging

from trading_bot.adapters.storage.store import PortfolioHolding, Store
from trading_bot.broker.flex import FlexClient


def sync_portfolio_from_ibkr(
    *,
    store: Store,
    client: FlexClient,
    logger: logging.Logger,
) -> list[PortfolioHolding]:
    holdings = client.fetch_positions()
    store.replace_portfolio(holdings)
    logger.info(
        "ibkr_portfolio_synced",
        extra={
            "position_count": len(holdings),
            "symbols": sorted(holding.ticker for holding in holdings),
        },
    )
    return holdings
