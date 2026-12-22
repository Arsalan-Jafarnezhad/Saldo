"""Tests for the UI-independent finance application use cases."""

from concurrent.futures import ThreadPoolExecutor
import ast
import hashlib
import json
from pathlib import Path
import zipfile

import pytest

from src import core
from src.finance_core import Economy
from src.finance_core.application import FinanceApplicationService, TransactionCommand
from src.finance_core.infrastructure.persistence import SQLiteFinanceReadRepository
from tests.conftest import TEST_SETTINGS, FakePriceService


def make_service(tmp_path, monkeypatch, *, settings_path=None):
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
    economy_options = {"db_path": tmp_path / "application.sqlite3"}
    if settings_path is not None:
        economy_options["settings_path"] = settings_path
    economy = Economy(year="2026", **economy_options)
    repository = SQLiteFinanceReadRepository(economy.db.conn, database=economy.db)
    service = FinanceApplicationService(
        economy,
        repository,
        product_name="Saldo Test",
        app_version="9.9.9-test",
        backup_provider=economy.repository,
        restore_provider=economy.repository,
        settings_path=economy.settings_path,
    )
    return service


def test_application_service_returns_plain_state_without_bridge_envelope(tmp_path, monkeypatch):
    service = make_service(tmp_path, monkeypatch)
    try:
        state = service.get_state("2026")
        assert state["app"] == {
            "name": "Saldo Test",
            "version": "9.9.9-test",
            "year": "2026",
            "available_years": ["2026"],
        }
        assert "ok" not in state
        assert len(state["dashboard"]["monthly"]) == 12
    finally:
        service.close()


def test_transaction_command_validates_and_normalizes_payload():
    command = TransactionCommand.from_payload(
        {
            "amount": "1,250.5",
            "type": "income",
            "date": "2026-03-04",
            "user_id": "12",
            "reason": "  freelance  ",
        }
    )
    assert command.amount == 1250.5
    assert command.is_income is True
    assert command.transaction_date == "2026-03-04"
    assert command.user_id == 12
    assert command.reason == "freelance"

    with pytest.raises(ValueError, match="amount"):
        TransactionCommand.from_payload({"amount": "NaN", "date": "2026-03-04"})
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        TransactionCommand.from_payload({"amount": 10, "date": "04-03-2026"})
    with pytest.raises(ValueError, match="Asset must be"):
        TransactionCommand.from_payload(
            {"amount": 10, "date": "2026-03-04", "asset_type": "BTC"}
        )


def test_application_service_manages_transaction_use_cases(tmp_path, monkeypatch):
    service = make_service(tmp_path, monkeypatch)
    try:
        transaction_id = service.add_transaction(
            {"amount": "100", "type": "income", "date": "2026-01-03"}
        )
        assert transaction_id > 0
        assert service.get_state("2026")["dashboard"]["cash_flow"] == 100

        service.update_transaction(
            transaction_id,
            {"amount": "75", "type": "expense", "date": "2026-01-04"},
        )
        state = service.get_state("2026")
        assert state["dashboard"]["cash_flow"] == -75
        assert state["transactions"][0]["amount"] == 75

        service.delete_transaction(transaction_id)
        assert service.get_state("2026")["transactions"] == []
    finally:
        service.close()


def test_application_service_contact_use_cases(tmp_path, monkeypatch):
    service = make_service(tmp_path, monkeypatch)
    try:
        contact = service.add_contact("  Example   Person ", contact_type=2)
        assert contact["name"] == "Example Person"
        assert contact["contact_type"] == 2

        service.rename_contact(contact["id"], "Example Org", contact_type=2)
        users = service.get_state("2026")["users"]
        assert users == [
            {"id": contact["id"], "name": "Example Org", "contact_type": 2}
        ]

        service.delete_contact(contact["id"])
        assert service.get_state("2026")["users"] == []
    finally:
        service.close()


def test_read_repository_excludes_asset_transfers_from_cash_totals(tmp_path, monkeypatch):
    service = make_service(tmp_path, monkeypatch)
    try:
        service.add_transaction(
            {"amount": 100, "type": "income", "date": "2026-01-01"}
        )
        service.add_transaction(
            {
                "amount": 60,
                "type": "expense",
                "date": "2026-01-02",
                "asset_type": "USDT",
                "asset_quantity": 2,
            }
        )
        assert service._read_repository.get_available_years() == ["2026"]
        assert service._read_repository.get_income_expense_totals("2026") == (100.0, 0.0)
    finally:
        service.close()


def test_application_service_serializes_concurrent_writes(tmp_path, monkeypatch):
    service = make_service(tmp_path, monkeypatch)
    try:
        def add(index):
            return service.add_transaction(
                {
                    "amount": 1,
                    "type": "income",
                    "date": f"2026-01-{index:02d}",
                }
            )

        with ThreadPoolExecutor(max_workers=4) as executor:
            identifiers = list(executor.map(add, range(1, 13)))

        assert len(set(identifiers)) == 12
        assert service.get_state("2026")["dashboard"]["cash_flow"] == 12
    finally:
        service.close()


