"""Export format tests + database -> file -> import -> database round trips."""

import csv
import json
import sqlite3

import pytest
import tomli_w  # noqa: F401  (declared dependency; fail loudly if missing)
import yaml

from src.exporters import _format_number

SAMPLE = [
    # amount, is_income, date, person, reason, asset_type, asset_quantity
    (500_000, True, "2026-01-04", "Father", "Monthly Income", None, None),
    (18_400.5, False, "2026-01-10", "Shop Keeper", "Ice Cream", None, None),
    (7_000_000, False, "2026-01-15", "Nobitex", "buy", "USDT", 100.25),
    (14_000_000, False, "2026-02-01", None, "gold", "GOLD", 1.25),
    (400_000, True, "2026-03-01", "Nobitex", "sell", "USDT", 4.5),
]


def populate(eco, rows=SAMPLE):
    for amount, is_income, day, person, reason, asset, qty in rows:
        contact_type = 2 if person == "Nobitex" else 3 if person == "Shop Keeper" else 1
        user_id = (
            eco.add_user(person, contact_type=contact_type) if person else None
        )
        eco.add_transaction(amount, is_income, day, user_id, reason, asset_type=asset, asset_quantity=qty)


def snapshot(eco):
    """Semantic, ID-independent view of everything in the database."""
    rows = sorted(
        (r["date"], bool(r["is_income"]), r["amount"], r["user_name"], r["reason"], r["asset_type"], r["asset_quantity"])
        for r in eco.get_all_transactions()
    )
    contacts = sorted(
        (row["name"], row["contact_type"]) for row in eco.get_user_records()
    )
    return rows, contacts


@pytest.fixture
def source(economy_factory):
    eco = economy_factory("source.sqlite3")
    populate(eco)
    return eco


# ----------------------------------------------------------- number format
@pytest.mark.parametrize(
    "value, thousands, expected",
    [(1250.75, True, "1,250.75"), (500000.0, True, "500,000"), (0.1234567, False, "0.1234567"),
     (3.5, False, "3.5"), (1e16, True, "10,000,000,000,000,000"), (100, False, "100")],
)
def test_format_number_is_lossless(value, thousands, expected):
    assert _format_number(value, thousands) == expected


# ------------------------------------------------------------ file contents
def test_json_contents(source, tmp_path):
    path = tmp_path / "out.json"
    assert source.export_json(str(path)) == 5
    data = json.loads(path.read_text(encoding="utf-8"))
    usdt_buy = next(d for d in data if d["asset_type"] == "USDT" and d["type"] == "-")
    assert usdt_buy == {
        "type": "-", "amount": 7_000_000, "date": "2026-01-15", "person": "Nobitex",
        "reason": "buy", "asset_type": "USDT", "asset_quantity": 100.25,
        "contact_type": 2,
    }


def test_csv_header_and_asset_columns(source, tmp_path):
    path = tmp_path / "out.csv"
    source.export_csv(str(path))
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    assert reader.fieldnames == [
        "TYPE", "AMOUNT", "DATE", "PERSON", "CONTACT_TYPE", "REASON", "ASSET", "QTY"
    ]
    gold = next(r for r in rows if r["ASSET"] == "GOLD")
    assert (gold["TYPE"], gold["QTY"], gold["PERSON"]) == ("-", "1.25", "")


def test_txt_format_lines(source, tmp_path):
    path = tmp_path / "out.txt"
    source.export_txt(str(path))
    lines = path.read_text(encoding="utf-8").splitlines()
    assert "+ 500,000 [2026/01/04] [Father] [Monthly Income]" in lines
    assert "- 18,400.5 [2026/01/10] [Shop Keeper] [Ice Cream] [CONTACT_TYPE 3]" in lines
    # asset info goes in a 4th tag so the free-text reason is preserved
    assert "- 7,000,000 [2026/01/15] [Nobitex] [buy] [USDT QTY 100.25] [CONTACT_TYPE 2]" in lines
    assert "- 14,000,000 [2026/02/01] [] [gold] [GOLD QTY 1.25]" in lines  # empty person bracket kept


