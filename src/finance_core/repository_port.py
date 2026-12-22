"""Persistence contract consumed by the finance core.

The contract contains business-facing operations, not SQL or SQLite types.
Concrete persistence adapters live under ``infrastructure.persistence``.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Any, Iterator, Protocol


class FinanceUnitOfWork(Protocol):
    """Atomic write boundary required by application workflows."""

    def transaction(self) -> AbstractContextManager[None]: ...


class FinanceSqlDumpProvider(Protocol):
    """Optional database-native dump capability, separate from CRUD access.

    SQL dumps are backend-specific. Keeping this capability separate means a
    future non-SQLite repository does not have to pretend it can emit SQLite
    SQL in order to satisfy the general finance repository contract.
    """

    def iter_sql_dump(self) -> Iterator[str]: ...

    def count_transactions(self) -> int: ...


class FinanceRepository(FinanceUnitOfWork, Protocol):
    """Operations required by :class:`EconomyCore`.

    Returned records are plain mappings so callers do not depend on a database
    driver's row implementation.
    """

    def add_user(
        self,
        name: str,
        *,
        default_contact_type: int,
        update_contact_type: int | None,
        commit: bool = True,
    ) -> int: ...

    def get_users(self) -> list[tuple[int, str]]: ...

    def get_user_records(self) -> list[dict[str, Any]]: ...

    def rename_user(
        self, user_id: int, new_name: str, contact_type: int | None = None
    ) -> None: ...

    def delete_user(self, user_id: int) -> None: ...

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
    ) -> int: ...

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
    ) -> None: ...

    def delete_transaction(self, transaction_id: int) -> None: ...

    def get_transactions(self, year: str) -> list[dict[str, Any]]: ...

    def get_transaction(self, transaction_id: int) -> dict[str, Any] | None: ...

    def get_all_transactions(self) -> list[dict[str, Any]]: ...

    def get_money_difference(self, year: str) -> float: ...

    def get_asset_holdings(self, asset_type: str) -> float: ...

    def get_monthly_money_differences(self, year: str) -> list[dict[str, Any]]: ...

    def get_monthly_asset_quantities(
        self, asset_type: str, year: str
    ) -> list[dict[str, Any]]: ...

    def get_available_years(self) -> list[str]: ...

    def get_income_expense_totals(self, year: str) -> tuple[float, float]: ...
