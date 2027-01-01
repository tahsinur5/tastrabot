from __future__ import annotations

from trading_bot.adapters.storage.sqlite_store import SqliteStore
from trading_bot.adapters.storage.store import Store
from trading_bot.adapters.storage.supabase_store import SupabaseStore
from trading_bot.config import Settings

VALID_STORE_BACKENDS = frozenset({"sqlite", "supabase"})


def build_store(settings: Settings) -> Store | None:
    backend = settings.store_backend.strip().lower()
    if backend == "sqlite":
        return SqliteStore(path=settings.sqlite_path)
    if backend == "supabase":
        if settings.supabase_url and settings.supabase_secret_key:
            return SupabaseStore(
                supabase_url=settings.supabase_url,
                service_role_key=settings.supabase_secret_key,
            )
        return None
    raise ValueError(
        f"Unsupported store backend {settings.store_backend!r}; "
        "expected 'sqlite' or 'supabase'"
    )
