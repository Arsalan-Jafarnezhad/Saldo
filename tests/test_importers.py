import json
import sqlite3
import textwrap

import pytest


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
    return str(path)


def test_txt_import_creates_users_and_transactions(economy, tmp_path):
    path = write(tmp_path, "l.txt", """
        + 500,000 [2026/06/21] [Father] [Monthly Income]
        - 18,400 [2026/06/26] [Sepehr] [Payback Of Ice Cream]

        + 500,000 [2026/07/03] [Mother] [Monthly Income]
    """)
    assert economy.import_ledger_file(path) == {"imported": 3, "skipped": 0, "errors": []}
    assert sorted(n for _, n in economy.get_users()) == ["Father", "Mother", "Sepehr"]
    assert economy.get_money_difference("2026") == 981_600


def test_txt_import_reports_bad_lines_and_keeps_good_ones(economy, tmp_path):
    path = write(tmp_path, "l.txt", """
        + 100 [2026/01/01] [A] [ok]
        this is not a ledger line
        - 50 [2026/01/02] [A] [ok]
    """)
    summary = economy.import_ledger_file(path)
    assert summary["imported"] == 2 and summary["skipped"] == 1
    assert len(summary["errors"]) == 1 and "Line 2" in summary["errors"][0]


def test_txt_price_shorthand_becomes_asset_transaction(economy, tmp_path):
    path = write(tmp_path, "l.txt", """
        - 14,000,000 [2026/07/10] [Nobitex] [GOLD 14000000]
        - 7,000,000 [2026/07/15] [Nobitex] [USDT 70000]
    """)
    economy.import_ledger_file(path)
    assert economy.get_asset_holdings("GOLD") == pytest.approx(1.0)
    assert economy.get_asset_holdings("USDT") == pytest.approx(100.0)
    assert economy.get_money_difference() == 0  # investments are not expenses


def test_csv_import_case_insensitive_headers_and_commas(economy, tmp_path):
    path = write(tmp_path, "l.csv", '''
        type,Amount,DATE,person,Reason
        +,"1,000",2026/01/05,Uncle,Gift
        -,250,2026-01-06,,Snack
    ''')
    assert economy.import_ledger_file(path)["imported"] == 2
    assert economy.get_money_difference() == 750


def test_csv_import_optional_asset_columns(economy, tmp_path):
    path = write(tmp_path, "l.csv", """
        TYPE,AMOUNT,DATE,PERSON,REASON,ASSET,QTY
        -,700000,2026/01/05,Nobitex,buy,usdt,7
    """)
    economy.import_ledger_file(path)
    assert economy.get_asset_holdings("USDT") == 7


def test_csv_missing_required_columns(economy, tmp_path):
    path = write(tmp_path, "l.csv", """
        AMOUNT,DATE
        100,2026/01/01
    """)
    summary = economy.import_ledger_file(path)
    assert summary["imported"] == 0 and "TYPE" in summary["errors"][0]


def test_csv_bad_rows_are_skipped_individually(economy, tmp_path):
    path = write(tmp_path, "l.csv", """
        TYPE,AMOUNT,DATE,PERSON,REASON
        *,100,2026/01/01,A,bad type
        +,abc,2026/01/01,A,bad amount
        +,100,2026/01/01,A,good
    """)
    summary = economy.import_ledger_file(path)
    assert summary["imported"] == 1 and summary["skipped"] == 2


def test_json_import_accepts_bool_or_sign_type(economy, tmp_path):
    path = write(tmp_path, "l.json", json.dumps([
        {"type": "+", "amount": 10, "date": "2026-01-01"},
        {"is_income": False, "amount": 4, "date": "2026-01-02"},
    ]))
    assert economy.import_ledger_file(path)["imported"] == 2
    assert economy.get_money_difference() == 6


def test_json_import_wrapped_in_transactions_key(economy, tmp_path):
    path = write(tmp_path, "l.json", json.dumps({"transactions": [{"type": "-", "amount": 3, "date": "2026-02-02"}]}))
    assert economy.import_ledger_file(path)["imported"] == 1


