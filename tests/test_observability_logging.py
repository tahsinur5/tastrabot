from __future__ import annotations

import logging

from trading_bot.observability.logging import configure_logging


def test_configure_logging_suppresses_httpx_info_logs() -> None:
    configure_logging("INFO")
    assert logging.getLogger("httpx").level == logging.WARNING
