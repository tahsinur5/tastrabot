from trading_bot.config import Settings


def test_settings_defaults() -> None:
    s = Settings.from_env({})
    assert s.tz == "America/New_York"
    assert s.poll_interval_seconds == 300
    assert s.store_backend == "sqlite"
    assert s.sqlite_path == "data/tastrabot.db"


def test_settings_parses_ints() -> None:
    s = Settings.from_env({"POLL_INTERVAL_SECONDS": "123"})
    assert s.poll_interval_seconds == 123


def test_settings_parses_storage_env() -> None:
    s = Settings.from_env(
        {"STORE_BACKEND": "Supabase", "SQLITE_PATH": "/tmp/custom.db"}
    )
    assert s.store_backend == "supabase"
    assert s.sqlite_path == "/tmp/custom.db"


def test_settings_parses_trading212_env() -> None:
    s = Settings.from_env(
        {
            "T212_API_KEY": "key",
            "T212_API_SECRET": "secret",
            "T212_SYMBOL_MAP": "SPYLa_EQ=SPYL.AS, 4GLDd_EQ=4GLD.DE",
        }
    )
    assert s.t212_api_key == "key"
    assert s.t212_api_secret == "secret"
    assert s.t212_symbol_map == {
        "SPYLA_EQ": "SPYL.AS",
        "4GLDD_EQ": "4GLD.DE",
    }
