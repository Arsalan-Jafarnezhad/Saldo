"""Validation, journal recovery, and end-to-end tests for safe backup restore."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import zipfile
from pathlib import Path

import pytest

from src.finance_core.application.restore import inspect_backup_archive
from src.finance_core.db import Database
from src.finance_core.infrastructure.persistence import SQLiteFinanceRepository
from src.finance_core.restore_recovery import (
    ROLLBACK_DATABASE_NAME,
    ROLLBACK_SETTINGS_NAME,
    create_restore_journal,
)
from tests.test_application_service import make_service


def _write_modified_archive(source: Path, destination: Path, transform) -> None:
    with zipfile.ZipFile(source, "r") as original:
        members = {name: original.read(name) for name in original.namelist()}
    transform(members)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as output:
        for name, payload in members.items():
            output.writestr(name, payload)


def _rewrite_manifest_hashes(members: dict[str, bytes]) -> None:
    manifest = json.loads(members["manifest.json"])
    for name in ("database.sqlite3", "settings.json"):
        manifest["files"][name] = {
            "sha256": hashlib.sha256(members[name]).hexdigest(),
            "size_bytes": len(members[name]),
        }
    members["manifest.json"] = (json.dumps(manifest, sort_keys=True) + "\n").encode()


def _service_with_backup(tmp_path, monkeypatch):
    settings_path = tmp_path / "settings.json"
    service = make_service(tmp_path, monkeypatch, settings_path=settings_path)
    return service, settings_path


def test_backup_inspection_verifies_manifest_database_and_preview(tmp_path, monkeypatch):
    service, _settings_path = _service_with_backup(tmp_path, monkeypatch)
    try:
        contact = service.add_contact("Archive Contact", contact_type=2)
        service.add_transaction({
            "amount": 4200,
            "type": "income",
            "date": "2026-09-12",
            "user_id": contact["id"],
        })
        archive = tmp_path / "preview.zip"
        service.create_backup_archive(archive)

        preview = service.inspect_backup_archive(archive)

        assert preview["integrity"] == "verified"
        assert preview["filename"] == "preview.zip"
        assert preview["application_version"] == "9.9.9-test"
        assert preview["contact_count"] == 1
        assert preview["transaction_count"] == 1
        assert preview["opening_balances"] == {
            "base_money": 1_000_000.0,
            "base_usd_amount": 10.0,
            "base_usdt_amount": 5.0,
        }
    finally:
        service.close()


def test_backup_inspection_rejects_non_zip_and_wrong_entry_layout(tmp_path):
    invalid = tmp_path / "invalid.zip"
    invalid.write_bytes(b"not a zip")
    with pytest.raises(ValueError, match="ZIP archive"):
        inspect_backup_archive(invalid)

    extra = tmp_path / "extra.zip"
    with zipfile.ZipFile(extra, "w") as archive:
        archive.writestr("database.sqlite3", b"db")
        archive.writestr("settings.json", b"{}")
        archive.writestr("manifest.json", b"{}")
        archive.writestr("unexpected.txt", b"unexpected")
    with pytest.raises(ValueError, match="exactly the expected three"):
        inspect_backup_archive(extra)


def test_backup_inspection_rejects_checksum_and_format_version_changes(tmp_path, monkeypatch):
    service, _settings_path = _service_with_backup(tmp_path, monkeypatch)
    try:
        archive = tmp_path / "source.zip"
        service.create_backup_archive(archive)

        changed_data = tmp_path / "changed-data.zip"
        def change_settings_without_breaking_json(members):
            payload = bytearray(members["settings.json"])
            marker = members["settings.json"].find(b"1000000.0")
            assert marker >= 0, "expected test opening balance was not found"
            payload[marker] = ord("2")
            members["settings.json"] = bytes(payload)

        _write_modified_archive(archive, changed_data, change_settings_without_breaking_json)
        with pytest.raises(ValueError, match="checksum verification failed"):
            inspect_backup_archive(changed_data)

        unsupported = tmp_path / "future-format.zip"
        def set_future_version(members):
            manifest = json.loads(members["manifest.json"])
            manifest["format_version"] = 2
            members["manifest.json"] = (json.dumps(manifest) + "\n").encode()
        _write_modified_archive(archive, unsupported, set_future_version)
        with pytest.raises(ValueError, match="unsupported archive format version"):
            inspect_backup_archive(unsupported)
    finally:
        service.close()


def test_backup_inspection_rejects_invalid_database_even_with_matching_hashes(tmp_path, monkeypatch):
    service, _settings_path = _service_with_backup(tmp_path, monkeypatch)
    try:
        archive = tmp_path / "source.zip"
        service.create_backup_archive(archive)
        corrupt = tmp_path / "missing-tables.zip"
        def replace_database(members):
            database_path = tmp_path / "invalid.sqlite3"
            connection = sqlite3.connect(database_path)
            connection.execute("CREATE TABLE unrelated (id INTEGER PRIMARY KEY)")
            connection.commit()
            connection.close()
            members["database.sqlite3"] = database_path.read_bytes()
            _rewrite_manifest_hashes(members)
        _write_modified_archive(archive, corrupt, replace_database)
        with pytest.raises(ValueError, match="missing required Saldo tables"):
            inspect_backup_archive(corrupt)
    finally:
        service.close()


def test_safe_restore_replaces_ledger_and_opening_balances(tmp_path, monkeypatch):
    service, settings_path = _service_with_backup(tmp_path, monkeypatch)
    try:
        original_contact = service.add_contact("Original Contact")
        service.add_transaction({
            "amount": 800,
            "type": "income",
            "date": "2026-03-10",
            "user_id": original_contact["id"],
        })
        archive = tmp_path / "known-good.zip"
        service.create_backup_archive(archive)

        service.add_contact("Newer Contact")
        service.add_transaction({"amount": 250, "type": "expense", "date": "2026-04-11"})
        settings_path.write_text(json.dumps({
            "base_money": 55,
            "base_usd_amount": 66,
            "base_usdt_amount": 77,
        }), encoding="utf-8")
        service.economy.reload_starting_balances()

        result = service.restore_backup_archive(archive)
        state = service.get_state("2026")

        assert result["integrity"] == "verified"
        assert result["transaction_count"] == 1
        assert result["contact_count"] == 1
        assert [user["name"] for user in state["users"]] == ["Original Contact"]
        assert len(state["transactions"]) == 1
        assert service.economy.get_starting_balances() == {
            "irt": 1_000_000.0,
            "usd": 10.0,
            "usdt": 5.0,
        }
        assert not (tmp_path / ".saldo-restore-journal.json").exists()
        assert not (tmp_path / ROLLBACK_DATABASE_NAME).exists()
        assert not (tmp_path / ROLLBACK_SETTINGS_NAME).exists()
    finally:
        service.close()


def test_restore_failure_rolls_back_database_and_settings(tmp_path, monkeypatch):
    service, settings_path = _service_with_backup(tmp_path, monkeypatch)
    try:
        service.add_contact("Must Remain")
        service.add_transaction({"amount": 12, "type": "income", "date": "2026-01-02"})
        archive = tmp_path / "restore-candidate.zip"
        service.create_backup_archive(archive)

        service.add_contact("Live Contact")
        settings_path.write_text(json.dumps({
            "base_money": 9,
            "base_usd_amount": 8,
            "base_usdt_amount": 7,
        }), encoding="utf-8")
        service.economy.reload_starting_balances()
        old_state = service.get_state("2026")
        old_balances = service.economy.get_starting_balances()

        provider = service._restore_provider
        original_reopen = provider.reopen_database_after_restore
        calls = {"count": 0}
        def fail_first_reopen():
            calls["count"] += 1
            if calls["count"] == 1:
                raise RuntimeError("injected reopen failure")
            original_reopen()
        monkeypatch.setattr(provider, "reopen_database_after_restore", fail_first_reopen)

        with pytest.raises(RuntimeError, match="injected reopen failure"):
            service.restore_backup_archive(archive)

        restored_state = service.get_state("2026")
        assert [item["name"] for item in restored_state["users"]] == [
            item["name"] for item in old_state["users"]
        ]
        assert len(restored_state["transactions"]) == len(old_state["transactions"])
        assert service.economy.get_starting_balances() == old_balances
        assert not (tmp_path / ".saldo-restore-journal.json").exists()
    finally:
        service.close()


def test_database_startup_recovers_a_restore_interrupted_after_file_swap(tmp_path, monkeypatch):
    service, settings_path = _service_with_backup(tmp_path, monkeypatch)
    database_path = service._restore_provider.database_path
    try:
        service.add_contact("Pre-restore contact")
        rollback_db = tmp_path / ROLLBACK_DATABASE_NAME
        rollback_settings = tmp_path / ROLLBACK_SETTINGS_NAME
        service._backup_provider.backup_to(rollback_db)
        rollback_settings.write_text(json.dumps({
            "base_money": 1_000_000,
            "base_usd_amount": 10,
            "base_usdt_amount": 5,
        }), encoding="utf-8")
        create_restore_journal(database_path, settings_path, rollback_db, rollback_settings)

        service.economy.db.close()
        connection = sqlite3.connect(database_path)
        connection.execute("INSERT INTO users (name, contact_type) VALUES (?, ?)", ("Partial restore", 1))
        connection.commit()
        connection.close()
        settings_path.write_text(json.dumps({
            "base_money": 900,
            "base_usd_amount": 800,
            "base_usdt_amount": 700,
        }), encoding="utf-8")

        recovered = Database(database_path, settings_path=settings_path)
        try:
            assert [row[0] for row in recovered.conn.execute("SELECT name FROM users ORDER BY name")] == [
                "Pre-restore contact"
            ]
            assert json.loads(settings_path.read_text(encoding="utf-8"))["base_money"] == 1_000_000
        finally:
            recovered.close()
    finally:
        # The test deliberately closed the service database to simulate a crash.
        service.close()


def test_startup_refuses_to_recover_from_modified_emergency_snapshot(tmp_path, monkeypatch):
    service, settings_path = _service_with_backup(tmp_path, monkeypatch)
    database_path = service._restore_provider.database_path
    try:
        service.add_contact("Original live contact")
        rollback_db = tmp_path / ROLLBACK_DATABASE_NAME
        rollback_settings = tmp_path / ROLLBACK_SETTINGS_NAME
        service._backup_provider.backup_to(rollback_db)
        rollback_settings.write_text(json.dumps({
            "base_money": 1_000_000,
            "base_usd_amount": 10,
            "base_usdt_amount": 5,
        }), encoding="utf-8")
        create_restore_journal(database_path, settings_path, rollback_db, rollback_settings)

        service.economy.db.close()
        partial = sqlite3.connect(database_path)
        partial.execute("INSERT INTO users (name, contact_type) VALUES (?, ?)", ("Partial restore", 1))
        partial.commit()
        partial.close()
        rollback_settings.write_text("{\"tampered\": true}", encoding="utf-8")

        with pytest.raises(RuntimeError, match="failed integrity verification"):
            Database(database_path, settings_path=settings_path)

        check = sqlite3.connect(database_path)
        try:
            names = {row[0] for row in check.execute("SELECT name FROM users")}
            assert names == {"Original live contact", "Partial restore"}
        finally:
            check.close()
        assert (tmp_path / ".saldo-restore-journal.json").exists()
    finally:
        service.close()


def test_restore_requires_the_same_archive_that_was_inspected(tmp_path, monkeypatch):
    service, _settings_path = _service_with_backup(tmp_path, monkeypatch)
    try:
        service.add_contact("Approved snapshot")
        approved = tmp_path / "approved.zip"
        service.create_backup_archive(approved)
        preview = service.inspect_backup_archive(approved)

        service.add_contact("Different snapshot")
        changed = tmp_path / "changed.zip"
        service.create_backup_archive(changed)
        approved.write_bytes(changed.read_bytes())

        with pytest.raises(ValueError, match="changed after its preview was approved"):
            service.restore_backup_archive(
                approved, expected_archive_sha256=preview["archive_sha256"]
            )
        assert {item["name"] for item in service.get_state("2026")["users"]} == {
            "Approved snapshot", "Different snapshot"
        }
    finally:
        service.close()


def test_restore_refuses_to_start_without_emergency_snapshot(tmp_path, monkeypatch):
    service, _settings_path = _service_with_backup(tmp_path, monkeypatch)
    try:
        service.add_contact("Must remain intact")
        archive = tmp_path / "candidate.zip"
        service.create_backup_archive(archive)
        service.add_contact("Current live data")

        def fail_backup(_destination):
            raise OSError("injected recovery-point failure")

        monkeypatch.setattr(service._backup_provider, "backup_to", fail_backup)
        with pytest.raises(OSError, match="injected recovery-point failure"):
            service.restore_backup_archive(archive)

        names = {item["name"] for item in service.get_state("2026")["users"]}
        assert names == {"Must remain intact", "Current live data"}
        assert not (tmp_path / ".saldo-restore-journal.json").exists()
    finally:
        service.close()


def test_encrypted_backup_is_inspected_and_restored_without_changing_archive_format(tmp_path, monkeypatch):
    service, _settings_path = _service_with_backup(tmp_path, monkeypatch)
    try:
        contact = service.add_contact("Encrypted Archive Contact", contact_type=2)
        service.add_transaction({
            "amount": 8800,
            "type": "income",
            "date": "2026-10-12",
            "user_id": contact["id"],
        })
        encrypted_archive = tmp_path / "verified.sbackup"
        metadata = service.create_encrypted_backup_archive(
            encrypted_archive, "correct horse battery staple"
        )
        assert metadata["encrypted"] is True
        assert metadata["filename"] == encrypted_archive.name
        assert service.is_encrypted_backup_archive(encrypted_archive)

        staging = tmp_path / "decrypted-stage"
        staging.mkdir()
        decrypted = service.decrypt_backup_archive(
            encrypted_archive,
            "correct horse battery staple",
            staging / "backup.zip",
        )
        preview = service.inspect_backup_archive(decrypted)
        assert preview["integrity"] == "verified"
        assert preview["contact_count"] == 1
        assert preview["transaction_count"] == 1

        service.add_contact("Later Contact")
        restored = service.restore_backup_archive(
            decrypted, expected_archive_sha256=preview["archive_sha256"]
        )
        state = service.get_state("2026")
        assert restored["contact_count"] == 1
        assert [user["name"] for user in state["users"]] == ["Encrypted Archive Contact"]
    finally:
        service.close()
