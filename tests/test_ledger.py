import pytest

from src.ledger import normalize_date, parse_asset_shorthand, parse_ledger_line


def test_income_line():
    rec = parse_ledger_line("+ 500,000 [2026/06/21] [Father] [Monthly Income]")
    assert rec == {
        "amount": 500_000.0, "is_income": True, "date": "2026-06-21",
        "person": "Father", "reason": "Monthly Income",
        "asset_type": None, "asset_quantity": None, "contact_type": None,
    }


def test_contact_type_metadata_tag():
    record = parse_ledger_line(
        "+ 100 [2026/01/01] [ISP] [Monthly bill] [CONTACT_TYPE 2]"
    )
    assert record["contact_type"] == 2


def test_expense_line():
    rec = parse_ledger_line("- 18,400 [2026/06/26] [Person] [Payback Of Ice Cream]")
    assert rec["is_income"] is False
    assert rec["amount"] == 18_400.0
    assert rec["person"] == "Person"
    assert rec["reason"] == "Payback Of Ice Cream"


def test_decimal_amount():
    assert parse_ledger_line("+ 1,250.75 [2026/01/01] [A] [x]")["amount"] == 1250.75


def test_iso_date_passthrough():
    assert parse_ledger_line("+ 1 [2026-01-02] [A] [x]")["date"] == "2026-01-02"


def test_missing_reason_and_person():
    rec = parse_ledger_line("+ 10 [2026/01/01]")
    assert rec["person"] is None and rec["reason"] == ""
    rec = parse_ledger_line("+ 10 [2026/01/01] [Bob]")
    assert rec["person"] == "Bob" and rec["reason"] == ""


def test_empty_person_bracket_keeps_reason_in_place():
    rec = parse_ledger_line("- 5 [2026/01/01] [] [Snack]")
    assert rec["person"] is None
    assert rec["reason"] == "Snack"


@pytest.mark.parametrize(
    "line",
    ["", "   ", "garbage", "500 [2026/01/01] [A] [x]", "- abc [2026/01/01] [A] [x]", "+ 100"],
)
def test_malformed_or_blank_lines_return_none(line):
    assert parse_ledger_line(line) is None


def test_date_is_not_calendar_validated_here():
    # Calendar validation happens at insert/UI level; the parser only normalizes separators.
    assert parse_ledger_line("+ 1 [2026/13/45] [A] [x]")["date"] == "2026-13-45"


def test_normalize_date():
    assert normalize_date(" 2026/06/21 ") == "2026-06-21"


def test_price_shorthand_derives_quantity():
    assert parse_asset_shorthand("GOLD 14000000", 14_000_000) == ("GOLD", 1.0)
    assert parse_asset_shorthand("usdt 100000", 250_000) == ("USDT", 2.5)


def test_price_shorthand_with_commas():
    assert parse_asset_shorthand("GOLD 14,000,000", 7_000_000) == ("GOLD", 0.5)


def test_qty_shorthand_uses_exact_quantity():
    assert parse_asset_shorthand("GOLD QTY 1.25", 999) == ("GOLD", 1.25)
    assert parse_asset_shorthand("USDT QTY 3.5", 1) == ("USDT", 3.5)


def test_shorthand_zero_values_rejected():
    assert parse_asset_shorthand("GOLD 0", 100) is None
    assert parse_asset_shorthand("GOLD QTY 0", 100) is None


@pytest.mark.parametrize("reason", ["", "Salary", "BTC 5", "GOLD", "GOLD abc", "GOLD QTY"])
def test_non_shorthand_reasons_return_none(reason):
    assert parse_asset_shorthand(reason, 100) is None


def test_ledger_line_with_price_shorthand_sets_asset_fields():
    rec = parse_ledger_line("- 7,000,000 [2026/07/15] [Nobitex] [USDT 70000]")
    assert rec["asset_type"] == "USDT"
    assert rec["asset_quantity"] == pytest.approx(100.0)
    assert rec["reason"] == "USDT 70000"


def test_ledger_line_with_qty_shorthand_sets_asset_fields():
    rec = parse_ledger_line("- 14,000,000 [2026/07/10] [Nobitex] [GOLD QTY 1.25]")
    assert (rec["asset_type"], rec["asset_quantity"]) == ("GOLD", 1.25)


def test_asset_in_fourth_tag_preserves_reason():
    rec = parse_ledger_line("- 7,000,000 [2026/01/15] [Nobitex] [monthly buy] [USDT QTY 100.25]")
    assert (rec["reason"], rec["asset_type"], rec["asset_quantity"]) == ("monthly buy", "USDT", 100.25)


def test_fourth_tag_price_form_also_works():
    rec = parse_ledger_line("- 14,000,000 [2026/01/15] [] [] [GOLD 14000000]")
    assert (rec["asset_type"], rec["asset_quantity"]) == ("GOLD", pytest.approx(1.0))


def test_non_asset_fourth_tag_is_ignored():
    rec = parse_ledger_line("+ 5 [2026/01/01] [A] [x] [whatever]")
    assert rec["asset_type"] is None and rec["reason"] == "x"
