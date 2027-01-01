from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass

import httpx

SEND_REQUEST_URL = (
    "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/"
    "SendRequest"
)
GET_STATEMENT_URL = (
    "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/"
    "GetStatement"
)
USER_AGENT = "tastrabot/1.0"

_RETRYABLE_ERROR_CODES = {"1018", "1019"}
_MAX_POLL_ATTEMPTS = 10


class FlexError(RuntimeError):
    pass


@dataclass(frozen=True)
class FlexConfig:
    token: str
    query_id: str
    poll_interval_seconds: float = 5.0
    timeout_seconds: float = 30.0


class FlexClient:
    def __init__(
        self,
        config: FlexConfig,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config = config
        self._sleep = sleep

    def fetch_positions(self) -> dict[str, float]:
        reference_code, statement_url = self._send_request()
        statement_xml = self._get_statement(reference_code, statement_url)
        return parse_open_positions(statement_xml)

    def _send_request(self) -> tuple[str, str]:
        response = self._request(
            SEND_REQUEST_URL,
            {"t": self._config.token, "q": self._config.query_id, "v": "3"},
        )
        root = _parse_xml(response, context="SendRequest")
        status = (root.findtext("Status") or "").strip()
        if status.lower() != "success":
            code = (root.findtext("ErrorCode") or "").strip()
            message = (root.findtext("ErrorMessage") or "unknown error").strip()
            raise FlexError(f"Flex SendRequest failed ({code}): {message}")
        reference = (root.findtext("ReferenceCode") or "").strip()
        if not reference:
            raise FlexError("Flex SendRequest response missing ReferenceCode")
        url = (root.findtext("Url") or GET_STATEMENT_URL).strip()
        return reference, url

    def _get_statement(self, reference_code: str, statement_url: str) -> bytes:
        for attempt in range(_MAX_POLL_ATTEMPTS):
            response = self._request(
                statement_url,
                {
                    "t": self._config.token,
                    "q": reference_code,
                    "v": "3",
                },
            )
            try:
                root = ET.fromstring(response)
            except ET.ParseError as exc:
                raise FlexError("Flex GetStatement returned invalid XML") from exc

            if root.tag == "FlexStatementResponse":
                status = (root.findtext("Status") or "").strip()
                code = (root.findtext("ErrorCode") or "").strip()
                message = (root.findtext("ErrorMessage") or "unknown error").strip()
                if status.lower() == "success":
                    return response
                if code in _RETRYABLE_ERROR_CODES and (
                    attempt < _MAX_POLL_ATTEMPTS - 1
                ):
                    self._sleep(self._config.poll_interval_seconds)
                    continue
                raise FlexError(f"Flex GetStatement failed ({code}): {message}")

            return response
        raise FlexError("Flex statement was not ready in time")

    def _request(self, url: str, params: dict[str, str]) -> bytes:
        try:
            response = httpx.request(
                "GET",
                url,
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=self._config.timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise FlexError(f"Flex request failed: {type(exc).__name__}") from None
        if response.status_code >= 400:
            raise FlexError(f"Flex API returned HTTP {response.status_code}")
        return response.content


def parse_open_positions(statement_xml: bytes | str) -> dict[str, float]:
    try:
        root = ET.fromstring(statement_xml)
    except ET.ParseError as exc:
        raise FlexError("Flex statement is not valid XML") from exc

    positions_element = root.find(".//OpenPositions")
    if positions_element is None:
        raise FlexError(
            "Flex statement has no Open Positions section; "
            "check the Flex Query configuration"
        )

    summary: dict[str, float] = {}
    lots: dict[str, float] = {}
    for row in positions_element.findall("OpenPosition"):
        symbol = (row.attrib.get("symbol") or "").strip().upper()
        if not symbol:
            continue
        asset_category = (row.attrib.get("assetCategory") or "").strip().upper()
        if asset_category and asset_category != "STK":
            continue
        raw_position = (row.attrib.get("position") or "").strip()
        if not raw_position:
            continue
        try:
            quantity = float(raw_position)
        except ValueError:
            continue
        if quantity == 0:
            continue
        level = (row.attrib.get("levelOfDetail") or "").strip().upper()
        if level == "LOT":
            lots[symbol] = lots.get(symbol, 0.0) + quantity
        else:
            summary[symbol] = summary.get(symbol, 0.0) + quantity

    result = dict(lots)
    result.update(summary)
    return {symbol: result[symbol] for symbol in sorted(result)}


def _parse_xml(content: bytes, *, context: str) -> ET.Element:
    try:
        return ET.fromstring(content)
    except ET.ParseError as exc:
        raise FlexError(f"Flex {context} returned invalid XML") from exc
