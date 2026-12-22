"""Public SQLite-backed finance facade and composition root.

The facade wires the framework-independent core to the default local
persistence adapter while preserving the historical ``Economy`` API.
Importers and exporters remain mixins over the same database lifecycle.
"""

from __future__ import annotations

from pathlib import Path

from .config import DB_PATH
from .settings import SETTINGS_PATH
from .core import EconomyCore
from .db import Database
from .exporters import ExportMixin
from .importers import ImportMixin
from .infrastructure.persistence import SQLiteFinanceRepository


class Economy(EconomyCore, ImportMixin, ExportMixin):
    """Personal economy backed by the local SQLite persistence adapter."""

    def __init__(
        self,
        year=None,
        db_path: Path | str = DB_PATH,
        *args,
        settings_path: Path | str = SETTINGS_PATH,
        **kwargs,
    ) -> None:
        database = Database(db_path, settings_path=settings_path)
        repository = SQLiteFinanceRepository(database.conn, database=database)
        try:
            super().__init__(
                year=year,
                db_path=db_path,
                database=database,
                repository=repository,
                settings_path=settings_path,
                *args,
                **kwargs,
            )
        except BaseException:
            database.close()
            raise