def test_application_layer_has_no_desktop_or_http_framework_imports():
    package_dir = Path(__file__).parents[1] / "src" / "finance_core" / "application"
    forbidden = {"webview", "fastapi", "flask", "django"}

    for source_path in package_dir.glob("*.py"):
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".", 1)[0])
        assert not (imports & forbidden), f"Forbidden adapter import in {source_path.name}"


def test_desktop_bridge_delegates_state_and_does_not_execute_sql_directly():
    api_path = Path(__file__).parents[1] / "src" / "backend" / "api.py"
    tree = ast.parse(api_path.read_text(encoding="utf-8"))

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert not (
                node.func.attr == "execute"
                and isinstance(node.func.value, ast.Attribute)
                and node.func.value.attr == "conn"
            ), "Desktop bridge must not execute SQL directly"

    assert "self.application.get_state(year)" in api_path.read_text(encoding="utf-8")


def test_application_service_imports_and_exports_without_desktop_dialogs(tmp_path, monkeypatch):
    service = make_service(tmp_path, monkeypatch)
    imported_service = None
    try:
        service.add_transaction(
            {
                "amount": "1234.5",
                "type": "income",
                "date": "2026-02-05",
                "reason": "portable export",
            }
        )
        export_path = tmp_path / "ledger.json"
        exported_count = service.export_file(export_path, "json", year="2026")
        assert exported_count == 1

        monkeypatch.setattr(core, "PriceService", FakePriceService)
        monkeypatch.setattr(core, "load_settings", lambda: dict(TEST_SETTINGS))
        imported_economy = Economy(
            year="2026", db_path=tmp_path / "imported.sqlite3"
        )
        imported_service = FinanceApplicationService(
            imported_economy,
            SQLiteFinanceReadRepository(imported_economy.db.conn, database=imported_economy.db),
            product_name="Saldo Test",
            app_version="9.9.9-test",
            backup_provider=imported_economy.repository,
        )
        result = imported_service.import_file(export_path)
        assert result["imported"] == 1
        assert imported_service.get_state("2026")["dashboard"]["cash_flow"] == 1234.5
    finally:
        service.close()
        if imported_service is not None:
            imported_service.close()



def test_application_service_creates_verified_backup_with_opening_balances(tmp_path, monkeypatch):
    service = make_service(tmp_path, monkeypatch)
    try:
        contact = service.add_contact("Backup Person", contact_type=2)
        service.add_transaction({
            "amount": 875, "type": "income", "date": "2026-08-09",
            "user_id": contact["id"], "reason": "backup salary",
        })
        archive_path = tmp_path / "saldo-backup.zip"

        result = service.create_backup_archive(archive_path)

        assert result["filename"] == archive_path.name
        assert result["size_bytes"] == archive_path.stat().st_size
        with zipfile.ZipFile(archive_path) as archive:
            assert set(archive.namelist()) == {"database.sqlite3", "settings.json", "manifest.json"}
            assert archive.testzip() is None
            manifest = json.loads(archive.read("manifest.json"))
            database_bytes = archive.read("database.sqlite3")
            settings_bytes = archive.read("settings.json")
            assert manifest["format"] == "saldo-backup"
            assert manifest["format_version"] == 1
            assert manifest["product"] == "Saldo Test"
            assert manifest["application_version"] == "9.9.9-test"
            assert hashlib.sha256(database_bytes).hexdigest() == manifest["files"]["database.sqlite3"]["sha256"]
            assert hashlib.sha256(settings_bytes).hexdigest() == manifest["files"]["settings.json"]["sha256"]
            assert json.loads(settings_bytes) == {
                "base_money": 1_000_000.0,
                "base_usd_amount": 10.0,
                "base_usdt_amount": 5.0,
            }
    finally:
        service.close()


def test_application_service_rejects_non_zip_backup_destination(tmp_path, monkeypatch):
    service = make_service(tmp_path, monkeypatch)
    try:
        with pytest.raises(ValueError, match=".zip extension"):
            service.create_backup_archive(tmp_path / "backup.sqlite3")
    finally:
        service.close()


def test_backup_archive_failure_does_not_replace_existing_destination(tmp_path):
    from src.finance_core.application.backup import create_backup_archive

    class BrokenBackupProvider:
        def backup_to(self, destination):
            Path(destination).write_bytes(b"partial snapshot")
            raise RuntimeError("simulated snapshot failure")

    destination = tmp_path / "existing.zip"
    destination.write_bytes(b"previous verified backup")
    with pytest.raises(RuntimeError, match="simulated snapshot failure"):
        create_backup_archive(
            destination,
            backup_provider=BrokenBackupProvider(),
            settings={"base_money": 1, "base_usd_amount": 2, "base_usdt_amount": 3},
            product_name="Saldo",
            app_version="1.1.0",
        )
    assert destination.read_bytes() == b"previous verified backup"
