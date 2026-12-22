"""Ports required by the finance application layer.

Concrete adapters implement these small interfaces. Keeping the contracts here
prevents application services from depending on SQLite or a particular UI.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class FinanceReadRepository(Protocol):
    """Read-only queries that are not yet exposed by the legacy finance core."""

    def get_available_years(self) -> list[str]:
        """Return transaction years in descending order."""

    def get_income_expense_totals(self, year: str) -> tuple[float, float]:
        """Return (income, expenses) for ordinary cash transactions in a year."""


class FinanceBackupProvider(Protocol):
    """Persistence capability for producing a consistent database snapshot."""

    def backup_to(self, destination: str | Path) -> Path:
        """Write a verified database snapshot to ``destination``."""


class FinanceRestoreProvider(FinanceBackupProvider, Protocol):
    """Persistence lifecycle needed to replace the active local database safely."""

    @property
    def database_path(self) -> Path:
        """Return the active database file path."""

    def close_database_for_restore(self) -> None:
        """Checkpoint and close the active database connection."""

    def reopen_database_after_restore(self) -> None:
        """Reopen the active database connection after file replacement."""
