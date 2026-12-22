import pytest

from tests.conftest import TEST_GOLD_IRT, TEST_USDT_IRT

BASE_MONEY = 1_000_000
BASE_DOLLARS_VALUE = (10 + 5) * TEST_USDT_IRT  # base USD + base USDT, valued at the USDT price


# ---------------------------------------------------------------- cash flow
def test_income_and_expense_net_difference(economy):
    economy.add_transaction(500_000, True, "2026-01-04", reason="Salary")
    economy.add_transaction(120_000, False, "2026-01-10", reason="Groceries")
    assert economy.get_money_difference() == 380_000


def test_empty_database_has_zero_difference(economy):
    assert economy.get_money_difference() == 0
    assert economy.get_transactions() == []


@pytest.mark.parametrize("amount", [0, -1, -500.5])
def test_non_positive_amount_rejected(economy, amount):
    with pytest.raises(ValueError):
        economy.add_transaction(amount, False, "2026-01-01")
    assert economy.get_all_transactions() == []


def test_invalid_asset_type_rejected(economy):
    with pytest.raises(ValueError):
        economy.add_transaction(10, False, "2026-01-01", asset_type="BTC", asset_quantity=1)


@pytest.mark.parametrize("quantity", [None, 0, -2])
def test_asset_transaction_requires_positive_quantity(economy, quantity):
    with pytest.raises(ValueError):
        economy.add_transaction(10, False, "2026-01-01", asset_type="USDT", asset_quantity=quantity)


def test_asset_type_is_normalized_to_upper_case(economy):
    tid = economy.add_transaction(10, False, "2026-01-01", asset_type=" usdt ", asset_quantity=1)
    assert economy.get_transaction(tid)["asset_type"] == "USDT"


# ----------------------------------------------------- monthly / yearly / dates
def test_monthly_differences_group_by_month(economy):
    economy.add_transaction(1_000, True, "2026-01-05")
    economy.add_transaction(300, False, "2026-01-20")
    economy.add_transaction(50, False, "2026-03-01")
    assert economy._get_monthly_money_differences() == [[1, 700], [3, -50]]


def test_monthly_table_labels_and_usdt_conversion(economy):
    economy.add_transaction(200_000, True, "2026-02-10")
    assert economy._get_monthly_table_data() == [("February", "200,000 T", "2.00 $")]


def test_average_monthly_income(economy):
    economy.add_transaction(1_000, True, "2026-01-05")
    economy.add_transaction(3_000, True, "2026-02-05")
    assert economy.get_average_monthly_income() == 2_000
    assert economy.get_average_monthly_income(year="1999") == 0.0


def test_multiple_years_are_separated(economy):
    economy.add_transaction(100, True, "2025-12-31")
    economy.add_transaction(200, True, "2026-01-01")
    economy.add_transaction(400, True, "2027-06-15")
    assert economy.get_money_difference("2025") == 100
    assert economy.get_money_difference("2026") == 200
    assert economy.get_money_difference("2027") == 400
    assert len(economy.get_all_transactions()) == 3


def test_year_boundary_dates(economy):
    economy.add_transaction(10, True, "2026-01-01")
    economy.add_transaction(20, True, "2026-12-31")
    economy.add_transaction(40, True, "2025-12-31")
    assert economy.get_money_difference("2026") == 30
    assert [r["date"] for r in economy.get_transactions("2026")] == ["2026-12-31", "2026-01-01"]


def test_default_year_comes_from_constructor(economy_factory):
    eco = economy_factory(year="2024")
    eco.add_transaction(5, True, "2024-02-02")
    eco.add_transaction(7, True, "2026-02-02")
    assert eco.get_money_difference() == 5


# ------------------------------------------------------------------- users
def test_add_user_is_case_and_whitespace_insensitive(economy):
    first = economy.add_user("Mark   Rob")
    assert economy.add_user("mark rob") == first
    assert economy.add_user("  MARK ROB ") == first
    assert economy.get_users() == [(first, "Mark Rob")]


def test_empty_user_name_rejected(economy):
    with pytest.raises(ValueError):
        economy.add_user("   ")


