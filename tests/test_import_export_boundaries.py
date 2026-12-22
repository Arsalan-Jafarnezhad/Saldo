"""Regression tests for import/export persistence boundaries."""

from __future__ import annotations

import ast
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pytest


def test_importer_uses_repository_unit_of_work(economy, tmp_path, monkeypatch):
    source = tmp_path / "ledger.txt"
    source.write_text("+ 125 [2026/01/01] [A] [salary]\n", encoding="utf-8")

    calls = 0
    original = economy.repository.transaction

    @contextmanager
    def tracked_transaction():
        nonlocal calls
        calls += 1
        with original():
            yield

    monkeypatch.setattr(economy.repository, "transaction", tracked_transaction)
    result = economy.import_ledger_file(str(source))

    assert result == {"imported": 1, "skipped": 0, "errors": []}
    assert calls == 1
    assert len(economy.get_all_transactions()) == 1


def test_importer_has_no_database_facade_dependency():
    path = Path(__file__).parents[1] / "src" / "finance_core" / "importers.py"
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    assert "self.db" not in source
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            assert node.attr not in {"conn", "connection"}, (
                "The importer must not access the active database connection "
                f"directly (line {node.lineno})."
            )


def test_exporter_has_no_sqlite_connection_dependency():
    path = Path(__file__).parents[1] / "src" / "finance_core" / "exporters.py"
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    assert "self.db" not in source
    assert "iterdump" not in source
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            assert node.attr not in {"conn", "connection"}, (
                "The exporter must not access the active database connection "
                f"directly (line {node.lineno})."
            )


def test_sql_export_is_delegated_to_repository(economy, tmp_path):
    economy.add_user("Ledger Contact")
    economy.add_transaction(200, True, "2026-03-04", reason="salary")
    output = tmp_path / "saldo.sql"

    assert economy.export_sql(str(output)) == 1
    sql = output.read_text(encoding="utf-8")
    assert "CREATE TABLE" in sql
    assert "Ledger Contact" in sql

    restored = sqlite3.connect(":memory:")
    try:
        restored.executescript(sql)
        assert restored.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 1
        assert restored.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
    finally:
        restored.close()


def test_repository_unit_of_work_rolls_back_on_error(economy):
    with pytest.raises(RuntimeError, match="simulated failure"):
        with economy.repository.transaction():
            economy.repository.add_user(
                "Rollback Contact",
                default_contact_type=1,
                update_contact_type=None,
                commit=False,
            )
            raise RuntimeError("simulated failure")

    assert economy.get_users() == []


def test_repository_unit_of_work_rejects_nested_transactions(economy):
    with economy.repository.transaction():
        with pytest.raises(RuntimeError, match="already active"):
            with economy.repository.transaction():
                pass
        # Keep the outer transaction valid and verify it can still commit.
        economy.repository.add_user(
            "Outer Transaction Contact",
            default_contact_type=1,
            update_contact_type=None,
            commit=False,
        )

    assert [name for _, name in economy.get_users()] == ["Outer Transaction Contact"]


def test_sql_export_reports_unsupported_adapter_clearly(economy, tmp_path, monkeypatch):
    monkeypatch.setattr(economy.repository, "iter_sql_dump", None)
    with pytest.raises(RuntimeError, match="not supported"):
        economy.export_sql(str(tmp_path / "unsupported.sql"))



def test_sqlite_repository_backup_contains_live_wal_data_and_passes_integrity(economy, tmp_path):
    economy.add_user("Backup Contact")
    contact_id = economy.repository.get_users()[0][0]
    economy.db.conn.execute("PRAGMA journal_mode = WAL")
    economy.add_transaction(
        425, True, "2026-07-08", user_id=contact_id, reason="backup test"
    )
    output = tmp_path / "snapshot.sqlite3"

    result = economy.repository.backup_to(output)

    assert result == output
    snapshot = sqlite3.connect(output)
    try:
        assert snapshot.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        assert snapshot.execute("PRAGMA foreign_key_check").fetchall() == []
        assert snapshot.execute("SELECT name FROM users").fetchone()[0] == "Backup Contact"
        row = snapshot.execute(
            "SELECT amount, reason, user_id FROM transactions"
        ).fetchone()
        assert row == (425.0, "backup test", contact_id)
    finally:
        snapshot.close()


def test_sqlite_repository_rejects_backing_up_over_active_database(economy):
    with pytest.raises(ValueError, match="active database"):
        economy.repository.backup_to(economy.db.db_path)
