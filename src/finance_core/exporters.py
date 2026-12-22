"""
Export pipeline: json / csv / txt / toml / yaml / sql.
"""

import csv
import json
from decimal import Decimal
from typing import cast

from .repository_port import FinanceSqlDumpProvider


def _format_number(value: float, thousands: bool = False) -> str:
    """
    Render a number losslessly for the plain-text ledger: the shortest
    exact decimal form, never scientific notation, no trailing ".0".
    (A fixed "%.0f"/"%f" would silently round 1250.75 or 0.1234567.)
    """
    text = format(Decimal(repr(float(value))), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if thousands:
        integer, _, fraction = text.partition(".")
        text = f"{int(integer):,}" + (f".{fraction}" if fraction else "")
    return text


class ExportMixin:
    """
    Mixin providing every export_* method. Format-oriented exports consume
    the public transaction read API; full SQL export uses the repository's
    database-dump capability without accessing a concrete connection.
    """

    def _export_rows(self, year: str | None = None) -> list[dict]:
        rows = self.get_transactions(year)
        return [
            {
                "type": "+" if row["is_income"] else "-",
                "amount": row["amount"],
                "date": row["date"],
                "person": row["user_name"] or "",
                "contact_type": (
                    int(row["user_contact_type"])
                    if row["user_name"] and row["user_contact_type"] is not None
                    else None
                ),
                "reason": row["reason"] or "",
                "asset_type": row["asset_type"],
                "asset_quantity": row["asset_quantity"],
            }
            for row in rows
        ]

    def export_json(self, path: str, year: str | None = None) -> int:
        data = self._export_rows(year)
        with open(path, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
        return len(data)

    def export_csv(self, path: str, year: str | None = None) -> int:
        data = self._export_rows(year)
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=[
                    "TYPE",
                    "AMOUNT",
                    "DATE",
                    "PERSON",
                    "CONTACT_TYPE",
                    "REASON",
                    "ASSET",
                    "QTY",
                ],
            )
            writer.writeheader()
            for entry in data:
                writer.writerow(
                    {
                        "TYPE": entry["type"],
                        "AMOUNT": entry["amount"],
                        "DATE": entry["date"],
                        "PERSON": entry["person"],
                        "CONTACT_TYPE": (
                            entry["contact_type"]
                            if entry["contact_type"] is not None
                            else ""
                        ),
                        "REASON": entry["reason"],
                        "ASSET": entry["asset_type"] or "",
                        "QTY": (
                            entry["asset_quantity"]
                            if entry["asset_quantity"] is not None
                            else ""
                        ),
                    }
                )
        return len(data)

    def export_txt(self, path: str, year: str | None = None) -> int:
        """
        Export back into the ledger-line format. An asset transaction
        gets an extra trailing tag, e.g. "[buy] [USDT QTY 100.25]", so a
        round-trip import recovers both the free-text reason and the
        exact quantity (no re-deriving it from a price note).
        """
        data = self._export_rows(year)
        with open(path, "w", encoding="utf-8") as file:
            for entry in data:
                date_slashes = entry["date"].replace("-", "/")
                amount_str = _format_number(entry["amount"], thousands=True)
                # Always emit the person bracket, even empty - the ledger
                # format is positional (date, person, reason), so omitting
                # it when there's no person would shift the reason into
                # the person slot on re-import.
                person = f" [{entry['person']}]"

                if entry["asset_type"] and entry["asset_quantity"] is not None:
                    # Reason bracket is always written (even empty) so the
                    # asset tag stays in the 4th position. No scientific
                    # notation: ledger.py's regex can't parse e.g. 1.23e+06.
                    quantity = _format_number(entry["asset_quantity"])
                    tail = f" [{entry['reason']}] [{entry['asset_type']} QTY {quantity}]"
                else:
                    tail = f" [{entry['reason']}]" if entry["reason"] else ""

                # Keep the ledger's positional date/person/reason tags intact.
                # A non-default category is stored in an additional metadata tag.
                if entry["contact_type"] not in (None, 1):
                    if not tail:
                        tail = " []"
                    tail += f" [CONTACT_TYPE {entry['contact_type']}]"

                file.write(f"{entry['type']} {amount_str} [{date_slashes}]{person}{tail}\n")
        return len(data)

    def export_toml(self, path: str, year: str | None = None) -> int:
        try:
            import tomli_w
        except ImportError as exc:
            raise RuntimeError(
                "TOML export needs the 'tomli_w' package: pip install tomli_w"
            ) from exc

        # TOML has no null type: omit keys whose value is None (the importer
        # already treats a missing asset_type/asset_quantity as None).
        data = [
            {key: value for key, value in row.items() if value is not None}
            for row in self._export_rows(year)
        ]
        with open(path, "wb") as file:
            tomli_w.dump({"transactions": data}, file)
        return len(data)

    def export_yaml(self, path: str, year: str | None = None) -> int:
        try:
            import yaml
        except ImportError as exc:
            raise RuntimeError(
                "YAML export needs the 'PyYAML' package: pip install pyyaml"
            ) from exc

        data = self._export_rows(year)
        with open(path, "w", encoding="utf-8") as file:
            yaml.safe_dump(data, file, allow_unicode=True, sort_keys=False)
        return len(data)

    def export_sql(self, path: str) -> int:
        """
        Export a full SQL dump (schema + data) of the users/transactions
        tables, usable to fully recreate the database elsewhere.
        Unlike the other export formats, this always exports the complete
        database (all years), including the schema.
        """
        provider = self.repository
        iter_dump = getattr(provider, "iter_sql_dump", None)
        count_transactions = getattr(provider, "count_transactions", None)
        if not callable(iter_dump) or not callable(count_transactions):
            raise RuntimeError(
                "SQL dump export is not supported by the configured persistence adapter."
            )

        dump_provider = cast(FinanceSqlDumpProvider, provider)
        with open(path, "w", encoding="utf-8", newline="\n") as file:
            for line in dump_provider.iter_sql_dump():
                file.write(f"{line}\n")
        return dump_provider.count_transactions()