def test_invalid_records_are_skipped_not_fatal(economy, tmp_path):
    path = write(tmp_path, "l.json", json.dumps([
        {"type": "+", "amount": 0, "date": "2026-01-01"},
        {"type": "+", "amount": "oops", "date": "2026-01-01"},
        {"type": "+", "amount": 5, "date": "2026-01-01"},
    ]))
    summary = economy.import_ledger_file(path)
    assert summary["imported"] == 1 and summary["skipped"] == 2


def test_malformed_json_returns_error_instead_of_crashing(economy, tmp_path):
    path = write(tmp_path, "l.json", "{not json")
    summary = economy.import_ledger_file(path)
    assert summary["imported"] == 0 and summary["errors"]


def test_unsupported_extension(economy, tmp_path):
    path = write(tmp_path, "l.xyz", "whatever")
    summary = economy.import_ledger_file(path)
    assert summary["imported"] == 0 and "Unsupported" in summary["errors"][0]


def test_missing_file_reports_error(economy, tmp_path):
    summary = economy.import_ledger_file(str(tmp_path / "nope.txt"))
    assert summary["imported"] == 0 and summary["errors"]


def test_sql_import_from_pre_asset_dump(economy, tmp_path):
    path = write(tmp_path, "old.sql", """
        CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE);
        CREATE TABLE transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, amount REAL NOT NULL,
            is_income INTEGER NOT NULL, date TEXT NOT NULL, reason TEXT, user_id INTEGER);
        INSERT INTO users VALUES (1, 'Legacy');
        INSERT INTO transactions VALUES (1, 900, 1, '2025-05-05', 'old row', 1);
    """)
    assert economy.import_ledger_file(path)["imported"] == 1
    row = economy.get_all_transactions()[0]
    assert (row["amount"], row["user_name"], row["asset_type"]) == (900, "Legacy", None)


def test_sqlite_import_without_expected_tables_imports_nothing(economy, tmp_path):
    other = tmp_path / "other.sqlite3"
    conn = sqlite3.connect(other)
    conn.execute("CREATE TABLE unrelated (x)")
    conn.commit()
    conn.close()
    assert economy.import_ledger_file(str(other))["imported"] == 0


def test_import_is_additive_and_dedupes_users(economy, tmp_path):
    path = write(tmp_path, "l.txt", "+ 10 [2026/01/01] [mark rob] [x]\n")
    economy.add_user("Mark Rob")
    economy.import_ledger_file(path)
    economy.import_ledger_file(path)
    assert len(economy.get_users()) == 1
    assert len(economy.get_all_transactions()) == 2


def test_malformed_yaml_reports_error_instead_of_crashing(economy, tmp_path):
    path = write(tmp_path, "bad.yaml", "- type: '+'\n  amount: [unclosed\n")
    summary = economy.import_ledger_file(path)
    assert summary["imported"] == 0 and summary["errors"]


def test_malformed_toml_reports_error_instead_of_crashing(economy, tmp_path):
    path = write(tmp_path, "bad.toml", "[[transactions]\namount = \n")
    summary = economy.import_ledger_file(path)
    assert summary["imported"] == 0 and summary["errors"]


def test_missing_optional_library_reports_error_instead_of_crashing(economy, tmp_path, monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_yaml(name, *args, **kwargs):
        if name == "yaml":
            raise ImportError("simulated: PyYAML not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_yaml)
    path = write(tmp_path, "ok.yaml", "- {type: '+', amount: 5, date: '2026-01-01'}\n")
    summary = economy.import_ledger_file(path)
    assert summary["imported"] == 0
    assert "PyYAML" in summary["errors"][0]


def test_import_logs_failures_without_leaking_row_data(economy, tmp_path, caplog):
    import logging

    path = write(tmp_path, "bad.json", "{broken")
    with caplog.at_level(logging.WARNING, logger="src.importers"):
        economy.import_ledger_file(path)
    assert any("Could not read import file" in r.message for r in caplog.records)


def test_import_rolls_back_contact_when_transaction_is_invalid(economy):
    """A failed row must not leave a contact created by that row behind."""
    result = economy._insert_records(
        [
            {
                "amount": 100,
                "is_income": False,
                "date": "2026-01-03",
                "person": "Should Roll Back",
                "reason": "invalid asset row",
                "asset_type": "BTC",
                "asset_quantity": 1,
            }
        ]
    )

    assert result["imported"] == 0
    assert result["skipped"] == 1
    assert economy.get_users() == []
    assert economy.get_all_transactions() == []
