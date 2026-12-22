"""Regression tests for the SQLite repository boundary."""

import ast
from pathlib import Path

from src.finance_core import Economy
from src.finance_core.infrastructure.persistence import (
    SQLiteFinanceReadRepository,
    SQLiteFinanceRepository,
)


def test_economy_uses_the_unified_repository(economy):
    assert isinstance(economy.repository, SQLiteFinanceRepository)
    assert economy.repository.get_available_years() == []


def test_unified_repository_preserves_read_adapter_contract(economy):
    legacy_read_adapter = SQLiteFinanceReadRepository(economy.db.conn)
    economy.add_transaction(
        250, True, "2026-05-04", reason="salary"
    )
    assert legacy_read_adapter.get_available_years() == ["2026"]
    assert legacy_read_adapter.get_income_expense_totals("2026") == (250.0, 0.0)


def test_core_contains_no_inline_sql_execution():
    core_path = Path(__file__).parents[1] / "src" / "finance_core" / "core.py"
    source = core_path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    assert "sqlite3" not in source
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert node.func.attr not in {"execute", "executescript", "iterdump"}, (
                "SQL execution belongs in the persistence adapter, "
                f"not finance_core/core.py (line {node.lineno})"
            )


def test_repository_returns_plain_mapping_records(economy):
    transaction_id = economy.add_transaction(
        125, False, "2026-06-08", reason="groceries"
    )
    record = economy.get_transaction(transaction_id)
    assert isinstance(record, dict)
    assert record["reason"] == "groceries"
    assert isinstance(economy.get_transactions(), list)
