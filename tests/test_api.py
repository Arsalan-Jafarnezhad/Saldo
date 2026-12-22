"""Smoke tests for the PyWebView-facing Python API (no native window needed)."""

from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
import sys
from types import SimpleNamespace
from pathlib import Path
import zipfile

from src import core
from src.backend.api import EconomyAPI
from tests.conftest import TEST_SETTINGS, FakePriceService


def make_api(tmp_path, monkeypatch, *, settings_path=None):
    monkeypatch.setattr(core, "PriceService", FakePriceService)
    if settings_path is not None:
        settings_path = Path(settings_path)
        settings_path.write_text(json.dumps(TEST_SETTINGS), encoding="utf-8")
        monkeypatch.setattr(
            core,
            "load_settings",
            lambda path=None: json.loads(Path(path).read_text(encoding="utf-8")) if path is not None else dict(TEST_SETTINGS),
        )
    else:
        monkeypatch.setattr(core, "load_settings", lambda: dict(TEST_SETTINGS))
    options = {"db_path": tmp_path / "api.sqlite3"}
    if settings_path is not None:
        options["settings_path"] = settings_path
    return EconomyAPI(year="2026", **options)


def test_api_returns_dashboard_state_and_people(tmp_path, monkeypatch):
    api = make_api(tmp_path, monkeypatch)
    try:
        person = api.add_user("  Alex   Smith ")
        assert person["ok"] is True
        api.add_transaction({
            "amount": "1,500,000", "type": "income", "date": "2026-01-10",
            "user_id": person["data"]["id"], "reason": "Salary",
        })
        result = api.get_state("2026")
        assert result["ok"] is True
        data = result["data"]
        assert data["dashboard"]["cash_flow"] == 1_500_000
        assert data["transactions"][0]["person"] == "Alex Smith"
        assert data["users"] == [
            {
                "id": person["data"]["id"],
                "name": "Alex Smith",
                "contact_type": 1,
            }
        ]
        assert len(data["dashboard"]["monthly"]) == 12
    finally:
        api._shutdown()
        api.economy.db.close()


def test_api_saves_contact_category_and_rejects_unknown_values(tmp_path, monkeypatch):
    api = make_api(tmp_path, monkeypatch)
    try:
        organization = api.add_user("Telecom", contact_type=2)
        one_time = api.add_user("Passenger", contact_type=3)

        assert organization["ok"] is True
        assert organization["data"]["contact_type"] == 2
        assert one_time["data"]["contact_type"] == 3
        assert api.add_user("Unknown", contact_type=9)["ok"] is False

        contacts = api.get_state("2026")["data"]["users"]
        assert {item["name"]: item["contact_type"] for item in contacts} == {
            "Telecom": 2,
            "Passenger": 3,
        }
    finally:
        api._shutdown()
        api.economy.db.close()


def test_api_database_connection_can_be_used_by_bridge_worker_threads(tmp_path, monkeypatch):
    api = make_api(tmp_path, monkeypatch)
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            result = executor.submit(api.get_state, "2026").result()
        assert result["ok"] is True
    finally:
        api._shutdown()
        api.economy.db.close()


def test_api_validates_invalid_transactions(tmp_path, monkeypatch):
    api = make_api(tmp_path, monkeypatch)
    try:
        result = api.add_transaction({"amount": "not-a-number", "type": "expense", "date": "2026-01-01"})
        assert result["ok"] is False
        assert "amount" in result["error"].lower()
        assert api.get_state("2026")["data"]["transactions"] == []
    finally:
        api._shutdown()
        api.economy.db.close()


def test_asset_transactions_are_excluded_from_cash_flow(tmp_path, monkeypatch):
    api = make_api(tmp_path, monkeypatch)
    try:
        api.add_transaction({
            "amount": "700000", "type": "expense", "date": "2026-01-02",
            "asset_type": "USDT", "asset_quantity": "7",
        })
        state = api.get_state("2026")["data"]
        assert state["dashboard"]["cash_flow"] == 0
        assert state["overview"]["tracked_usdt"] == 7
    finally:
        api._shutdown()
        api.economy.db.close()


