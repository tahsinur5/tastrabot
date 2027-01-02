from __future__ import annotations

import xml.etree.ElementTree as ET
from unittest.mock import patch

import httpx
import pytest

from trading_bot.adapters.storage.store import PortfolioHolding
from trading_bot.broker.flex import (
    FlexClient,
    FlexConfig,
    FlexError,
    parse_open_positions,
)

_SEND_SUCCESS = b"""<?xml version="1.0" encoding="UTF-8"?>
<FlexStatementResponse timestamp="02 January, 2027 10:00 AM EST">
  <Status>Success</Status>
  <ReferenceCode>1234567890</ReferenceCode>
  <Url>https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/GetStatement</Url>
</FlexStatementResponse>
"""

_IN_PROGRESS = b"""<?xml version="1.0" encoding="UTF-8"?>
<FlexStatementResponse timestamp="02 January, 2027 10:00 AM EST">
  <Status>Fail</Status>
  <ErrorCode>1019</ErrorCode>
  <ErrorMessage>Statement generation in progress. Please try again shortly.</ErrorMessage>
</FlexStatementResponse>
"""

_STATEMENT = b"""<?xml version="1.0" encoding="UTF-8"?>
<FlexQueryResponse queryName="tastrabot" type="AF">
  <FlexStatements count="1">
    <FlexStatement accountId="U1234567">
      <OpenPositions>
        <OpenPosition symbol="AAPL" assetCategory="STK" position="10" costBasisPrice="150.25" levelOfDetail="SUMMARY" />
        <OpenPosition symbol="NVDA" assetCategory="STK" position="2.5" costBasisPrice="100" levelOfDetail="LOT" />
        <OpenPosition symbol="NVDA" assetCategory="STK" position="1.5" costBasisPrice="200" levelOfDetail="LOT" />
        <OpenPosition symbol="MSFT" assetCategory="OPT" position="1" />
        <OpenPosition symbol="TSLA" assetCategory="STK" position="0" />
      </OpenPositions>
    </FlexStatement>
  </FlexStatements>
</FlexQueryResponse>
"""


def test_parse_open_positions_prefers_summary_and_sums_lots() -> None:
    assert parse_open_positions(_STATEMENT) == [
        PortfolioHolding(ticker="AAPL", quantity=10.0, avg_cost=150.25),
        PortfolioHolding(ticker="NVDA", quantity=4.0, avg_cost=137.5),
    ]


def test_parse_open_positions_uses_cost_basis_money_fallback() -> None:
    xml = b"""<FlexQueryResponse><FlexStatements><FlexStatement>
      <OpenPositions>
        <OpenPosition symbol="AAPL" assetCategory="STK" position="4"
          costBasisMoney="640" levelOfDetail="SUMMARY" />
      </OpenPositions>
    </FlexStatement></FlexStatements></FlexQueryResponse>"""
    assert parse_open_positions(xml) == [
        PortfolioHolding(ticker="AAPL", quantity=4.0, avg_cost=160.0)
    ]


def test_parse_open_positions_requires_open_positions_section() -> None:
    with pytest.raises(FlexError, match="Open Positions"):
        parse_open_positions(
            b"<FlexQueryResponse><FlexStatements /></FlexQueryResponse>"
        )


def test_fetch_positions_polls_until_ready() -> None:
    captured: list[tuple[str, dict[str, str], dict[str, str]]] = []
    responses = [
        _SEND_SUCCESS,
        _IN_PROGRESS,
        _STATEMENT,
    ]
    sleeps: list[float] = []

    def fake_request(method, url, params=None, headers=None, **kwargs):
        captured.append((url, dict(params or {}), dict(headers or {})))
        body = responses.pop(0)
        return httpx.Response(200, content=body, request=httpx.Request(method, url))

    config = FlexConfig(
        token="secret-token",
        query_id="999",
        poll_interval_seconds=7.0,
    )
    with patch("trading_bot.broker.flex.httpx.request", fake_request):
        client = FlexClient(config, sleep=sleeps.append)
        positions = client.fetch_positions()

    assert positions == [
        PortfolioHolding(ticker="AAPL", quantity=10.0, avg_cost=150.25),
        PortfolioHolding(ticker="NVDA", quantity=4.0, avg_cost=137.5),
    ]
    assert sleeps == [7.0]
    assert captured[0][1] == {"t": "secret-token", "q": "999", "v": "3"}
    assert captured[0][2]["User-Agent"] == "tastrabot/1.0"
    assert captured[1][1] == {"t": "secret-token", "q": "1234567890", "v": "3"}


def test_fetch_positions_does_not_leak_token_on_http_error() -> None:
    def fake_request(method, url, params=None, **kwargs):
        request = httpx.Request(method, url, params=params)
        return httpx.Response(500, content=b"error", request=request)

    with patch("trading_bot.broker.flex.httpx.request", fake_request):
        client = FlexClient(FlexConfig(token="super-secret", query_id="999"))
        with pytest.raises(FlexError) as exc_info:
            client.fetch_positions()

    assert "super-secret" not in str(exc_info.value)


def test_parse_open_positions_handles_xml_namespace() -> None:
    statement = ET.Element("FlexQueryResponse")
    statements = ET.SubElement(statement, "FlexStatements")
    flex_statement = ET.SubElement(statements, "FlexStatement")
    positions = ET.SubElement(flex_statement, "OpenPositions")
    ET.SubElement(
        positions,
        "OpenPosition",
        symbol="aapl",
        assetCategory="STK",
        position="3",
    )
    xml = ET.tostring(statement)
    assert parse_open_positions(xml) == [
        PortfolioHolding(ticker="AAPL", quantity=3.0, avg_cost=None)
    ]
