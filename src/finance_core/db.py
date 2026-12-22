"""
SQLite connection + schema management.

Schema:
    users(id, name UNIQUE)
    transactions(
        id, amount, is_income, date, reason, user_id -> users.id,
        asset_type, asset_quantity
    )

`asset_type` / `asset_quantity` mark a transaction as an investment
transfer (buying/selling USDT or GOLD) rather than ordinary spending -
see economy.core for how that distinction is used. Dates are stored as
ISO strings: "YYYY-MM-DD".
"""

import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import DB_PATH
from .settings import SETTINGS_PATH
from .restore_recovery import discard_unjournaled_rollback_files, recover_pending_restore

logger = logging.getLogger(__name__)

# Columns added after the original schema shipped. Kept as a list of
# (name, sql_type) so _migrate_schema() can add any that are missing
# from an existing (older) database file without losing its data.
_ASSET_COLUMNS = [
    ("asset_type", "TEXT"),
    ("asset_quantity", "REAL"),
]

# Existing counterparties default to regular people during migration.
_USER_COLUMNS = [
    ("contact_type", "INTEGER NOT NULL DEFAULT 1"),
]


class Database:
    """Thin SQLite connection + schema manager."""

    def __init__(
        self,
        db_path: Path | str = DB_PATH,
        *,
        settings_path: Path | str = SETTINGS_PATH,
    ):
        self.db_path = Path(db_path).expanduser()
        self.settings_path = Path(settings_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        # A leftover journal means the previous restore did not reach its
        # commit point. Roll back before SQLite opens the live database.
        recover_pending_restore(self.db_path, self.settings_path)
        discard_unjournaled_rollback_files(self.db_path, self.settings_path)
        self._closed = True
        self.conn: sqlite3.Connection
        self.reopen()

    def reopen(self) -> None:
        """Open the active database after a controlled file replacement."""
        if not self._closed:
            raise RuntimeError("The database connection is already open.")
        connection = sqlite3.connect(self.db_path, check_same_thread=False)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            self.conn = connection
            self._closed = False
            self._create_schema()
            self._migrate_schema()
        except BaseException:
            connection.close()
            self._closed = True
            raise

    def _create_schema(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                contact_type INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                amount         REAL NOT NULL,
                is_income      INTEGER NOT NULL,
                date           TEXT NOT NULL,
                reason         TEXT,
                user_id        INTEGER,
                asset_type     TEXT,
                asset_quantity REAL,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
            )
            """
        )
        self.conn.commit()

    def _migrate_schema(self) -> None:
        """
        Add any columns that a database created by an older version of
        the app is missing, without touching existing rows.
        """
        existing_user_columns = {
            row["name"] for row in self.conn.execute("PRAGMA table_info(users)")
        }
        for column_name, column_type in _USER_COLUMNS:
            if column_name not in existing_user_columns:
                logger.info("Migrating database: adding users.%s", column_name)
                self.conn.execute(
                    f"ALTER TABLE users ADD COLUMN {column_name} {column_type}"
                )

        existing_columns = {
            row["name"] for row in self.conn.execute("PRAGMA table_info(transactions)")
        }
        for column_name, column_type in _ASSET_COLUMNS:
            if column_name not in existing_columns:
                logger.info("Migrating database: adding transactions.%s", column_name)
                self.conn.execute(
                    f"ALTER TABLE transactions ADD COLUMN {column_name} {column_type}"
                )
        self.conn.commit()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Run a group of database writes atomically.

        Nested transactions are intentionally rejected rather than silently
        committing or rolling back an outer operation. Callers that need nested
        units of work should introduce savepoints explicitly.
        """
        if self.conn.in_transaction:
            raise RuntimeError("A database transaction is already active.")

        self.conn.execute("BEGIN")
        try:
            yield
        except BaseException:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    @property
    def is_closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        if self._closed:
            return
        self.conn.close()
        self._closed = True
