import json

from src.settings import DEFAULT_SETTINGS, load_settings, save_settings


def test_first_run_creates_file_with_defaults(tmp_path):
    path = tmp_path / "sub" / "settings.json"
    assert load_settings(path) == DEFAULT_SETTINGS
    assert json.loads(path.read_text(encoding="utf-8")) == DEFAULT_SETTINGS


def test_defaults_match_previously_hardcoded_values():
    # Existing installs must see identical numbers after the move out of source.
    assert DEFAULT_SETTINGS == {
        "base_money": 0,
        "base_usd_amount": 0,
        "base_usdt_amount": 0,
    }


def test_user_edits_are_respected_and_missing_keys_default(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"base_money": 42, "base_usdt_amount": 1.5}), encoding="utf-8")
    loaded = load_settings(path)
    assert loaded["base_money"] == 42
    assert loaded["base_usdt_amount"] == 1.5
    assert loaded["base_usd_amount"] == DEFAULT_SETTINGS["base_usd_amount"]


def test_corrupt_or_wrong_shape_file_falls_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    for bad in ("{oops", "[1, 2, 3]", ""):
        path.write_text(bad, encoding="utf-8")
        assert load_settings(path) == DEFAULT_SETTINGS


def test_save_then_load_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    save_settings({"base_money": 7.5, "base_usd_amount": 2, "base_usdt_amount": 3}, path)
    assert load_settings(path) == {"base_money": 7.5, "base_usd_amount": 2, "base_usdt_amount": 3}


def test_economy_uses_settings_values(tmp_path, monkeypatch):
    from src import core
    from src.economy import Economy
    from tests.conftest import FakePriceService

    monkeypatch.setattr(core, "PriceService", FakePriceService)
    monkeypatch.setattr(core, "load_settings", lambda: {"base_money": 111, "base_usd_amount": 2, "base_usdt_amount": 3})
    eco = Economy(year="2026", db_path=tmp_path / "e.sqlite3")
    assert (eco._base_money, eco._base_usd_amount, eco._base_usdt_amount) == (111, 2, 3)
