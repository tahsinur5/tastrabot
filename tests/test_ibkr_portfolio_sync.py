from __future__ import annotations

import logging

from trading_bot.services.ibkr_portfolio_sync import sync_portfolio_from_ibkr


class _FakeClient:
    def __init__(self, positions: dict[str, float]) -> None:
        self._positions = positions

    def fetch_positions(self) -> dict[str, float]:
        return dict(self._positions)


class _FakeStore:
    def __init__(self) -> None:
        self.replaced: dict[str, float] | None = None

    def replace_portfolio(self, quantities: dict[str, float]) -> None:
        self.replaced = dict(quantities)


def test_sync_portfolio_from_ibkr_replaces_store(caplog) -> None:
    store = _FakeStore()
    client = _FakeClient({"AAPL": 10.0, "NVDA": 4.0})
    logger = logging.getLogger("test.ibkr_sync")

    with caplog.at_level(logging.INFO, logger="test.ibkr_sync"):
        result = sync_portfolio_from_ibkr(
            store=store,  # type: ignore[arg-type]
            client=client,  # type: ignore[arg-type]
            logger=logger,
        )

    assert result == {"AAPL": 10.0, "NVDA": 4.0}
    assert store.replaced == {"AAPL": 10.0, "NVDA": 4.0}
    assert "ibkr_portfolio_synced" in caplog.text
