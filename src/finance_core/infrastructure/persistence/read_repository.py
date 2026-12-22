"""Backward-compatible name for the SQLite finance repository.

Historically the application layer received a read-only adapter. The unified
repository now implements those same read methods plus core persistence
operations; this alias keeps existing integrations and tests source-compatible.
"""

from __future__ import annotations

from .repository import SQLiteFinanceRepository


class SQLiteFinanceReadRepository(SQLiteFinanceRepository):
    """Compatibility subclass; prefer ``SQLiteFinanceRepository`` for new code."""