def test_contact_types_are_saved_and_validated(economy):
    regular = economy.add_user("Family")
    organization = economy.add_user("Internet provider", contact_type=2)
    one_time = economy.add_user("Passenger", contact_type=3)

    records = {row["name"]: row["contact_type"] for row in economy.get_user_records()}
    assert records == {
        "Family": 1,
        "Internet provider": 2,
        "Passenger": 3,
    }
    assert economy.get_users() == [
        (regular, "Family"),
        (organization, "Internet provider"),
        (one_time, "Passenger"),
    ]

    with pytest.raises(ValueError):
        economy.add_user("Invalid", contact_type=4)


def test_renaming_contact_can_update_its_type(economy):
    user_id = economy.add_user("Old name")
    economy.rename_user(user_id, "New name", contact_type=2)
    record = economy.get_user_records()[0]
    assert (record["name"], record["contact_type"]) == ("New name", 2)


def test_multiple_users_and_their_transactions(economy):
    alice = economy.add_user("Alice")
    bob = economy.add_user("Bob")
    economy.add_transaction(100, True, "2026-01-01", user_id=alice)
    economy.add_transaction(40, False, "2026-01-02", user_id=bob)
    economy.add_transaction(60, False, "2026-01-03", user_id=alice)
    per_user = {}
    for row in economy.get_transactions():
        sign = 1 if row["is_income"] else -1
        per_user[row["user_name"]] = per_user.get(row["user_name"], 0) + sign * row["amount"]
    assert per_user == {"Alice": 40, "Bob": -40}


def test_rename_and_delete_user(economy):
    uid = economy.add_user("Typo")
    economy.rename_user(uid, "Fixed")
    assert economy.get_users() == [(uid, "Fixed")]
    tid = economy.add_transaction(5, False, "2026-01-01", user_id=uid)
    economy.delete_user(uid)
    assert economy.get_users() == []
    assert economy.get_transaction(tid)["user_id"] is None


def test_transaction_with_unknown_user_rejected(economy):
    import sqlite3

    with pytest.raises(sqlite3.IntegrityError):
        economy.add_transaction(5, False, "2026-01-01", user_id=12345)


# ------------------------------------------------------- update / delete
def test_update_transaction_overwrites_fields(economy):
    tid = economy.add_transaction(50, False, "2026-03-01", reason="a")
    economy.update_transaction(tid, 75, True, "2026-03-02", reason="b")
    row = economy.get_transaction(tid)
    assert (row["amount"], row["is_income"], row["date"], row["reason"]) == (75, 1, "2026-03-02", "b")


def test_update_rejects_bad_amount_and_keeps_old_value(economy):
    tid = economy.add_transaction(50, False, "2026-03-01")
    with pytest.raises(ValueError):
        economy.update_transaction(tid, 0, False, "2026-03-01")
    assert economy.get_transaction(tid)["amount"] == 50


def test_delete_transaction(economy):
    tid = economy.add_transaction(50, False, "2026-03-01")
    economy.delete_transaction(tid)
    assert economy.get_transaction(tid) is None


# ------------------------------------------------------- assets: USDT / GOLD
def test_buying_usdt_increases_holdings_and_is_not_an_expense(economy):
    economy.add_transaction(7_000_000, False, "2026-01-15", asset_type="USDT", asset_quantity=100)
    assert economy.get_asset_holdings("USDT") == 100
    assert economy.get_money_difference() == 0
    assert economy._get_monthly_money_differences() == []


def test_selling_reduces_holdings(economy):
    economy.add_transaction(1_000_000, False, "2026-01-01", asset_type="GOLD", asset_quantity=1.5)
    economy.add_transaction(400_000, True, "2026-02-01", asset_type="GOLD", asset_quantity=0.5)
    assert economy.get_asset_holdings("GOLD") == pytest.approx(1.0)


def test_holdings_span_years_and_are_case_insensitive(economy):
    economy.add_transaction(1, False, "2024-01-01", asset_type="USDT", asset_quantity=10)
    economy.add_transaction(1, False, "2026-01-01", asset_type="USDT", asset_quantity=2.5)
    assert economy.get_asset_holdings("usdt") == pytest.approx(12.5)
    assert economy.get_asset_holdings("GOLD") == 0


