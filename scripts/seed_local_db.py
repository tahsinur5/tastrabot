#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sqlite3
from pathlib import Path

from trading_bot.adapters.storage.sqlite_store import SqliteStore

DEFAULT_DB_PATH = os.environ.get("SQLITE_PATH", "data/tastrabot.db")


def _parse_ticker_value(raw: str, *, label: str) -> tuple[str, str | None]:
    ticker, sep, value = raw.partition("=")
    ticker = ticker.strip().upper()
    if not ticker:
        raise ValueError(f"Invalid {label} entry: {raw!r}")
    if not sep:
        return ticker, None
    value = value.strip()
    if not value:
        raise ValueError(f"Invalid {label} entry: {raw!r}")
    return ticker, value


def _seed(
    db_path: Path,
    *,
    portfolio: list[str],
    wishlist: list[str],
) -> None:
    SqliteStore(path=str(db_path))

    conn = sqlite3.connect(db_path)
    try:
        for raw in portfolio:
            ticker, value = _parse_ticker_value(raw, label="portfolio")
            quantity = float(value) if value is not None else 0.0
            conn.execute(
                "INSERT INTO portfolio (ticker, quantity, enabled) "
                "VALUES (?, ?, 1) "
                "ON CONFLICT(ticker) DO UPDATE SET "
                "quantity = excluded.quantity, enabled = 1",
                (ticker, quantity),
            )
        for raw in wishlist:
            ticker, value = _parse_ticker_value(raw, label="wishlist")
            target_price = float(value) if value is not None else None
            conn.execute(
                "INSERT INTO wishlist (ticker, target_price, enabled) "
                "VALUES (?, ?, 1) "
                "ON CONFLICT(ticker) DO UPDATE SET "
                "target_price = excluded.target_price, enabled = 1",
                (ticker, target_price),
            )
        conn.commit()
    finally:
        conn.close()


def _print_rows(db_path: Path) -> None:
    conn = sqlite3.connect(db_path)
    try:
        portfolio = conn.execute(
            "SELECT ticker, quantity FROM portfolio WHERE enabled = 1 "
            "ORDER BY ticker"
        ).fetchall()
        wishlist = conn.execute(
            "SELECT ticker, target_price FROM wishlist WHERE enabled = 1 "
            "ORDER BY ticker"
        ).fetchall()
    finally:
        conn.close()

    print(f"Database: {db_path}")
    if portfolio:
        print("Portfolio:")
        for ticker, quantity in portfolio:
            print(f"- {ticker}: qty={quantity:g}")
    else:
        print("Portfolio: (empty)")
    if wishlist:
        print("Wishlist:")
        for ticker, target_price in wishlist:
            target = "n/a" if target_price is None else f"{target_price:g}"
            print(f"- {ticker}: target={target}")
    else:
        print("Wishlist: (empty)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Seed portfolio and wishlist tickers in the local SQLite DB."
    )
    parser.add_argument(
        "--db",
        default=DEFAULT_DB_PATH,
        help=f"SQLite database path (default: {DEFAULT_DB_PATH})",
    )
    parser.add_argument(
        "--portfolio",
        action="append",
        default=[],
        metavar="TICKER[=QTY]",
        help="Add/update a portfolio ticker (repeatable). QTY defaults to 0.",
    )
    parser.add_argument(
        "--wishlist",
        action="append",
        default=[],
        metavar="TICKER[=TARGET]",
        help="Add/update a wishlist ticker (repeatable). TARGET is optional.",
    )
    args = parser.parse_args(argv)

    db_path = Path(args.db)
    try:
        _seed(db_path, portfolio=args.portfolio, wishlist=args.wishlist)
    except ValueError as e:
        parser.error(str(e))
    _print_rows(db_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
