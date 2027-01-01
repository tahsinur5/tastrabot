from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

import httpx

from trading_bot.adapters.prices.models import Quote
from trading_bot.adapters.prices.provider import PriceProvider

_CHART_BASE_URL = "https://query2.finance.yahoo.com/v8/finance/chart/"
_USER_AGENT = "Mozilla/5.0"


class YahooQuoteProvider(PriceProvider):
    name = "yahoo"

    def get_quotes(self, symbols: list[str]) -> list[Quote]:
        quotes: list[Quote] = []
        for symbol in _normalize_symbols(symbols):
            quote = self._get_quote(symbol)
            if quote is not None:
                quotes.append(quote)
        return quotes

    def _get_quote(self, symbol: str) -> Quote | None:
        url, params = _build_chart_request(symbol)
        response = httpx.request(
            "GET",
            url,
            params=params,
            headers={"User-Agent": _USER_AGENT},
            timeout=20,
        )
        response.raise_for_status()
        raw = response.content

        decoded = json.loads(raw.decode("utf-8")) if raw else {}
        result = (
            decoded.get("chart", {}).get("result")
            if isinstance(decoded, dict)
            else None
        )
        if not isinstance(result, list) or not result:
            return None
        return _row_to_quote(result[0], fallback_symbol=symbol)


def _build_chart_request(symbol: str) -> tuple[str, dict[str, str]]:
    return f"{_CHART_BASE_URL}{quote(symbol, safe='')}", {
        "range": "1d",
        "interval": "1d",
    }


def _normalize_symbols(symbols: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for s in symbols:
        sym = s.strip().upper()
        if not sym:
            continue
        if sym in seen:
            continue
        seen.add(sym)
        out.append(sym)
    return out


def _row_to_quote(row: Any, *, fallback_symbol: str) -> Quote | None:
    if not isinstance(row, dict):
        return None
    meta = row.get("meta")
    if not isinstance(meta, dict):
        return None
    symbol = meta.get("symbol") or fallback_symbol
    price = meta.get("regularMarketPrice")
    prev_close = meta.get("chartPreviousClose")
    if prev_close in (None, ""):
        prev_close = meta.get("previousClose")
    ts = meta.get("regularMarketTime")
    if not symbol or price in (None, "") or ts in (None, ""):
        return None
    asof = datetime.fromtimestamp(int(ts), tz=UTC)
    return Quote(
        symbol=str(symbol).upper(),
        price=float(price),
        prev_close=None if prev_close in (None, "") else float(prev_close),
        asof=asof,
        provider="yahoo",
    )
