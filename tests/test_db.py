import sqlite3

import pytest

from src.db import Database


def columns(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def test_creates_schema_and_parent_dirs(tmp_path):
    db = Database(tmp_path / "nested" / "dir" / "db.sqlite3")
    assert columns(db.conn, "users") == {"id", "name", "contact_type"}
    assert columns(db.conn, "transactions") == {
        "id", "amount", "is_income", "date", "reason", "user_id",
        "asset_type", "asset_quantity",
    }


def test_foreign_keys_enabled(tmp_path):
    db = Database(tmp_path / "db.sqlite3")
    assert db.conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_invalid_user_reference_rejected(tmp_path):
    db = Database(tmp_path / "db.sqlite3")
    with pytest.raises(sqlite3.IntegrityError):
        db.conn.execute(
            "INSERT INTO transactions (amount, is_income, date, user_id) VALUES (1, 0, '2026-01-01', 999)"
        )


def test_user_names_unique(tmp_path):
    db = Database(tmp_path / "db.sqlite3")
    db.conn.execute("INSERT INTO users (name) VALUES ('A')")
    with pytest.raises(sqlite3.IntegrityError):
        db.conn.execute("INSERT INTO users (name) VALUES ('A')")


def test_deleting_user_nulls_transaction_reference(tmp_path):
    db = Database(tmp_path / "db.sqlite3")
    db.conn.execute("INSERT INTO users (name) VALUES ('A')")
    db.conn.execute("INSERT INTO transactions (amount, is_income, date, user_id) VALUES (5, 0, '2026-01-01', 1)")
    db.conn.execute("DELETE FROM users WHERE id = 1")
    assert db.conn.execute("SELECT user_id FROM transactions").fetchone()[0] is None


def test_reopening_preserves_data(tmp_path):
    path = tmp_path / "db.sqlite3"
    db = Database(path)
    db.conn.execute("INSERT INTO users (name) VALUES ('Keep')")
    db.conn.commit()
    db.close()

    reopened = Database(path)
    assert reopened.conn.execute("SELECT name FROM users").fetchall()[0][0] == "Keep"


def test_migrates_pre_asset_database_without_data_loss(tmp_path):
    path = tmp_path / "old.sqlite3"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE)")
    old.execute(
        """CREATE TABLE transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, amount REAL NOT NULL, is_income INTEGER NOT NULL,
            date TEXT NOT NULL, reason TEXT, user_id INTEGER,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL)"""
    )
    old.execute("INSERT INTO users (name) VALUES ('Legacy')")
    old.execute("INSERT INTO transactions (amount, is_income, date, reason, user_id) VALUES (123, 0, '2025-05-05', 'old', 1)")
    old.commit()
    old.close()

    db = Database(path)
    assert {"asset_type", "asset_quantity"} <= columns(db.conn, "transactions")
    row = db.conn.execute("SELECT amount, reason, asset_type, asset_quantity FROM transactions").fetchone()
    assert (row[0], row[1], row[2], row[3]) == (123, "old", None, None)
    assert db.conn.execute(
        "SELECT contact_type FROM users WHERE name = 'Legacy'"
    ).fetchone()[0] == 1


def test_migration_is_idempotent(tmp_path):
    path = tmp_path / "db.sqlite3"
    Database(path).close()
    Database(path).close()  # must not fail on already-migrated schema


def test_transaction_context_commits_successful_work(tmp_path):
    db = Database(tmp_path / "transaction.sqlite3")
    with db.transaction():
        db.conn.execute("INSERT INTO users (name) VALUES ('Committed')")
    assert db.conn.execute("SELECT name FROM users").fetchone()[0] == "Committed"


def test_transaction_context_rolls_back_failed_work(tmp_path):
    db = Database(tmp_path / "rollback.sqlite3")
    with pytest.raises(RuntimeError, match="abort"):
        with db.transaction():
            db.conn.execute("INSERT INTO users (name) VALUES ('Rolled Back')")
            raise RuntimeError("abort")
    assert db.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_transaction_context_rejects_nesting(tmp_path):
    db = Database(tmp_path / "nested.sqlite3")
    with db.transaction():
        with pytest.raises(RuntimeError, match="already active"):
            with db.transaction():
                pass
