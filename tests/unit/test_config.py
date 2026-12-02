"""Settings file handling."""

from app.core.config import AppSettings, load_settings, save_settings, settings_path
from app.core.database import server_address


def test_localhost_becomes_the_ipv4_loopback():
    assert server_address(" LocalHost ") == "127.0.0.1"
    assert server_address("127.0.0.1") == "127.0.0.1"
    assert server_address("db.example.test") == "db.example.test"


def test_defaults_when_there_is_no_file():
    assert load_settings() == AppSettings()


def test_settings_survive_a_round_trip():
    settings = AppSettings(
        db_host="localhost", db_port=3307, db_name="other_db", theme="dark",
        idle_lock_minutes=5,
    )
    save_settings(settings)
    assert load_settings() == settings
    assert "password" not in settings_path().read_text(encoding="utf-8").lower()


def test_invalid_values_fall_back_to_defaults(tmp_path):
    path = tmp_path / "config.ini"
    path.write_text(
        "[database]\nport = abc\nname =\n[appearance]\ntheme = pink\n"
        "[security]\nidle_lock_minutes = 0\n", encoding="utf-8",
    )
    assert load_settings(path) == AppSettings()


def test_damaged_file_falls_back_to_defaults(tmp_path):
    path = tmp_path / "config.ini"
    path.write_text("this is not an ini file", encoding="utf-8")
    assert load_settings(path) == AppSettings()
