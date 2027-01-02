from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from trading_bot.adapters.storage.store import PortfolioHolding

POSITIONS_URL = "https://live.trading212.com/api/v0/equity/positions"
USER_AGENT = "tastrabot/1.0"
_US_SUFFIX = "_US_EQ"


class Trading212Error(RuntimeError):
    pass


@dataclass(frozen=True)
class Trading212Config:
    api_key: str
    api_secret: str
    symbol_map: dict[str, str] = field(default_factory=dict)
    timeout_seconds: float = 30.0


class Trading212Client:
    def __init__(self, config: Trading212Config) -> None:
        self._config = config

    def fetch_positions(self) -> list[PortfolioHolding]:
        try:
            response = httpx.request(
                "GET",
                POSITIONS_URL,
                auth=(self._config.api_key, self._config.api_secret),
                headers={"User-Agent": USER_AGENT},
                timeout=self._config.timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise Trading212Error(
                f"Trading 212 request failed: {type(exc).__name__}"
            ) from None
        if response.status_code >= 400:
            raise Trading212Error(
                f"Trading 212 API returned HTTP {response.status_code}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise Trading212Error("Trading 212 API returned invalid JSON") from exc
        if not isinstance(payload, list):
            raise Trading212Error("Trading 212 API returned unexpected payload")
        return parse_positions(payload, symbol_map=self._config.symbol_map)


def parse_positions(
    payload: list[Any],
    *,
    symbol_map: dict[str, str] | None = None,
) -> list[PortfolioHolding]:
    normalized_map = {
        str(key).strip().upper(): str(value).strip().upper()
        for key, value in (symbol_map or {}).items()
        if str(key).strip() and str(value).strip()
    }
    holdings: list[PortfolioHolding] = []
    for row in payload:
        if not isinstance(row, dict):
            continue
        instrument = row.get("instrument")
        if not isinstance(instrument, dict):
            continue
        raw_ticker = str(instrument.get("ticker") or "").strip()
        if not raw_ticker:
            continue
        ticker = resolve_t212_symbol(raw_ticker, normalized_map)
        quantity = _to_float(row.get("quantity"))
        if quantity is None or quantity == 0:
            continue
        avg_cost = _to_float(row.get("averagePricePaid"))
        holdings.append(
            PortfolioHolding(ticker=ticker, quantity=quantity, avg_cost=avg_cost)
        )
    return sorted(holdings, key=lambda holding: holding.ticker)


def resolve_t212_symbol(
    raw_ticker: str,
    symbol_map: dict[str, str] | None = None,
) -> str:
    ticker = raw_ticker.strip()
    normalized = ticker.upper()
    if normalized.endswith(_US_SUFFIX):
        return normalized[: -len(_US_SUFFIX)]
    mapped = (symbol_map or {}).get(normalized)
    if mapped:
        return mapped.strip().upper()
    return normalized


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
