from __future__ import annotations

import pytest

from trading_bot.adapters.storage.factory import build_store
from trading_bot.adapters.storage.sqlite_store import SqliteStore
from trading_bot.adapters.storage.supabase_store import SupabaseStore
from trading_bot.config import Settings


def test_build_store_defaults_to_sqlite(tmp_path) -> None:
    settings = Settings(sqlite_path=str(tmp_path / "local.db"))
    store = build_store(settings)
    assert isinstance(store, SqliteStore)
    assert (tmp_path / "local.db").exists()


def test_build_store_supabase_requires_credentials() -> None:
    settings = Settings(store_backend="supabase")
    assert build_store(settings) is None


def test_build_store_supabase_with_credentials() -> None:
    settings = Settings(
        store_backend="supabase",
        supabase_url="https://example.supabase.co",
        supabase_secret_key="k",
    )
    store = build_store(settings)
    assert isinstance(store, SupabaseStore)


def test_build_store_rejects_unknown_backend() -> None:
    with pytest.raises(ValueError):
        build_store(Settings(store_backend="unknown"))
