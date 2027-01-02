from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping

from trading_bot.adapters.storage.store import PortfolioHolding, Store


def merge_holdings(holdings: Iterable[PortfolioHolding]) -> list[PortfolioHolding]:
    quantities: dict[str, float] = {}
    cost_quantities: dict[str, float] = {}
    cost_totals: dict[str, float] = {}
    for holding in holdings:
        ticker = holding.ticker.strip().upper()
        if not ticker:
            continue
        quantity = float(holding.quantity)
        if quantity == 0:
            continue
        quantities[ticker] = quantities.get(ticker, 0.0) + quantity
        if holding.avg_cost is not None:
            cost_totals[ticker] = cost_totals.get(ticker, 0.0) + quantity * float(
                holding.avg_cost
            )
            cost_quantities[ticker] = cost_quantities.get(ticker, 0.0) + quantity

    merged: list[PortfolioHolding] = []
    for ticker in sorted(quantities):
        quantity = quantities[ticker]
        if quantity == 0:
            continue
        cost_quantity = cost_quantities.get(ticker, 0.0)
        avg_cost = cost_totals[ticker] / cost_quantity if cost_quantity != 0 else None
        merged.append(
            PortfolioHolding(ticker=ticker, quantity=quantity, avg_cost=avg_cost)
        )
    return merged


def sync_portfolio(
    *,
    store: Store,
    holdings_by_source: Mapping[str, Iterable[PortfolioHolding]],
    logger: logging.Logger,
) -> list[PortfolioHolding]:
    all_holdings: list[PortfolioHolding] = []
    source_counts: dict[str, int] = {}
    for source, holdings in holdings_by_source.items():
        items = list(holdings)
        source_counts[source] = len(items)
        all_holdings.extend(items)
    merged = merge_holdings(all_holdings)
    store.replace_portfolio(merged)
    logger.info(
        "portfolio_synced",
        extra={
            "position_count": len(merged),
            "symbols": [holding.ticker for holding in merged],
            "sources": source_counts,
        },
    )
    return merged
