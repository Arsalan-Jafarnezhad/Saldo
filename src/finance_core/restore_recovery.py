"""Crash-recovery journal for a coordinated SQLite/settings restore.

The journal is intentionally small and uses fixed rollback filenames. A journal
that remains after a crash always means "roll back to the pre-restore state".
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

JOURNAL_NAME = ".saldo-restore-journal.json"
ROLLBACK_DATABASE_NAME = ".saldo-restore-rollback.sqlite3"
ROLLBACK_SETTINGS_NAME = ".saldo-restore-rollback-settings.json"
JOURNAL_FORMAT = "saldo-restore-recovery"
JOURNAL_VERSION = 1


def _fsync_directory(directory: Path) -> None:
    """Best-effort directory flush; not all supported platforms expose it."""
    try:
        descriptor = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


def _atomic_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=destination.parent, prefix=f".{destination.name}.", delete=False
        ) as output:
            temporary = Path(output.name)
            with source.open("rb") as input_stream:
                shutil.copyfileobj(input_stream, output, length=1024 * 1024)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, destination)
        temporary = None
        _fsync_directory(destination.parent)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _fingerprint(path: Path) -> dict[str, Any]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return {"size_bytes": size, "sha256": digest.hexdigest()}


def _fsync_file(path: Path) -> None:
    """Flush a fully written recovery file before publishing its journal."""
    with path.open("rb+") as stream:
        os.fsync(stream.fileno())


def sync_restore_directory(directory: str | Path) -> None:
    """Best-effort directory flush after replacing the database/settings pair."""
    _fsync_directory(Path(directory))


def _write_journal(path: Path, data: dict[str, Any]) -> None:
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", delete=False,
        ) as output:
            temporary = Path(output.name)
            json.dump(data, output, sort_keys=True)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
        temporary = None
        _fsync_directory(path.parent)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def create_restore_journal(
    database_path: str | Path,
    settings_path: str | Path,
    rollback_database: str | Path,
    rollback_settings: str | Path,
) -> Path:
    """Publish a journal only after both rollback copies exist and are durable."""
    database = Path(database_path).resolve()
    settings = Path(settings_path).resolve()
    rollback_db = Path(rollback_database).resolve()
    rollback_settings_path = Path(rollback_settings).resolve()
    journal = database.parent / JOURNAL_NAME
    expected_db = database.parent / ROLLBACK_DATABASE_NAME
    expected_settings = settings.parent / ROLLBACK_SETTINGS_NAME

    if database.parent != settings.parent:
        raise ValueError("Database and settings must share the same data directory for safe restore.")
    if rollback_db != expected_db or rollback_settings_path != expected_settings:
        raise ValueError("Restore rollback paths do not match the fixed recovery locations.")
    if journal.exists():
        raise RuntimeError("A previous restore recovery journal already exists.")
    if not rollback_db.is_file() or rollback_db.stat().st_size <= 0:
        raise RuntimeError("The emergency database snapshot is missing.")
    if not rollback_settings_path.is_file():
        raise RuntimeError("The emergency settings snapshot is missing.")

    _fsync_file(rollback_db)
    _fsync_file(rollback_settings_path)
    _fsync_directory(database.parent)

    data = {
        "format": JOURNAL_FORMAT,
        "version": JOURNAL_VERSION,
        "database": database.name,
        "settings": settings.name,
        "rollback_database": ROLLBACK_DATABASE_NAME,
        "rollback_settings": ROLLBACK_SETTINGS_NAME,
        "rollback_files": {
            ROLLBACK_DATABASE_NAME: _fingerprint(rollback_db),
            ROLLBACK_SETTINGS_NAME: _fingerprint(rollback_settings_path),
        },
    }
    _write_journal(journal, data)
    return journal


def recover_pending_restore(
    database_path: str | Path,
    settings_path: str | Path,
) -> bool:
    """Restore pre-operation snapshots when a previous restore did not finish."""
    database = Path(database_path).resolve()
    settings = Path(settings_path).resolve()
    journal = database.parent / JOURNAL_NAME
    if not journal.exists():
        return False
    if database.parent != settings.parent:
        raise RuntimeError("Pending Saldo restore recovery has an unexpected data-directory layout.")

    try:
        data = json.loads(journal.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Saldo cannot safely read its pending restore-recovery journal.") from exc

    expected = {
        "format": JOURNAL_FORMAT,
        "version": JOURNAL_VERSION,
        "database": database.name,
        "settings": settings.name,
        "rollback_database": ROLLBACK_DATABASE_NAME,
        "rollback_settings": ROLLBACK_SETTINGS_NAME,
    }
    if not isinstance(data, dict) or any(data.get(key) != value for key, value in expected.items()):
        raise RuntimeError("Saldo found an invalid restore-recovery journal; data was not modified.")

    rollback_db = database.parent / ROLLBACK_DATABASE_NAME
    rollback_settings = settings.parent / ROLLBACK_SETTINGS_NAME
    rollback_records = data.get("rollback_files")
    if not isinstance(rollback_records, dict) or set(rollback_records) != {
        ROLLBACK_DATABASE_NAME, ROLLBACK_SETTINGS_NAME
    }:
        raise RuntimeError("Saldo found incomplete recovery integrity metadata; data was not modified.")
    for path in (rollback_db, rollback_settings):
        if not path.is_file():
            raise RuntimeError(f"Saldo cannot recover the previous data: {path.name} is missing.")
        expected_fingerprint = rollback_records.get(path.name)
        if not isinstance(expected_fingerprint, dict):
            raise RuntimeError("Saldo found invalid recovery integrity metadata; data was not modified.")
        actual_fingerprint = _fingerprint(path)
        if actual_fingerprint != expected_fingerprint:
            raise RuntimeError(
                f"Saldo cannot recover safely: the emergency snapshot {path.name} failed integrity verification."
            )
    if rollback_db.stat().st_size <= 0:
        raise RuntimeError("Saldo cannot recover the previous database: its emergency snapshot is empty.")

    # Copies (not moves) keep the recovery material available if either replace
    # fails, so the next startup can retry the same rollback.
    _atomic_copy(rollback_db, database)
    _atomic_copy(rollback_settings, settings)
    journal.unlink()
    _fsync_directory(journal.parent)
    rollback_db.unlink(missing_ok=True)
    rollback_settings.unlink(missing_ok=True)
    _fsync_directory(journal.parent)
    return True


def finish_restore_journal(journal_path: str | Path) -> None:
    """Commit a completed restore by removing its recovery intent first."""
    journal = Path(journal_path)
    journal.unlink()
    _fsync_directory(journal.parent)
    try:
        (journal.parent / ROLLBACK_DATABASE_NAME).unlink(missing_ok=True)
        (journal.parent / ROLLBACK_SETTINGS_NAME).unlink(missing_ok=True)
        _fsync_directory(journal.parent)
    except OSError:
        # The journal has already been removed: the restore is committed.
        # Orphan rollback copies are safe and can be cleaned on the next run.
        pass


def discard_unjournaled_rollback_files(database_path: str | Path, settings_path: str | Path) -> None:
    """Remove abandoned snapshots from a crash before the journal was published."""
    database = Path(database_path).resolve()
    settings = Path(settings_path).resolve()
    if (database.parent / JOURNAL_NAME).exists():
        return
    (database.parent / ROLLBACK_DATABASE_NAME).unlink(missing_ok=True)
    (settings.parent / ROLLBACK_SETTINGS_NAME).unlink(missing_ok=True)
