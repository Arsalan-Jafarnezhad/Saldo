"""Application use cases for the local-first finance application.

The service coordinates the existing finance core and a read-repository port.
It deliberately contains no PyWebView, browser, HTTP, or UI concerns. Desktop
and future adapters can call the same use cases and receive plain Python data.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import tempfile
import threading
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Mapping

from ..core import normalize_contact_type
from ..errors import ResourceNotFoundError, ValidationError
from ..economy import Economy
from .backup import create_backup_archive
from .backup_encryption import (
    decrypt_backup_archive as decrypt_backup_archive_file,
    encrypt_backup_archive as encrypt_backup_archive_file,
    is_encrypted_backup as is_encrypted_backup_file,
    validate_backup_password,
)
from .restore import inspect_backup_archive as inspect_backup_archive_file, extract_verified_backup
from .ports import FinanceBackupProvider, FinanceReadRepository, FinanceRestoreProvider
from ..restore_recovery import (
    ROLLBACK_DATABASE_NAME,
    ROLLBACK_SETTINGS_NAME,
    create_restore_journal,
    discard_unjournaled_rollback_files,
    finish_restore_journal,
    recover_pending_restore,
    sync_restore_directory,
)
from ..settings import SETTINGS_PATH


_EXPORTS = {
    "csv": "export_csv",
    "json": "export_json",
    "txt": "export_txt",
    "toml": "export_toml",
    "yaml": "export_yaml",
    "sql": "export_sql",
}


@dataclass(frozen=True, slots=True)
class TransactionCommand:
    """Validated input for creating or updating a finance transaction."""

    amount: float
    is_income: bool
    transaction_date: str
    user_id: int | None = None
    reason: str = ""
    asset_type: str | None = None
    asset_quantity: float | None = None

    @staticmethod
    def _number(value: Any, label: str, *, positive: bool = False) -> float:
        try:
            parsed = float(str(value).replace(",", "").strip())
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"Enter a valid {label}.") from exc
        if not math.isfinite(parsed):
            raise ValidationError(f"Enter a valid {label}.")
        if positive and parsed <= 0:
            raise ValidationError(f"{label.capitalize()} must be greater than zero.")
        return parsed

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any] | None) -> "TransactionCommand":
        data = payload or {}
        amount = cls._number(data.get("amount"), "amount", positive=True)

        transaction_date = str(data.get("date") or "").strip()
        try:
            date.fromisoformat(transaction_date)
        except ValueError as exc:
            raise ValidationError("Use a valid date in YYYY-MM-DD format.") from exc

        # Preserve the established bridge contract: only explicit "income" or
        # is_income=True is income; other accepted values remain expenses.
        is_income = data.get("type") == "income" or data.get("is_income") is True
        raw_user_id = data.get("user_id")
        user_id = int(raw_user_id) if raw_user_id not in (None, "") else None
        reason = str(data.get("reason") or "").strip()
        asset_type = str(data.get("asset_type") or "").strip().upper() or None
        asset_quantity = None

        if asset_type:
            if asset_type not in ("USDT", "GOLD"):
                raise ValidationError("Asset must be USDT or GOLD.")
            asset_quantity = cls._number(
                data.get("asset_quantity"), "asset quantity", positive=True
            )

        return cls(
            amount=amount,
            is_income=is_income,
            transaction_date=transaction_date,
            user_id=user_id,
            reason=reason,
            asset_type=asset_type,
            asset_quantity=asset_quantity,
        )


class FinanceApplicationService:
    """Execute finance use cases independently of the presentation layer.

    ``economy`` is the existing domain/facade object. ``read_repository`` is a
    small port for read queries that have not yet been moved behind public core
    methods. The service owns a re-entrant lock because the SQLite connection
    is shared by desktop bridge worker threads.
    """

    def __init__(
        self,
        economy: Economy,
        read_repository: FinanceReadRepository,
        *,
        product_name: str,
        app_version: str,
        backup_provider: FinanceBackupProvider | None = None,
        restore_provider: FinanceRestoreProvider | None = None,
        settings_path: str | Path | None = None,
    ) -> None:
        self.economy = economy
        self._read_repository = read_repository
        self.product_name = product_name
        self.app_version = app_version
        self._backup_provider = backup_provider
        self._restore_provider = restore_provider
        self.settings_path = Path(settings_path or getattr(economy, "settings_path", SETTINGS_PATH))
        self.lock = threading.RLock()
        self._closed = False

    def _select_year(self, year: str | None, available_years: list[str]) -> str:
        years = available_years or [str(date.today().year)]
        requested = str(year or self.economy.year).strip()
        if requested in years:
            selected = requested
        else:
            current_year = str(date.today().year)
            selected = current_year if current_year in years else years[0]
        self.economy.year = selected
        return selected

    @staticmethod
    def _serialize_transaction(row: Any) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "amount": float(row["amount"]),
            "is_income": bool(row["is_income"]),
            "type": "income" if row["is_income"] else "expense",
            "date": str(row["date"]),
            "person": row["user_name"] or "",
            "contact_type": (
                int(row["user_contact_type"])
                if row["user_contact_type"] is not None
                else None
            ),
            "reason": row["reason"] or "",
            "asset_type": row["asset_type"] or "",
            "asset_quantity": (
                float(row["asset_quantity"])
                if row["asset_quantity"] is not None
                else None
            ),
        }

    def get_state(self, year: str | None = None) -> dict[str, Any]:
        """Build the existing UI state contract without knowing about the UI."""
        with self.lock:
            eco = self.economy
            available_years = self._read_repository.get_available_years()
            if not available_years:
                available_years = [str(date.today().year)]
            selected_year = self._select_year(year, available_years)

            transactions = [
                self._serialize_transaction(row) for row in eco.get_transactions()
            ]
            users = [
                {
                    "id": int(row["id"]),
                    "name": str(row["name"]),
                    "contact_type": int(row["contact_type"]),
                }
                for row in eco.get_user_records()
            ]

            cash_flow = float(eco.get_money_difference())
            income, expenses = self._read_repository.get_income_expense_totals(
                selected_year
            )

            usdt_tracked = float(eco.get_asset_holdings("USDT"))
            gold_tracked = float(eco.get_asset_holdings("GOLD"))
            starting = eco.get_starting_balances()
            usd_cash = float(starting["usd"])
            base_usdt = float(starting["usdt"])
            total_usdt = usd_cash + base_usdt + usdt_tracked
            total_irt = float(eco.get_total_money())

            monthly_cash = dict(eco.get_monthly_cash_flow())
            monthly_usdt = dict(eco.get_monthly_asset_totals("USDT"))
            monthly_gold = dict(eco.get_monthly_asset_totals("GOLD"))
            monthly = [
                {
                    "month": index,
                    "label": eco.MONTH_NAMES[index - 1][:3],
                    "cash_flow": float(monthly_cash.get(index, 0)),
                    "usdt": float(monthly_usdt.get(index, 0)),
                    "gold": float(monthly_gold.get(index, 0)),
                }
                for index in range(1, 13)
            ]

            monthly_table = [
                {
                    "month": month,
                    "irt": float(value.replace(",", "").replace(" T", "")),
                    "usdt": float(value_usdt.replace(",", "").replace(" $", "")),
                }
                for month, value, value_usdt in eco.get_monthly_table_data()
            ]

            return {
                "app": {
                    "name": self.product_name,
                    "version": self.app_version,
                    "year": selected_year,
                    "available_years": available_years,
                },
                "prices": {
                    "usdt_irt": float(eco.usdt_irt),
                    "gold_irt": float(eco.gold_irt),
                    "status": str(eco.price_status),
                },
                "dashboard": {
                    "total_net_worth": total_irt,
                    "total_net_worth_usdt": float(eco.get_total_money_usdt()),
                    "cash_flow": cash_flow,
                    "average_monthly_cash_flow": float(
                        eco.get_average_monthly_income()
                    ),
                    "income": income,
                    "expenses": expenses,
                    "monthly": monthly,
                    "recent_transactions": transactions[:6],
                },
                "overview": {
                    "starting_balance": float(starting["irt"]),
                    "usd_cash": usd_cash,
                    "starting_usdt": base_usdt,
                    "tracked_usdt": usdt_tracked,
                    "total_usdt": total_usdt,
                    "gold_grams": gold_tracked,
                    "usd_and_starting_usdt_value": float(eco.get_dollars_money()),
                    "tracked_usdt_value": float(eco.get_crypto_money()),
                    "gold_value": float(eco.get_gold_money()),
                    "cash_flow": cash_flow,
                    "total_net_worth": total_irt,
                    "total_net_worth_usdt": float(eco.get_total_money_usdt()),
                    "monthly_table": monthly_table,
                },
                "transactions": transactions,
                "users": users,
            }

    def add_transaction(self, payload: Mapping[str, Any] | None) -> int:
        command = TransactionCommand.from_payload(payload)
        with self.lock:
            return int(
                self.economy.add_transaction(
                    command.amount,
                    command.is_income,
                    command.transaction_date,
                    command.user_id,
                    command.reason,
                    asset_type=command.asset_type,
                    asset_quantity=command.asset_quantity,
                )
            )

    def update_transaction(
        self, transaction_id: int, payload: Mapping[str, Any] | None
    ) -> None:
        command = TransactionCommand.from_payload(payload)
        with self.lock:
            normalized_id = int(transaction_id)
            if self.economy.get_transaction(normalized_id) is None:
                raise ResourceNotFoundError("Transaction not found.")
            self.economy.update_transaction(
                normalized_id,
                command.amount,
                command.is_income,
                command.transaction_date,
                command.user_id,
                command.reason,
                asset_type=command.asset_type,
                asset_quantity=command.asset_quantity,
            )

    def delete_transaction(self, transaction_id: int) -> None:
        with self.lock:
            normalized_id = int(transaction_id)
            if self.economy.get_transaction(normalized_id) is None:
                raise ResourceNotFoundError("Transaction not found.")
            self.economy.delete_transaction(normalized_id)

    def add_contact(self, name: str, contact_type: int = 1) -> dict[str, Any]:
        with self.lock:
            cleaned = " ".join(str(name or "").strip().split())
            normalized_type = normalize_contact_type(contact_type)
            user_id = self.economy.add_user(cleaned, contact_type=normalized_type)
            return {
                "id": int(user_id),
                "name": cleaned,
                "contact_type": normalized_type,
            }

    def rename_contact(
        self, user_id: int, name: str, contact_type: int | None = None
    ) -> None:
        with self.lock:
            normalized_type = (
                normalize_contact_type(contact_type)
                if contact_type is not None
                else None
            )
            self.economy.rename_user(
                int(user_id), str(name), contact_type=normalized_type
            )

    def delete_contact(self, user_id: int) -> None:
        with self.lock:
            self.economy.delete_user(int(user_id))

    def refresh_prices(self) -> None:
        with self.lock:
            self.economy.refresh_prices()

    def import_file(self, file_path: str | Path) -> dict[str, Any]:
        with self.lock:
            return self.economy.import_ledger_file(str(file_path))

    def export_file(
        self, file_path: str | Path, export_format: str, year: str | None = None
    ) -> int:
        normalized_format = str(export_format or "").lower()
        method_name = _EXPORTS.get(normalized_format)
        if method_name is None:
            raise ValidationError("Unsupported export format.")

        with self.lock:
            if normalized_format == "sql":
                return int(getattr(self.economy, method_name)(str(file_path)))
            selected_year = str(year or self.economy.year)
            return int(
                getattr(self.economy, method_name)(str(file_path), year=selected_year)
            )

    def create_backup_archive(self, destination: str | Path) -> dict[str, Any]:
        """Create a verified local backup of the ledger and opening balances."""
        if self._backup_provider is None:
            raise RuntimeError("Database backups are not supported by the configured persistence adapter.")

        with self.lock:
            starting = self.economy.get_starting_balances()
            settings = {
                "base_money": starting["irt"],
                "base_usd_amount": starting["usd"],
                "base_usdt_amount": starting["usdt"],
            }
            return create_backup_archive(
                destination,
                backup_provider=self._backup_provider,
                settings=settings,
                product_name=self.product_name,
                app_version=self.app_version,
            )

    def create_encrypted_backup_archive(
        self, destination: str | Path, password: str
    ) -> dict[str, Any]:
        """Create a portable backup and encrypt it before publishing the file."""
        if self._backup_provider is None:
            raise RuntimeError("Database backups are not supported by the configured persistence adapter.")
        validate_backup_password(password)
        target = Path(destination).expanduser()
        if target.suffix.lower() != ".sbackup":
            raise ValidationError("Encrypted Saldo backups must use the .sbackup extension.")
        if not target.parent.is_dir():
            raise ValidationError("The selected backup directory does not exist.")

        with self.lock:
            starting = self.economy.get_starting_balances()
            settings = {
                "base_money": starting["irt"],
                "base_usd_amount": starting["usd"],
                "base_usdt_amount": starting["usdt"],
            }
            # The plaintext ZIP exists only in a private temporary directory and
            # is removed immediately after the authenticated envelope is built.
            # Keep the transient plaintext ZIP in the OS user's private temp
            # area, never beside the destination (which may be removable media).
            with tempfile.TemporaryDirectory(prefix="saldo-encrypted-backup-") as directory:
                plain_archive = Path(directory) / "backup.zip"
                backup_metadata = create_backup_archive(
                    plain_archive,
                    backup_provider=self._backup_provider,
                    settings=settings,
                    product_name=self.product_name,
                    app_version=self.app_version,
                )
                encrypted = encrypt_backup_archive_file(plain_archive, target, password)
            return {
                **encrypted,
                "created_at": backup_metadata["created_at"],
                "format_version": 1,
                "encrypted": True,
            }

    def is_encrypted_backup_archive(self, source: str | Path) -> bool:
        """Return whether the selected file uses Saldo's encrypted envelope."""
        return is_encrypted_backup_file(source)

    def decrypt_backup_archive(
        self, source: str | Path, password: str, destination: str | Path
    ) -> Path:
        """Authenticate and decrypt an encrypted backup into a caller-owned stage."""
        return decrypt_backup_archive_file(source, destination, password)

    def inspect_backup_archive(self, source: str | Path) -> dict[str, Any]:
        """Validate an archive and return a preview without changing live data."""
        return inspect_backup_archive_file(source)

    def restore_backup_archive(
        self, source: str | Path, *, expected_archive_sha256: str | None = None
    ) -> dict[str, Any]:
        """Replace the ledger and opening balances using a journaled safe restore."""
        provider = self._restore_provider
        if provider is None:
            raise RuntimeError("Backup restore is not supported by the configured persistence adapter.")

        with self.lock:
            database_path = Path(provider.database_path).resolve()
            settings_path = self.settings_path.resolve()
            if database_path.parent != settings_path.parent:
                raise RuntimeError("The database and settings must share a data directory for safe restore.")
            if database_path == settings_path:
                raise RuntimeError("Database and settings paths must be different files.")

            data_directory = database_path.parent
            discard_unjournaled_rollback_files(database_path, settings_path)
            with tempfile.TemporaryDirectory(prefix=".saldo-restore-stage-", dir=data_directory) as stage:
                stage_directory = Path(stage)
                candidate_database, preview = extract_verified_backup(
                    source, stage_directory, expected_archive_sha256=expected_archive_sha256
                )
                candidate_settings = Path(preview.pop("settings_path"))

                current_database_size = database_path.stat().st_size if database_path.exists() else 0
                # The candidate is already staged in this directory. Reserve
                # only the emergency snapshot and settings copy still to be written.
                required_space = (
                    current_database_size
                    + candidate_settings.stat().st_size
                    + 1024 * 1024
                )
                if shutil.disk_usage(data_directory).free < required_space:
                    raise RuntimeError("There is not enough free disk space to create a recovery point and restore this backup.")

                rollback_database = data_directory / ROLLBACK_DATABASE_NAME
                rollback_settings = settings_path.parent / ROLLBACK_SETTINGS_NAME
                rollback_database.unlink(missing_ok=True)
                rollback_settings.unlink(missing_ok=True)
                if self._backup_provider is None:
                    raise RuntimeError("An emergency database snapshot cannot be created.")
                self._backup_provider.backup_to(rollback_database)
                current_balances = self.economy.get_starting_balances()
                with rollback_settings.open("w", encoding="utf-8", newline="\n") as settings_stream:
                    json.dump({
                        "base_money": current_balances["irt"],
                        "base_usd_amount": current_balances["usd"],
                        "base_usdt_amount": current_balances["usdt"],
                    }, settings_stream, indent=2, ensure_ascii=False, allow_nan=False)
                    settings_stream.write("\n")
                    settings_stream.flush()
                    os.fsync(settings_stream.fileno())

                journal: Path | None = None
                connection_closed = False
                try:
                    journal = create_restore_journal(
                        database_path,
                        settings_path,
                        rollback_database,
                        rollback_settings,
                    )
                    provider.close_database_for_restore()
                    connection_closed = True
                    os.replace(candidate_database, database_path)
                    os.replace(candidate_settings, settings_path)
                    sync_restore_directory(data_directory)
                    provider.reopen_database_after_restore()
                    connection_closed = False
                    starting_balances = self.economy.reload_starting_balances()
                    finish_restore_journal(journal)
                except Exception as restore_error:
                    rollback_error: Exception | None = None
                    try:
                        # If the journal was published, its presence is the
                        # durable signal to restore both previous files.
                        if journal is not None and journal.exists():
                            if not connection_closed:
                                provider.close_database_for_restore()
                                connection_closed = True
                            recover_pending_restore(database_path, settings_path)
                            provider.reopen_database_after_restore()
                            connection_closed = False
                            self.economy.reload_starting_balances()
                        else:
                            rollback_database.unlink(missing_ok=True)
                            rollback_settings.unlink(missing_ok=True)
                    except Exception as exc:
                        rollback_error = exc
                    if rollback_error is not None:
                        raise RuntimeError(
                            f"Restore failed ({restore_error}); automatic rollback also failed ({rollback_error}). "
                            "The recovery journal was retained. Restart Saldo to retry recovery."
                        ) from restore_error
                    raise

                return {
                    "filename": Path(source).name,
                    "created_at": preview["created_at"],
                    "application_version": preview["application_version"],
                    "contact_count": preview["contact_count"],
                    "transaction_count": preview["transaction_count"],
                    "opening_balances": starting_balances,
                    "integrity": "verified",
                }

    def close(self) -> None:
        """Stop background services and close persistence exactly once."""
        with self.lock:
            if self._closed:
                return
            self._closed = True
            self.economy.close()