def test_year_selector_only_exposes_years_with_transactions(tmp_path, monkeypatch):
    api = make_api(tmp_path, monkeypatch)
    try:
        api.add_transaction({"amount": 100, "type": "income", "date": "2024-03-01"})
        api.add_transaction({"amount": 200, "type": "expense", "date": "2026-04-01"})

        state = api.get_state("2025")["data"]
        assert state["app"]["available_years"] == ["2026", "2024"]
        assert state["app"]["year"] == "2026"

        historical_state = api.get_state("2024")["data"]
        assert historical_state["app"]["year"] == "2024"
    finally:
        api._shutdown()
        api.economy.db.close()


def test_empty_database_uses_only_the_current_year(tmp_path, monkeypatch):
    from datetime import date

    api = make_api(tmp_path, monkeypatch)
    try:
        state = api.get_state("1900")["data"]
        current_year = str(date.today().year)
        assert state["app"]["available_years"] == [current_year]
        assert state["app"]["year"] == current_year
    finally:
        api._shutdown()
        api.economy.db.close()



def test_api_backup_database_uses_save_dialog_and_returns_verified_archive(tmp_path, monkeypatch):
    api = make_api(tmp_path, monkeypatch)
    destination = tmp_path / "from-dialog.zip"

    class FakeWindow:
        def create_file_dialog(self, dialog_type, **kwargs):
            assert dialog_type == "save"
            assert kwargs["save_filename"].endswith(".zip")
            return [str(destination)]

    fake_webview = SimpleNamespace(
        FileDialog=SimpleNamespace(SAVE="save"),
        SAVE_DIALOG="save-legacy",
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    api._attach_window(FakeWindow())
    try:
        api.add_user("API Backup Contact")
        result = api.backup_database()
        assert result["ok"] is True
        assert result["data"]["filename"] == destination.name
        with zipfile.ZipFile(destination) as archive:
            db_path = tmp_path / "from-backup.sqlite3"
            db_path.write_bytes(archive.read("database.sqlite3"))
            snapshot = sqlite3.connect(db_path)
            try:
                assert snapshot.execute("SELECT name FROM users").fetchone()[0] == "API Backup Contact"
            finally:
                snapshot.close()
    finally:
        api._shutdown()


def test_api_backup_database_reports_cancelled_dialog(tmp_path, monkeypatch):
    api = make_api(tmp_path, monkeypatch)
    fake_webview = SimpleNamespace(FileDialog=SimpleNamespace(SAVE="save"), SAVE_DIALOG="legacy")
    monkeypatch.setitem(sys.modules, "webview", fake_webview)

    class FakeWindow:
        def create_file_dialog(self, *args, **kwargs):
            return None

    api._attach_window(FakeWindow())
    try:
        result = api.backup_database()
        assert result["ok"] is True
        assert result["data"] is None
        assert result["message"] == "Backup cancelled."
    finally:
        api._shutdown()


def test_api_inspects_backup_and_restores_only_after_confirmation(tmp_path, monkeypatch):
    settings_path = tmp_path / "settings.json"
    api = make_api(tmp_path, monkeypatch, settings_path=settings_path)
    destination = tmp_path / "api-backup.zip"
    api.add_user("Before Restore")
    api.add_transaction({"amount": 31, "type": "income", "date": "2026-02-01"})
    api.application.create_backup_archive(destination)
    api.add_user("After Backup")

    class FakeWindow:
        def create_file_dialog(self, dialog_type, **kwargs):
            assert dialog_type == "open"
            assert kwargs["allow_multiple"] is False
            return [str(destination)]

    fake_webview = SimpleNamespace(
        FileDialog=SimpleNamespace(OPEN="open"),
        OPEN_DIALOG="open-legacy",
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    api._attach_window(FakeWindow())
    try:
        inspection = api.inspect_backup()
        assert inspection["ok"] is True
        assert inspection["data"]["contact_count"] == 1
        assert inspection["data"]["transaction_count"] == 1

        restored = api.restore_backup(inspection["data"]["restore_id"])
        assert restored["ok"] is True
        state = api.get_state("2026")["data"]
        assert [item["name"] for item in state["users"]] == ["Before Restore"]
        assert len(state["transactions"]) == 1
    finally:
        api._shutdown()


def test_api_rejects_expired_or_changed_backup_inspection(tmp_path, monkeypatch):
    settings_path = tmp_path / "settings.json"
    api = make_api(tmp_path, monkeypatch, settings_path=settings_path)
    destination = tmp_path / "api-backup.zip"
    api.application.create_backup_archive(destination)

    class FakeWindow:
        def create_file_dialog(self, dialog_type, **kwargs):
            return [str(destination)]

    fake_webview = SimpleNamespace(
        FileDialog=SimpleNamespace(OPEN="open"),
        OPEN_DIALOG="open-legacy",
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    api._attach_window(FakeWindow())
    try:
        assert api.restore_backup("not-a-current-token")["ok"] is False
        inspection = api.inspect_backup()
        assert inspection["ok"] is True
        destination.write_bytes(destination.read_bytes() + b"changed")
        result = api.restore_backup(inspection["data"]["restore_id"])
        assert result["ok"] is False
        assert "changed after validation" in result["error"]
    finally:
        api._shutdown()


def test_api_restore_preview_expires_after_ten_minutes(tmp_path, monkeypatch):
    from src.backend import api as api_module

    settings_path = tmp_path / "settings.json"
    api = make_api(tmp_path, monkeypatch, settings_path=settings_path)
    destination = tmp_path / "api-backup.zip"
    api.application.create_backup_archive(destination)

    class FakeWindow:
        def create_file_dialog(self, dialog_type, **kwargs):
            return [str(destination)]

    fake_webview = SimpleNamespace(
        FileDialog=SimpleNamespace(OPEN="open"),
        OPEN_DIALOG="open-legacy",
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    api._attach_window(FakeWindow())
    monkeypatch.setattr(api_module.time, "monotonic", lambda: 100.0)
    try:
        inspection = api.inspect_backup()
        assert inspection["ok"] is True
        assert "archive_sha256" not in inspection["data"]
        monkeypatch.setattr(api_module.time, "monotonic", lambda: 100.0 + 600.0)
        result = api.restore_backup(inspection["data"]["restore_id"])
        assert result["ok"] is False
        assert "expired" in result["error"]
    finally:
        api._shutdown()


def test_api_encrypted_backup_inspection_and_restore_cleans_private_stage(tmp_path, monkeypatch):
    settings_path = tmp_path / "settings.json"
    api = make_api(tmp_path, monkeypatch, settings_path=settings_path)
    destination = tmp_path / "api-backup.sbackup"
    password = "correct horse battery staple"
    try:
        contact = api.add_user("Before Encrypted Restore")
        api.add_transaction({
            "amount": 73,
            "type": "income",
            "date": "2026-10-10",
            "user_id": contact["data"]["id"],
        })
        api.application.create_encrypted_backup_archive(destination, password)
        api.add_user("After Encrypted Backup")

        class FakeWindow:
            def create_file_dialog(self, dialog_type, **kwargs):
                assert dialog_type == "open"
                assert "*.sbackup" in kwargs["file_types"][0]
                return [str(destination)]

        fake_webview = SimpleNamespace(
            FileDialog=SimpleNamespace(OPEN="open"),
            OPEN_DIALOG="open-legacy",
        )
        monkeypatch.setitem(sys.modules, "webview", fake_webview)
        api._attach_window(FakeWindow())

        selected = api.inspect_backup()
        assert selected["ok"] is True
        assert selected["data"]["requires_password"] is True
        assert selected["data"]["filename"] == destination.name

        incorrect = api.inspect_backup("incorrect horse battery staple")
        assert incorrect["ok"] is False
        assert "password is incorrect" in incorrect["error"].lower()
        assert api._selected_encrypted_restore is not None

        inspection = api.inspect_backup(password)
        assert inspection["ok"] is True
        assert inspection["data"]["filename"] == destination.name
        assert inspection["data"]["contact_count"] == 1
        assert inspection["data"]["transaction_count"] == 1
        assert "password" not in api._pending_restore
        temporary = api._pending_restore["temp_dir"]
        staged_path = api._pending_restore["path"]
        assert staged_path.is_file()

        restored = api.restore_backup(inspection["data"]["restore_id"])
        assert restored["ok"] is True
        assert not staged_path.exists()
        state = api.get_state("2026")["data"]
        assert [user["name"] for user in state["users"]] == ["Before Encrypted Restore"]
        # TemporaryDirectory.cleanup() is idempotent and removes the private folder.
        assert not Path(temporary.name).exists()
    finally:
        api._shutdown()


def test_encrypted_restore_limits_password_attempts_to_five_per_selection(tmp_path, monkeypatch):
    api = make_api(tmp_path, monkeypatch)
    archive = tmp_path / "attempt-limited.sbackup"
    api.application.create_encrypted_backup_archive(archive, "correct horse battery staple")

    class FakeWindow:
        def create_file_dialog(self, dialog_type, **kwargs):
            return [str(archive)]

    fake_webview = SimpleNamespace(
        FileDialog=SimpleNamespace(OPEN="open"),
        OPEN_DIALOG="open-legacy",
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    api._attach_window(FakeWindow())
    try:
        assert api.inspect_backup()["data"]["requires_password"] is True
        for attempt in range(5):
            response = api.inspect_backup("incorrect horse battery staple")
            assert response["ok"] is False
            if attempt < 4:
                assert api._selected_encrypted_restore is not None
        assert api._selected_encrypted_restore is None
        rejected = api.inspect_backup("correct horse battery staple")
        assert rejected["ok"] is False
        assert "select an encrypted backup" in rejected["error"].lower()
    finally:
        api._shutdown()


def test_api_cancel_encrypted_backup_selection_discards_selection(tmp_path, monkeypatch):
    api = make_api(tmp_path, monkeypatch)
    archive = tmp_path / "cancel-me.sbackup"
    api.application.create_encrypted_backup_archive(archive, "correct horse battery staple")

    class FakeWindow:
        def create_file_dialog(self, dialog_type, **kwargs):
            return [str(archive)]

    fake_webview = SimpleNamespace(
        FileDialog=SimpleNamespace(OPEN="open"),
        OPEN_DIALOG="open-legacy",
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    api._attach_window(FakeWindow())
    try:
        selected = api.inspect_backup()
        assert selected["ok"] is True
        assert api._selected_encrypted_restore is not None
        cancelled = api.cancel_restore_preview()
        assert cancelled["ok"] is True
        assert api._selected_encrypted_restore is None
        assert api._pending_restore is None
    finally:
        api._shutdown()


def test_api_encrypted_backup_uses_native_save_dialog_and_suffix(tmp_path, monkeypatch):
    api = make_api(tmp_path, monkeypatch)
    selected_path = tmp_path / "user-selected-name"

    class FakeWindow:
        def create_file_dialog(self, dialog_type, **kwargs):
            assert dialog_type == "save"
            assert kwargs["save_filename"].endswith(".sbackup")
            assert "*.sbackup" in kwargs["file_types"][0]
            return [str(selected_path)]

    fake_webview = SimpleNamespace(
        FileDialog=SimpleNamespace(SAVE="save"),
        SAVE_DIALOG="save-legacy",
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    api._attach_window(FakeWindow())
    try:
        api.add_user("Encrypted API Backup Contact")
        result = api.backup_encrypted_database("correct horse battery staple")
        assert result["ok"] is True
        assert result["data"]["filename"] == "user-selected-name.sbackup"
        destination = tmp_path / "user-selected-name.sbackup"
        assert destination.is_file()
        assert api.application.is_encrypted_backup_archive(destination)
    finally:
        api._shutdown()


def test_wrong_restore_token_does_not_consume_valid_inspection(tmp_path, monkeypatch):
    settings_path = tmp_path / "settings.json"
    api = make_api(tmp_path, monkeypatch, settings_path=settings_path)
    destination = tmp_path / "still-valid.zip"
    api.application.create_backup_archive(destination)

    class FakeWindow:
        def create_file_dialog(self, dialog_type, **kwargs):
            return [str(destination)]

    fake_webview = SimpleNamespace(
        FileDialog=SimpleNamespace(OPEN="open"),
        OPEN_DIALOG="open-legacy",
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    api._attach_window(FakeWindow())
    try:
        inspection = api.inspect_backup()
        assert inspection["ok"] is True
        token = inspection["data"]["restore_id"]
        assert api.restore_backup("wrong-token") ["ok"] is False
        assert api._pending_restore is not None
        restored = api.restore_backup(token)
        assert restored["ok"] is True
    finally:
        api._shutdown()
