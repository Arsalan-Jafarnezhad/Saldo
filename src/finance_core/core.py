"""
Finance domain operations: contacts, transactions, and aggregate calculations.
Import and export behavior live in importers.py / exporters.py so each
file stays focused on one concern.

Investment transactions (buying/selling USDT or GOLD, marked by
asset_type/asset_quantity) are cash <-> asset transfers, not spending,
so cash-flow aggregates (get_money_difference, the monthly breakdown)
exclude them; your USDT/GOLD holdings are instead derived from the sum
of those same transactions in get_asset_holdings().
"""

from pathlib import Path
from threading import RLock
from time import strftime
from typing import Callable

from .config import DB_PATH
from .repository_port import FinanceRepository
from .errors import ServiceClosedError, ValidationError
from .price_service import PriceReading, PriceService
from .pricing.ports import PriceProvider
from .settings import SETTINGS_PATH, load_settings

MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

ASSET_TYPES = ("USDT", "GOLD")

CONTACT_TYPES = {
    1: "Regular people",
    2: "Organizations & businesses",
    3: "One-time people",
}


def normalize_contact_type(value: int | str | None) -> int:
    """Validate a saved counterparty category."""
    if value is None or value == "":
        return 1
    if isinstance(value, bool):
        raise ValidationError("Contact type must be 1, 2, or 3.")
    if isinstance(value, str):
        value = value.strip()
        if not value.isdigit():
            raise ValidationError("Contact type must be 1, 2, or 3.")
        value = int(value)
    if not isinstance(value, int) or value not in CONTACT_TYPES:
        raise ValidationError("Contact type must be 1, 2, or 3.")
    return value