def test_yaml_and_toml_contents(source, tmp_path):
    yaml_path, toml_path = tmp_path / "o.yaml", tmp_path / "o.toml"
    source.export_yaml(str(yaml_path))
    source.export_toml(str(toml_path))
    assert len(yaml.safe_load(yaml_path.read_text(encoding="utf-8"))) == 5
    import tomllib

    assert len(tomllib.loads(toml_path.read_text(encoding="utf-8"))["transactions"]) == 5


def test_sql_dump_recreates_schema_and_rows(source, tmp_path):
    path = tmp_path / "dump.sql"
    assert source.export_sql(str(path)) == 5
    scratch = sqlite3.connect(":memory:")
    scratch.executescript(path.read_text(encoding="utf-8"))
    assert scratch.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 5
    assert scratch.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 3


def test_export_filters_by_year(economy, tmp_path):
    economy.add_transaction(1, True, "2025-06-01")
    economy.add_transaction(2, True, "2026-06-01")
    assert economy.export_json(str(tmp_path / "a.json"), year="2025") == 1
    assert economy.export_json(str(tmp_path / "b.json")) == 1  # defaults to economy.year (2026)


# ------------------------------------------------------------- round trips
@pytest.mark.parametrize("fmt", ["json", "csv", "txt", "toml", "yaml", "sql"])
def test_round_trip_preserves_everything(fmt, source, economy_factory, tmp_path):
    path = tmp_path / f"roundtrip.{fmt}"
    getattr(source, f"export_{fmt}")(str(path))

    target = economy_factory("target.sqlite3")
    summary = target.import_ledger_file(str(path))

    assert summary == {"imported": 5, "skipped": 0, "errors": []}
    assert snapshot(target) == snapshot(source)
    assert target.get_asset_holdings("USDT") == pytest.approx(source.get_asset_holdings("USDT"))
    assert target.get_asset_holdings("GOLD") == pytest.approx(source.get_asset_holdings("GOLD"))
    assert target.get_money_difference() == pytest.approx(source.get_money_difference())


def test_round_trip_through_sqlite_file(source, economy_factory):
    target = economy_factory("target.sqlite3")
    source.db.conn.commit()
    summary = target.import_ledger_file(str(source.db.db_path))
    assert summary["imported"] == 5
    assert snapshot(target) == snapshot(source)


def test_txt_round_trip_keeps_fractional_amounts(economy_factory, tmp_path):
    src = economy_factory("a.sqlite3")
    src.add_transaction(1250.75, False, "2026-01-01", reason="precise")
    path = tmp_path / "x.txt"
    src.export_txt(str(path))
    dst = economy_factory("b.sqlite3")
    dst.import_ledger_file(str(path))
    assert dst.get_all_transactions()[0]["amount"] == 1250.75


def test_txt_round_trip_keeps_long_quantities(economy_factory, tmp_path):
    src = economy_factory("a.sqlite3")
    src.add_transaction(100, False, "2026-01-01", asset_type="GOLD", asset_quantity=0.12345678)
    path = tmp_path / "x.txt"
    src.export_txt(str(path))
    dst = economy_factory("b.sqlite3")
    dst.import_ledger_file(str(path))
    assert dst.get_asset_holdings("GOLD") == pytest.approx(0.12345678, abs=1e-12)


def test_txt_round_trip_asset_with_empty_reason_and_person(economy_factory, tmp_path):
    src = economy_factory("a.sqlite3")
    src.add_transaction(500, False, "2026-01-01", asset_type="USDT", asset_quantity=2)
    path = tmp_path / "x.txt"
    src.export_txt(str(path))
    assert path.read_text(encoding="utf-8").strip() == "- 500 [2026/01/01] [] [] [USDT QTY 2]"
    dst = economy_factory("b.sqlite3")
    dst.import_ledger_file(str(path))
    row = dst.get_all_transactions()[0]
    assert (row["asset_type"], row["asset_quantity"], row["reason"], row["user_name"]) == ("USDT", 2, "", None)


def test_toml_export_handles_plain_transactions_without_nulls(economy, tmp_path):
    import tomllib

    economy.add_transaction(10, True, "2026-01-01", reason="plain")
    path = tmp_path / "x.toml"
    economy.export_toml(str(path))
    entry = tomllib.loads(path.read_text(encoding="utf-8"))["transactions"][0]
    assert "asset_type" not in entry and entry["reason"] == "plain"
