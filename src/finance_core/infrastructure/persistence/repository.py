"""SQLite implementation of the finance repository contract.

This adapter owns SQL used by the finance core. It deliberately receives the
existing connection so the current Database lifecycle, import/export behavior,
and on-disk schema remain unchanged during this extraction.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


Row = dict[str, Any]


class SQLiteFinanceRepository:
    """Persistence adapter for contacts, transactions, and finance aggregates.

    The adapter does not open or close the connection. ``Database`` remains
    responsible for connection configuration, schema creation, migrations,
    and lifecycle. Commit behavior is explicit on write methods to support
    atomic multi-step imports.
    """

    def __init__(self, connection: sqlite3.Connection, *, database=None) -> None:
        self._raw_connection = connection
        self._database = database

    @property
    def _connection(self) -> sqlite3.Connection:
        # A restore may close/reopen the Database object. Resolve its current
        # connection dynamically so every repository consumer stays attached.
        return self._database.conn if self._database is not None else self._raw_connection

    @property
    def database_path(self) -> Path:
        if self._database is None:
            raise RuntimeError("This persistence adapter cannot replace the active database.")
        return Path(self._database.db_path)

    def close_database_for_restore(self) -> None:
        if self._database is None:
            raise RuntimeError("This persistence adapter cannot replace the active database.")
        if self._database.is_closed:
            return
        connection = self._connection
        checkpoint = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if checkpoint is not None and int(checkpoint[0]) != 0:
            raise RuntimeError("The SQLite WAL checkpoint is busy; restore was not started.")
        self._database.close()
        for suffix in ("-wal", "-shm"):
            Path(f"{self.database_path}{suffix}").unlink(missing_ok=True)

    def reopen_database_after_restore(self) -> None:
        if self._database is None:
            raise RuntimeError("This persistence adapter cannot replace the active database.")
        self._database.reopen()

    def backup_to(self, destination: str | Path) -> Path:
        """Create an atomic, integrity-checked SQLite snapshot.

        SQLite's online backup API includes committed pages from a live
        database (including WAL-backed databases) without copying a possibly
        stale main database file. The snapshot is written beside its final
        destination and atomically replaced only after integrity checks pass.
        """
        target = Path(destination).expanduser()
        if not target.name:
            raise ValueError("A backup filename is required.")
        if not target.parent.is_dir():
            raise FileNotFoundError(f"Backup directory does not exist: {target.parent}")

        source_row = self._connection.execute("PRAGMA database_list").fetchone()
        source_name = str(source_row[2]) if source_row is not None else ""
        if source_name:
            source_path = Path(source_name).resolve()
            if target.resolve(strict=False) == source_path:
                raise ValueError("The backup destination cannot be the active database.")

        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{target.name}.", suffix=".sqlite3.tmp", dir=target.parent
        )
        os.close(descriptor)
        temporary_path = Path(temporary_name)
        snapshot: sqlite3.Connection | None = None
        try:
            snapshot = sqlite3.connect(temporary_path)
            self._connection.backup(snapshot)

            integrity = snapshot.execute("PRAGMA quick_check").fetchone()
            if integrity is None or str(integrity[0]).lower() != "ok":
                detail = str(integrity[0]) if integrity is not None else "no result"
                raise sqlite3.DatabaseError(f"Backup integrity check failed: {detail}")

            foreign_key_errors = snapshot.execute("PRAGMA foreign_key_check").fetchall()
            if foreign_key_errors:
                raise sqlite3.IntegrityError(
                    f"Backup contains {len(foreign_key_errors)} foreign-key violation(s)."
                )

            snapshot.commit()
            snapshot.close()
            snapshot = None
            os.replace(temporary_path, target)
            return target
        finally:
            if snapshot is not None:
                snapshot.close()
            temporary_path.unlink(missing_ok=True)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Expose an atomic unit of work without leaking the DB connection.

        Nested transactions are rejected, matching ``Database.transaction``
        and preserving the existing transaction semantics.
        """
        if self._connection.in_transaction:
            raise RuntimeError("A database transaction is already active.")

        self._connection.execute("BEGIN")
        try:
            yield
        except BaseException:
            self._connection.rollback()
            raise
        else:
            self._connection.commit()

    def iter_sql_dump(self) -> Iterator[str]:
        """Yield a complete SQLite SQL dump without exposing the connection."""
        yield from self._connection.iterdump()

    def count_transactions(self) -> int:
        """Return the number of transactions included in a full SQL dump."""
        row = self._connection.execute(
            "SELECT COUNT(*) AS n FROM transactions"
        ).fetchone()
        return int(row["n"])

    @staticmethod
    def _row(row: sqlite3.Row | None) -> Row | None:
        return dict(row) if row is not None else None

    @staticmethod
    def _rows(rows: list[sqlite3.Row]) -> list[Row]:
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Contacts
    # ------------------------------------------------------------------
    def add_user(
        self,
        name: str,
        *,
        default_contact_type: int,
        update_contact_type: int | None,
        commit: bool = True,
    ) -> int:
        existing = self._connection.execute(
            "SELECT id FROM users WHERE name = ? COLLATE NOCASE", (name,)
        ).fetchone()
        if existing:
            user_id = int(existing["id"])
            if update_contact_type is not None:
                self._connection.execute(
                    "UPDATE users SET contact_type = ? WHERE id = ?",
                    (update_contact_type, user_id),
                )
                if commit:
                    self._connection.commit()
            return user_id

        cursor = self._connection.execute(
            "INSERT INTO users (name, contact_type) VALUES (?, ?)",
            (name, default_contact_type),
        )
        if commit:
            self._connection.commit()
        return int(cursor.lastrowid)

    def get_users(self) -> list[tuple[int, str]]:
        rows = self._connection.execute(
            "SELECT id, name FROM users ORDER BY name"
        ).fetchall()
        return [(int(row["id"]), str(row["name"])) for row in rows]

    def get_user_records(self) -> list[Row]:
        rows = self._connection.execute(
            "SELECT id, name, contact_type FROM users ORDER BY contact_type, name"
        ).fetchall()
        return self._rows(rows)

    def rename_user(
        self, user_id: int, new_name: str, contact_type: int | None = None
    ) -> None:
        if contact_type is None:
            self._connection.execute(
                "UPDATE users SET name = ? WHERE id = ?", (new_name, user_id)
            )
        else:
            self._connection.execute(
                "UPDATE users SET name = ?, contact_type = ? WHERE id = ?",
                (new_name, contact_type, user_id),
            )
        self._connection.commit()

    def delete_user(self, user_id: int) -> None:
        self._connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
        self._connection.commit()

    # ------------------------------------------------------------------
    # Transactions
    # ------------------------------------------------------------------
    def add_transaction(
        self,
        amount: float,
        is_income: bool,
        transaction_date: str,
        user_id: int | None,
        reason: str,
        asset_type: str | None,
        asset_quantity: float | None,
        *,
        commit: bool = True,
    ) -> int:
        cursor = self._connection.execute(
            """
            INSERT INTO transactions
                (amount, is_income, date, reason, user_id, asset_type, asset_quantity)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                amount,
                int(is_income),
                transaction_date,
                reason,
                user_id,
                asset_type,
                asset_quantity,
            ),
        )
        if commit:
            self._connection.commit()
        return int(cursor.lastrowid)

    def update_transaction(
        self,
        transaction_id: int,
        amount: float,
        is_income: bool,
        transaction_date: str,
        user_id: int | None,
        reason: str,
        asset_type: str | None,
        asset_quantity: float | None,
    ) -> None:
        self._connection.execute(
            """
            UPDATE transactions
            SET amount = ?, is_income = ?, date = ?, reason = ?, user_id = ?,
                asset_type = ?, asset_quantity = ?
            WHERE id = ?
            """,
            (
                amount,
                int(is_income),
                transaction_date,
                reason,
                user_id,
                asset_type,
                asset_quantity,
                transaction_id,
            ),
        )
        self._connection.commit()

    def delete_transaction(self, transaction_id: int) -> None:
        self._connection.execute(
            "DELETE FROM transactions WHERE id = ?", (transaction_id,)
        )
        self._connection.commit()

    def get_transactions(self, year: str) -> list[Row]:
        rows = self._connection.execute(
            """
            SELECT t.id, t.amount, t.is_income, t.date, t.reason,
                   t.asset_type, t.asset_quantity, u.name AS user_name,
                   u.contact_type AS user_contact_type
            FROM transactions t
            LEFT JOIN users u ON u.id = t.user_id
            WHERE t.date LIKE ?
            ORDER BY t.date DESC, t.id DESC
            """,
            (f"{year}%",),
        ).fetchall()
        return self._rows(rows)

    def get_transaction(self, transaction_id: int) -> Row | None:
        row = self._connection.execute(
            """
            SELECT t.id, t.amount, t.is_income, t.date, t.reason, t.user_id,
                   t.asset_type, t.asset_quantity, u.name AS user_name,
                   u.contact_type AS user_contact_type
            FROM transactions t
            LEFT JOIN users u ON u.id = t.user_id
            WHERE t.id = ?
            """,
            (transaction_id,),
        ).fetchone()
        return self._row(row)

    def get_all_transactions(self) -> list[Row]:
        rows = self._connection.execute(
            """
            SELECT t.id, t.amount, t.is_income, t.date, t.reason,
                   t.asset_type, t.asset_quantity, u.name AS user_name,
                   u.contact_type AS user_contact_type
            FROM transactions t
            LEFT JOIN users u ON u.id = t.user_id
            ORDER BY t.date DESC, t.id DESC
            """
        ).fetchall()
        return self._rows(rows)

    # ------------------------------------------------------------------
    # Aggregates
    # ------------------------------------------------------------------
    def get_money_difference(self, year: str) -> float:
        row = self._connection.execute(
            """
            SELECT COALESCE(
                SUM(CASE WHEN is_income = 1 THEN amount ELSE -amount END), 0
            ) AS total
            FROM transactions
            WHERE date LIKE ? AND asset_type IS NULL
            """,
            (f"{year}%",),
        ).fetchone()
        return row["total"]

    def get_asset_holdings(self, asset_type: str) -> float:
        row = self._connection.execute(
            """
            SELECT COALESCE(
                SUM(CASE WHEN is_income = 1 THEN -asset_quantity ELSE asset_quantity END),
                0
            ) AS total
            FROM transactions
            WHERE asset_type = ?
            """,
            (asset_type,),
        ).fetchone()
        return row["total"]

    def get_monthly_money_differences(self, year: str) -> list[Row]:
        rows = self._connection.execute(
            """
            SELECT substr(date, 6, 2) AS month,
                   COALESCE(
                       SUM(CASE WHEN is_income = 1 THEN amount ELSE -amount END), 0
                   ) AS total
            FROM transactions
            WHERE date LIKE ? AND asset_type IS NULL
            GROUP BY month
            ORDER BY month
            """,
            (f"{year}%",),
        ).fetchall()
        return self._rows(rows)

    def get_monthly_asset_quantities(self, asset_type: str, year: str) -> list[Row]:
        rows = self._connection.execute(
            """
            SELECT substr(date, 6, 2) AS month,
                   COALESCE(
                       SUM(CASE WHEN is_income = 1 THEN -asset_quantity ELSE asset_quantity END),
                       0
                   ) AS qty
            FROM transactions
            WHERE date LIKE ? AND asset_type = ?
            GROUP BY month
            ORDER BY month
            """,
            (f"{year}%", asset_type),
        ).fetchall()
        return self._rows(rows)

    # ------------------------------------------------------------------
    # Application read queries (previously in the read-only adapter)
    # ------------------------------------------------------------------
    def get_available_years(self) -> list[str]:
        rows = self._connection.execute(
            """
            SELECT DISTINCT substr(date, 1, 4) AS year
            FROM transactions
            WHERE substr(date, 1, 4) GLOB '[0-9][0-9][0-9][0-9]'
            ORDER BY year DESC
            """
        ).fetchall()
        return [str(row["year"]) for row in rows]

    def get_income_expense_totals(self, year: str) -> tuple[float, float]:
        row = self._connection.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN is_income = 1 THEN amount ELSE 0 END), 0) AS income,
                COALESCE(SUM(CASE WHEN is_income = 0 THEN amount ELSE 0 END), 0) AS expenses
            FROM transactions
            WHERE date LIKE ? AND asset_type IS NULL
            """,
            (f"{year}%",),
        ).fetchone()
        return float(row["income"]), float(row["expenses"])