class EconomyCore:
    """Finance rules and calculations backed by an injected repository."""

    def __init__(
        self,
        year=None,
        db_path: Path | str = DB_PATH,
        *args,
        database=None,
        repository: FinanceRepository | None = None,
        price_provider: PriceProvider | None = None,
        settings_path: Path | str | None = None,
        **kwargs,
    ) -> None:
        if year is None:
            year = strftime("%Y")

        # Compatibility fallback for callers that instantiate EconomyCore
        # directly. The public Economy facade composes these dependencies
        # outside this module on the normal application path.
        if database is None and repository is None:
            from .db import Database
            from .infrastructure.persistence import SQLiteFinanceRepository

            database = Database(db_path, settings_path=settings_path or SETTINGS_PATH)
            repository = SQLiteFinanceRepository(database.conn, database=database)
        elif database is None or repository is None:
            raise ValidationError(
                "database and repository must be supplied together when injecting persistence"
            )

        self.year = str(year)
        self.db = database  # retained for import/export compatibility
        self.repository = repository
        self.settings_path = Path(settings_path or getattr(database, "settings_path", SETTINGS_PATH))
        self._lifecycle_lock = RLock()
        self._price_shutdown = False
        self._database_closed = False

        # Preserve cooperative construction for downstream subclasses/mixins.
        if args or kwargs:
            super().__init__(*args, **kwargs)

        # Prices start from an instant, network-free cached/fallback value
        # (see PriceService) so opening the app never blocks on the
        # network; a background thread then refreshes them and calls
        # _apply_price_update() once it's done. UI code can observe that
        # via set_price_update_callback().
        self._price_service = (
            PriceService(provider=price_provider)
            if price_provider is not None
            else PriceService()
        )
        self.usdt_irt = self._price_service.usdt_irt
        self.gold_irt = self._price_service.gold_irt
        self.price_status = self._price_service.status.value
        self._on_price_updated: Callable[[PriceReading], None] | None = None
        self._price_service.refresh_async(self._apply_price_update)

        # Starting balance / holdings from before you began tracking
        # transactions in the app. Personal data, not app configuration -
        # see settings.py for where it actually lives (an editable JSON
        # file, not hardcoded here).
        settings = load_settings(self.settings_path) if self.settings_path != Path(SETTINGS_PATH) else load_settings()
        self._apply_starting_balances(settings)
        self.MONTH_NAMES = MONTH_NAMES

    def _apply_price_update(self, reading: PriceReading) -> None:
        """
        Called from the price-refresh worker thread. It only updates plain
        Python attributes; presentation adapters can observe the registered
        callback without the core touching UI objects directly.
        """
        with self._lifecycle_lock:
            if self._price_shutdown:
                return
            self.usdt_irt = reading.usdt_irt
            self.gold_irt = reading.gold_irt
            self.price_status = reading.status.value
            callback = self._on_price_updated
        if callback is not None:
            callback(reading)

    def set_price_update_callback(self, callback: Callable[[PriceReading], None] | None) -> None:
        """
        Register an optional callback invoked from the background refresh
        thread once updated prices arrive.
        """
        with self._lifecycle_lock:
            if self._price_shutdown:
                return
            self._on_price_updated = callback

    def refresh_prices(self) -> bool:
        """Manually trigger a background refresh unless the core is closing."""
        with self._lifecycle_lock:
            if self._price_shutdown:
                raise ServiceClosedError("Finance core is closed.")
            return self._price_service.refresh_async(self._apply_price_update)

    def shutdown(self) -> None:
        """Stop accepting price updates; safe to call more than once."""
        with self._lifecycle_lock:
            if self._price_shutdown:
                return
            self._price_shutdown = True
            self._on_price_updated = None
        self._price_service.shutdown()

    def close(self) -> None:
        """Release background services and the database connection once."""
        with self._lifecycle_lock:
            if self._database_closed:
                return
            self._database_closed = True
        self.shutdown()
        self.db.close()

    # ------------------------------------------------------------------
    # Users (foreign-key target for transactions)
    # ------------------------------------------------------------------
    def add_user(
        self,
        name: str,
        commit: bool = True,
        contact_type: int | str | None = None,
    ) -> int:
        """Add or resolve a saved counterparty.

        Existing records keep their category unless ``contact_type`` is
        explicitly supplied. Name normalization and category validation stay
        in the core; SQL and commit handling belong to the repository.
        """
        name = " ".join(name.strip().split())
        if not name:
            raise ValidationError("Name can't be empty")

        normalized_type = normalize_contact_type(contact_type)
        return self.repository.add_user(
            name,
            default_contact_type=normalized_type,
            update_contact_type=(normalized_type if contact_type is not None else None),
            commit=commit,
        )

    def get_users(self) -> list[tuple[int, str]]:
        """Return the legacy (id, name) shape for existing callers."""
        return self.repository.get_users()

    def get_user_records(self) -> list[dict]:
        """Return saved counterparties with their category."""
        return self.repository.get_user_records()

    def rename_user(
        self,
        user_id: int,
        new_name: str,
        contact_type: int | str | None = None,
    ) -> None:
        new_name = " ".join(new_name.strip().split())
        if not new_name:
            raise ValidationError("Name can't be empty")

        normalized_type = (
            normalize_contact_type(contact_type) if contact_type is not None else None
        )
        self.repository.rename_user(int(user_id), new_name, normalized_type)

    def delete_user(self, user_id: int) -> None:
        self.repository.delete_user(int(user_id))

    # ------------------------------------------------------------------
    # Transactions
    # ------------------------------------------------------------------
    def add_transaction(
        self,
        amount: float,
        is_income: bool,
        date: str,
        user_id: int | None = None,
        reason: str = "",
        asset_type: str | None = None,
        asset_quantity: float | None = None,
        commit: bool = True,
    ) -> int:
        """Create a transaction after validating its domain invariants.

        Asset transactions represent cash-to-asset or asset-to-cash transfers;
        they are identified by ``asset_type`` and ``asset_quantity``.
        """
        if amount <= 0:
            raise ValidationError("Amount must be positive")

        if asset_type is not None:
            asset_type = asset_type.strip().upper()
            if asset_type not in ASSET_TYPES:
                raise ValidationError(
                    f"asset_type must be one of {ASSET_TYPES}, got '{asset_type}'"
                )
            if not asset_quantity or asset_quantity <= 0:
                raise ValidationError(
                    "asset_quantity must be a positive number for an asset transaction"
                )

        return self.repository.add_transaction(
            amount,
            is_income,
            date,
            user_id,
            (reason or "").strip(),
            asset_type,
            asset_quantity,
            commit=commit,
        )

    def update_transaction(
        self,
        transaction_id: int,
        amount: float,
        is_income: bool,
        date: str,
        user_id: int | None = None,
        reason: str = "",
        asset_type: str | None = None,
        asset_quantity: float | None = None,
    ) -> None:
        """Overwrite every editable field of an existing transaction."""
        if amount <= 0:
            raise ValidationError("Amount must be positive")

        if asset_type is not None:
            asset_type = asset_type.strip().upper()
            if asset_type not in ASSET_TYPES:
                raise ValidationError(
                    f"asset_type must be one of {ASSET_TYPES}, got '{asset_type}'"
                )
            if not asset_quantity or asset_quantity <= 0:
                raise ValidationError(
                    "asset_quantity must be a positive number for an asset transaction"
                )

        self.repository.update_transaction(
            int(transaction_id),
            amount,
            is_income,
            date,
            user_id,
            (reason or "").strip(),
            asset_type,
            asset_quantity,
        )

    def delete_transaction(self, transaction_id: int) -> None:
        self.repository.delete_transaction(int(transaction_id))

    def get_transactions(self, year: str | None = None) -> list[dict]:
        """Transactions for a given year (defaults to self.year)."""
        return self.repository.get_transactions(str(year or self.year))

    def get_transaction(self, transaction_id: int) -> dict | None:
        """A single transaction by id, including its raw user_id."""
        return self.repository.get_transaction(int(transaction_id))

    def get_all_transactions(self) -> list[dict]:
        """Every transaction ever recorded, regardless of year."""
        return self.repository.get_all_transactions()

    # ------------------------------------------------------------------
    # Aggregates (cash flow - excludes investment transfers)
    # ------------------------------------------------------------------
    def get_money_difference(self, year: str | None = None) -> float:
        year = str(year or self.year)
        return self.repository.get_money_difference(year)

    def get_asset_holdings(self, asset_type: str) -> float:
        """Net quantity of a supported asset held across all years."""
        normalized_asset = asset_type.strip().upper()
        return self.repository.get_asset_holdings(normalized_asset)

    def get_crypto_money(self) -> float:
        return self.get_asset_holdings("USDT") * self.usdt_irt

    def get_dollars_money(self) -> float:
        return (self._base_usd_amount + self._base_usdt_amount) * self.usdt_irt

    def get_gold_money(self) -> float:
        return self.get_asset_holdings("GOLD") * self.gold_irt

    def get_money_before(self) -> float:
        return (
            self._base_money
            + self.get_crypto_money()
            + self.get_dollars_money()
            + self.get_gold_money()
        )

    def get_total_money(self) -> float:
        return self.get_money_before() + self.get_money_difference()

    def get_total_money_usdt(self) -> float:
        return round(self.get_total_money() / self.usdt_irt, 2)

    def get_usdt_irt(self) -> float:
        return self.usdt_irt

    def _get_monthly_money_differences(self, year: str | None = None) -> list[list]:
        """Per-month cash-flow totals for the given year, excluding investments."""
        rows = self.repository.get_monthly_money_differences(str(year or self.year))
        data = []
        for row in rows:
            try:
                month = int(row["month"])
            except (TypeError, ValueError):
                continue
            if 1 <= month <= 12 and row["total"] is not None:
                data.append([month, row["total"]])
        return data

    def _get_monthly_asset_totals(
        self, asset_type: str, year: str | None = None
    ) -> list[list]:
        """Per-month net asset quantity valued at the current quote."""
        normalized_asset = asset_type.strip().upper()
        if normalized_asset not in ASSET_TYPES:
            raise ValidationError(f"asset_type must be one of {ASSET_TYPES}")
        price = self.usdt_irt if normalized_asset == "USDT" else self.gold_irt
        rows = self.repository.get_monthly_asset_quantities(
            normalized_asset, str(year or self.year)
        )

        data = []
        for row in rows:
            try:
                month = int(row["month"])
            except (TypeError, ValueError):
                continue
            if 1 <= month <= 12 and row["qty"]:
                data.append([month, row["qty"] * price])
        return data

    def _get_monthly_table_data(self, year: str | None = None) -> list[tuple]:
        monthly_money_differences = self._get_monthly_money_differences(year)
        return [
            (
                self.MONTH_NAMES[month_index - 1],
                f"{total:,.0f} T",
                f"{total / self.usdt_irt:,.2f} $",
            )
            for month_index, total in monthly_money_differences
        ]

    def _apply_starting_balances(self, settings: dict) -> None:
        self._base_money = float(settings["base_money"])
        self._base_usd_amount = float(settings["base_usd_amount"])
        self._base_usdt_amount = float(settings["base_usdt_amount"])

    def reload_starting_balances(self) -> dict[str, float]:
        """Reload opening balances after a successful settings-file restore."""
        settings = load_settings(self.settings_path)
        self._apply_starting_balances(settings)
        return self.get_starting_balances()

    def get_starting_balances(self) -> dict[str, float]:
        """Return the configured opening balances through a public read API.

        These values represent the user's position before transaction tracking
        began. Callers should not read the private settings attributes directly.
        """
        return {
            "irt": float(self._base_money),
            "usd": float(self._base_usd_amount),
            "usdt": float(self._base_usdt_amount),
        }

    def get_monthly_cash_flow(self, year: str | None = None) -> list[list]:
        """Return the monthly ordinary cash-flow aggregates."""
        return self._get_monthly_money_differences(year)

    def get_monthly_asset_totals(
        self, asset_type: str, year: str | None = None
    ) -> list[list]:
        """Return monthly asset-quantity aggregates valued at the current quote."""
        return self._get_monthly_asset_totals(asset_type, year)

    def get_monthly_table_data(self, year: str | None = None) -> list[tuple]:
        """Return the legacy display-ready monthly table rows."""
        return self._get_monthly_table_data(year)

    def get_average_monthly_income(self, year: str | None = None) -> float:
        monthly_money_differences = self._get_monthly_money_differences(year)
        if not monthly_money_differences:
            return 0.0
        totals = [total for _, total in monthly_money_differences]
        return round(sum(totals) / len(totals), 2)