def test_asset_values_use_current_prices(economy):
    economy.add_transaction(1, False, "2026-01-01", asset_type="USDT", asset_quantity=20)
    economy.add_transaction(1, False, "2026-01-01", asset_type="GOLD", asset_quantity=0.5)
    assert economy.get_crypto_money() == 20 * TEST_USDT_IRT
    assert economy.get_gold_money() == 0.5 * TEST_GOLD_IRT


def test_monthly_asset_totals_valued_at_current_price(economy):
    economy.add_transaction(1, False, "2026-01-10", asset_type="USDT", asset_quantity=10)
    economy.add_transaction(1, True, "2026-01-20", asset_type="USDT", asset_quantity=4)
    economy.add_transaction(1, False, "2026-02-01", asset_type="USDT", asset_quantity=1)
    assert economy._get_monthly_asset_totals("USDT") == [[1, 6 * TEST_USDT_IRT], [2, 1 * TEST_USDT_IRT]]
    assert economy._get_monthly_asset_totals("GOLD") == []


def test_converting_to_plain_transaction_removes_it_from_holdings(economy):
    tid = economy.add_transaction(100, False, "2026-01-01", asset_type="GOLD", asset_quantity=1)
    economy.update_transaction(tid, 100, False, "2026-01-01", reason="not an investment")
    assert economy.get_asset_holdings("GOLD") == 0
    assert economy.get_money_difference() == -100


# ------------------------------------------------------------- net worth
def test_dollars_value_combines_base_usd_and_base_usdt(economy):
    assert economy.get_dollars_money() == BASE_DOLLARS_VALUE


def test_total_money_equals_sum_of_breakdown(economy):
    economy.add_transaction(500_000, True, "2026-01-01")
    economy.add_transaction(100_000, False, "2026-01-02")
    economy.add_transaction(2_000_000, False, "2026-01-03", asset_type="USDT", asset_quantity=20)
    economy.add_transaction(5_000_000, False, "2026-01-04", asset_type="GOLD", asset_quantity=0.5)

    expected = (
        BASE_MONEY
        + BASE_DOLLARS_VALUE
        + 20 * TEST_USDT_IRT
        + 0.5 * TEST_GOLD_IRT
        + (500_000 - 100_000)
    )
    assert economy.get_total_money() == pytest.approx(expected)
    assert economy.get_total_money_usdt() == pytest.approx(round(expected / TEST_USDT_IRT, 2))


def test_net_worth_with_no_transactions(economy):
    assert economy.get_total_money() == BASE_MONEY + BASE_DOLLARS_VALUE


# ------------------------------------------------------ prices (no network)
def test_construction_uses_injected_prices_and_requests_background_refresh(economy):
    assert economy.usdt_irt == TEST_USDT_IRT
    assert economy.gold_irt == TEST_GOLD_IRT
    assert economy.price_status == "fallback"
    assert economy._price_service.refresh_calls == 1


def test_price_update_callback_applies_new_prices(economy):
    from src.price_service import PriceReading, PriceStatus

    seen = []
    economy.set_price_update_callback(seen.append)
    reading = PriceReading(123_456, 22_000_000, PriceStatus.LIVE)
    economy._apply_price_update(reading)
    assert (economy.usdt_irt, economy.gold_irt, economy.price_status) == (123_456, 22_000_000, "live")
    assert seen == [reading]
    assert economy.get_crypto_money() == 0  # no holdings yet, valuation uses new price safely


def test_manual_refresh_triggers_another_background_fetch(economy):
    economy.refresh_prices()
    assert economy._price_service.refresh_calls == 2


# ------------------------------------------------------------- persistence
def test_data_persists_across_reopen(economy_factory):
    first = economy_factory("persist.sqlite3")
    uid = first.add_user("Zed")
    first.add_transaction(10, True, "2026-01-01", user_id=uid, reason="kept")
    first.db.close()

    second = economy_factory("persist.sqlite3")
    rows = second.get_all_transactions()
    assert len(rows) == 1 and rows[0]["reason"] == "kept" and rows[0]["user_name"] == "Zed"
