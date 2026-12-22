"""Create portable, integrity-checked Saldo backup archives."""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..errors import ValidationError
from .ports import FinanceBackupProvider

ARCHIVE_FORMAT = "saldo-backup"
ARCHIVE_VERSION = 1
DATABASE_ENTRY = "database.sqlite3"
SETTINGS_ENTRY = "settings.json"
MANIFEST_ENTRY = "manifest.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _file_record(path: Path) -> dict[str, Any]:
    return {"sha256": _sha256(path), "size_bytes": path.stat().st_size}


def _stream_record(stream: Any) -> dict[str, Any]:
    """Hash a ZIP member incrementally to avoid loading large databases in RAM."""
    digest = hashlib.sha256()
    size_bytes = 0
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
        size_bytes += len(chunk)
    return {"sha256": digest.hexdigest(), "size_bytes": size_bytes}


def _validate_settings(settings: dict[str, Any]) -> dict[str, float]:
    expected = ("base_money", "base_usd_amount", "base_usdt_amount")
    normalized: dict[str, float] = {}
    for key in expected:
        try:
            value = float(settings[key])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValidationError(f"Backup settings contain an invalid {key} value.") from exc
        if not math.isfinite(value):
            raise ValidationError(f"Backup settings contain an invalid {key} value.")
        normalized[key] = value
    return normalized


def create_backup_archive(
    destination: str | Path,
    *,
    backup_provider: FinanceBackupProvider,
    settings: dict[str, Any],
    product_name: str,
    app_version: str,
) -> dict[str, Any]:
    """Create a portable ZIP snapshot without mutating live data.

    The archive contains the complete SQLite ledger (transactions and contacts),
    the three configured opening balances, and a manifest with checksums.
    Market-price cache and browser-only display preferences are intentionally
    excluded because they are transient/non-financial preferences.
    """
    target = Path(destination).expanduser()
    if target.suffix.lower() != ".zip":
        raise ValidationError("Saldo backup archives must use the .zip extension.")
    if not target.parent.is_dir():
        raise ValidationError("The selected backup directory does not exist.")
    if target.exists() and target.is_dir():
        raise ValidationError("The backup destination must be a file, not a directory.")

    normalized_settings = _validate_settings(settings)
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    temporary_archive: Path | None = None

    try:
        with tempfile.TemporaryDirectory(prefix=".saldo-backup-", dir=target.parent) as work_dir:
            work = Path(work_dir)
            database_path = work / DATABASE_ENTRY
            settings_path = work / SETTINGS_ENTRY
            backup_provider.backup_to(database_path)

            if not database_path.is_file() or database_path.stat().st_size <= 0:
                raise RuntimeError("The database provider did not produce a valid snapshot file.")

            settings_path.write_text(
                json.dumps(normalized_settings, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                encoding="utf-8",
            )
            manifest = {
                "format": ARCHIVE_FORMAT,
                "format_version": ARCHIVE_VERSION,
                "product": str(product_name),
                "application_version": str(app_version),
                "created_at": created_at,
                "files": {
                    DATABASE_ENTRY: _file_record(database_path),
                    SETTINGS_ENTRY: _file_record(settings_path),
                },
            }
            manifest_path = work / MANIFEST_ENTRY
            manifest_path.write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                encoding="utf-8",
            )

            descriptor, archive_name = tempfile.mkstemp(
                prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
            )
            os.close(descriptor)
            temporary_archive = Path(archive_name)

            with zipfile.ZipFile(
                temporary_archive, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
            ) as archive:
                archive.write(database_path, arcname=DATABASE_ENTRY)
                archive.write(settings_path, arcname=SETTINGS_ENTRY)
                archive.write(manifest_path, arcname=MANIFEST_ENTRY)

            with zipfile.ZipFile(temporary_archive, mode="r") as archive:
                names = archive.namelist()
                if len(names) != len(set(names)) or set(names) != {DATABASE_ENTRY, SETTINGS_ENTRY, MANIFEST_ENTRY}:
                    raise RuntimeError("The generated backup archive has an unexpected file layout.")
                if archive.testzip() is not None:
                    raise RuntimeError("The generated backup archive failed its ZIP integrity check.")
                saved_manifest = json.loads(archive.read(MANIFEST_ENTRY).decode("utf-8"))
                for entry_name in (DATABASE_ENTRY, SETTINGS_ENTRY):
                    with archive.open(entry_name, mode="r") as member:
                        actual = _stream_record(member)
                    expected = saved_manifest["files"][entry_name]
                    if actual["size_bytes"] != expected["size_bytes"]:
                        raise RuntimeError(f"Backup size verification failed for {entry_name}.")
                    if actual["sha256"] != expected["sha256"]:
                        raise RuntimeError(f"Backup checksum verification failed for {entry_name}.")

        os.replace(temporary_archive, target)
        temporary_archive = None
        return {
            "filename": target.name,
            "size_bytes": target.stat().st_size,
            "created_at": created_at,
            "format_version": ARCHIVE_VERSION,
        }
    finally:
        if temporary_archive is not None:
            temporary_archive.unlink(missing_ok=True)
