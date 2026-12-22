"""Inspect and safely stage portable Saldo backup archives."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from ..errors import ValidationError
from .backup import ARCHIVE_FORMAT, ARCHIVE_VERSION, DATABASE_ENTRY, MANIFEST_ENTRY, SETTINGS_ENTRY

_REQUIRED_ENTRIES = {DATABASE_ENTRY, SETTINGS_ENTRY, MANIFEST_ENTRY}
_REQUIRED_SETTINGS = ("base_money", "base_usd_amount", "base_usdt_amount")
_MAX_MANIFEST_BYTES = 64 * 1024
_MAX_SETTINGS_BYTES = 64 * 1024
_MAX_DATABASE_BYTES = 8 * 1024**3
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _fail(message: str, cause: BaseException | None = None) -> ValidationError:
    error = ValidationError(message)
    if cause is not None:
        error.__cause__ = cause
    return error


def _read_json_member(archive: zipfile.ZipFile, name: str, limit: int) -> dict[str, Any]:
    try:
        with archive.open(name, "r") as member:
            raw = member.read(limit + 1)
    except (KeyError, OSError, RuntimeError, zipfile.BadZipFile) as exc:
        raise _fail(f"Backup archive cannot read {name}.", exc)
    if len(raw) > limit:
        raise _fail(f"Backup {name} is larger than the supported limit.")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise _fail(f"Backup {name} is not valid UTF-8 JSON.", exc)
    if not isinstance(value, dict):
        raise _fail(f"Backup {name} must contain a JSON object.")
    return value


def _validate_settings(raw: dict[str, Any]) -> dict[str, float]:
    if set(raw) != set(_REQUIRED_SETTINGS):
        raise _fail("Backup settings must contain exactly the three opening-balance values.")
    values: dict[str, float] = {}
    for key in _REQUIRED_SETTINGS:
        value = raw[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise _fail(f"Backup setting {key} must be a finite number.")
        parsed = float(value)
        if not math.isfinite(parsed):
            raise _fail(f"Backup setting {key} must be a finite number.")
        values[key] = parsed
    return values


def _validate_manifest(manifest: dict[str, Any], infos: dict[str, zipfile.ZipInfo]) -> dict[str, Any]:
    if manifest.get("format") != ARCHIVE_FORMAT:
        raise _fail("This file is not a Saldo backup archive.")
    version = manifest.get("format_version")
    if isinstance(version, bool) or version != ARCHIVE_VERSION:
        raise _fail("This Saldo backup uses an unsupported archive format version.")
    product = manifest.get("product")
    app_version = manifest.get("application_version")
    created_at = manifest.get("created_at")
    if not isinstance(product, str) or not product.strip() or len(product) > 128:
        raise _fail("Backup manifest contains an invalid product name.")
    if not isinstance(app_version, str) or not app_version.strip() or len(app_version) > 128:
        raise _fail("Backup manifest contains an invalid application version.")
    if not isinstance(created_at, str) or len(created_at) > 64:
        raise _fail("Backup manifest contains an invalid creation timestamp.")
    try:
        parsed_date = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise _fail("Backup manifest contains an invalid creation timestamp.", exc)
    if parsed_date.tzinfo is None:
        raise _fail("Backup timestamp must include a timezone.")

    files = manifest.get("files")
    if not isinstance(files, dict) or set(files) != {DATABASE_ENTRY, SETTINGS_ENTRY}:
        raise _fail("Backup manifest has an unexpected file inventory.")
    for name in (DATABASE_ENTRY, SETTINGS_ENTRY):
        record = files.get(name)
        if not isinstance(record, dict):
            raise _fail(f"Backup manifest has an invalid record for {name}.")
        size = record.get("size_bytes")
        digest = record.get("sha256")
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise _fail(f"Backup manifest has an invalid size for {name}.")
        if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
            raise _fail(f"Backup manifest has an invalid SHA-256 value for {name}.")
        if infos[name].file_size != size:
            raise _fail(f"Backup size metadata does not match {name}.")
        if name == DATABASE_ENTRY and size > _MAX_DATABASE_BYTES:
            raise _fail("This backup database exceeds the supported size limit.")
        if name == SETTINGS_ENTRY and size > _MAX_SETTINGS_BYTES:
            raise _fail("Backup settings exceed the supported size limit.")
    return {
        "format_version": ARCHIVE_VERSION,
        "product": product.strip(),
        "application_version": app_version.strip(),
        "created_at": created_at,
        "database_size_bytes": files[DATABASE_ENTRY]["size_bytes"],
    }


def _hash_archive_handle(archive: zipfile.ZipFile) -> str:
    """Fingerprint the exact open ZIP file, not a later path lookup."""
    stream = archive.fp
    if stream is None:
        raise _fail("Backup archive is no longer available for verification.")
    digest = hashlib.sha256()
    position = stream.tell()
    try:
        stream.seek(0)
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    except OSError as exc:
        raise _fail("Backup archive could not be fingerprinted safely.", exc)
    finally:
        stream.seek(position)
    return digest.hexdigest()


def _hash_member(archive: zipfile.ZipFile, name: str, max_bytes: int) -> tuple[int, str]:
    digest = hashlib.sha256()
    total = 0
    try:
        with archive.open(name, "r") as member:
            for chunk in iter(lambda: member.read(1024 * 1024), b""):
                total += len(chunk)
                if total > max_bytes:
                    raise _fail(f"Backup {name} expands beyond its declared size.")
                digest.update(chunk)
    except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
        raise _fail(f"Backup archive failed while reading {name}.", exc)
    return total, digest.hexdigest()


def _validate_database(path: Path) -> tuple[int, int]:
    uri = f"file:{quote(str(path.resolve()), safe='/:')}?mode=ro"
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(uri, uri=True)
        check = connection.execute("PRAGMA quick_check").fetchone()
        if check is None or str(check[0]).lower() != "ok":
            detail = str(check[0]) if check else "no result"
            raise _fail(f"Backup database integrity check failed: {detail}")
        violations = connection.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise _fail(f"Backup database contains {len(violations)} foreign-key violation(s).")
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        if not {"users", "transactions"}.issubset(tables):
            raise _fail("Backup database is missing required Saldo tables.")
        user_columns = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
        transaction_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(transactions)")
        }
        if not {"id", "name"}.issubset(user_columns):
            raise _fail("Backup contacts table has an unsupported structure.")
        required_transaction_columns = {"id", "amount", "is_income", "date", "user_id"}
        if not required_transaction_columns.issubset(transaction_columns):
            raise _fail("Backup transactions table has an unsupported structure.")
        user_count = int(connection.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        transaction_count = int(
            connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        )
        return user_count, transaction_count
    except ValidationError:
        raise
    except sqlite3.DatabaseError as exc:
        raise _fail("Backup database could not be opened or queried safely.", exc)
    finally:
        if connection is not None:
            connection.close()


def _open_and_validate(path: str | Path) -> tuple[zipfile.ZipFile, dict[str, Any], dict[str, Any]]:
    source = Path(path).expanduser()
    if not source.is_file():
        raise _fail("The selected backup file does not exist.")
    try:
        archive = zipfile.ZipFile(source, "r")
    except (OSError, zipfile.BadZipFile) as exc:
        raise _fail("The selected file is not a readable ZIP archive.", exc)
    try:
        archive_hash_before = _hash_archive_handle(archive)
        entries = archive.infolist()
        names = [entry.filename for entry in entries]
        if len(names) != len(set(names)) or set(names) != _REQUIRED_ENTRIES:
            raise _fail("Backup archive must contain exactly the expected three files.")
        infos = {entry.filename: entry for entry in entries}
        for entry in entries:
            if entry.is_dir() or (entry.flag_bits & 0x1):
                raise _fail("Backup archive contains an unsupported or encrypted entry.")
            if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise _fail("Backup archive uses an unsupported compression method.")
        manifest = _read_json_member(archive, MANIFEST_ENTRY, _MAX_MANIFEST_BYTES)
        metadata = _validate_manifest(manifest, infos)
        settings = _validate_settings(_read_json_member(archive, SETTINGS_ENTRY, _MAX_SETTINGS_BYTES))
        if archive.testzip() is not None:
            raise _fail("Backup ZIP CRC validation failed.")
        for name in (DATABASE_ENTRY, SETTINGS_ENTRY):
            expected = manifest["files"][name]
            actual_size, actual_hash = _hash_member(archive, name, expected["size_bytes"])
            if actual_size != expected["size_bytes"] or actual_hash != expected["sha256"]:
                raise _fail(f"Backup checksum verification failed for {name}.")
        metadata["archive_sha256"] = archive_hash_before
        metadata["opening_balances"] = settings
        return archive, metadata, settings
    except Exception:
        archive.close()
        raise


def inspect_backup_archive(path: str | Path) -> dict[str, Any]:
    """Verify an archive and return a safe preview without touching live data."""
    archive, metadata, _settings = _open_and_validate(path)
    try:
        with tempfile.TemporaryDirectory(prefix="saldo-backup-inspect-") as directory:
            database_path = Path(directory) / DATABASE_ENTRY
            required_space = metadata["database_size_bytes"] + 1024 * 1024
            if shutil.disk_usage(directory).free < required_space:
                raise _fail("There is not enough temporary disk space to inspect this backup safely.")
            with archive.open(DATABASE_ENTRY, "r") as source, database_path.open("xb") as target:
                copied = 0
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    copied += len(chunk)
                    if copied > metadata["database_size_bytes"]:
                        raise _fail("Backup database expands beyond its declared size.")
                    target.write(chunk)
                if copied != metadata["database_size_bytes"]:
                    raise _fail("Backup database size changed while being staged.")
            contacts, transactions = _validate_database(database_path)
        metadata["contact_count"] = contacts
        metadata["transaction_count"] = transactions
        if _hash_archive_handle(archive) != metadata["archive_sha256"]:
            raise _fail("Backup archive changed while its preview was being prepared.")
        metadata["integrity"] = "verified"
        metadata["filename"] = Path(path).name
        return metadata
    except OSError as exc:
        raise _fail("Backup could not be staged for inspection.", exc)
    finally:
        archive.close()


def extract_verified_backup(
    path: str | Path,
    destination: str | Path,
    *,
    expected_archive_sha256: str | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Revalidate and extract only the two fixed data members to a private directory."""
    archive, metadata, settings = _open_and_validate(path)
    try:
        if expected_archive_sha256 is not None and metadata["archive_sha256"] != expected_archive_sha256:
            raise _fail("The selected backup changed after its preview was approved.")
        root = Path(destination)
        root.mkdir(parents=True, exist_ok=True)
        database_path = root / DATABASE_ENTRY
        settings_path = root / SETTINGS_ENTRY
        required_space = metadata["database_size_bytes"] + _MAX_SETTINGS_BYTES + 1024 * 1024
        if shutil.disk_usage(root).free < required_space:
            raise _fail("There is not enough free disk space to stage this backup safely.")
        for name, output in ((DATABASE_ENTRY, database_path), (SETTINGS_ENTRY, settings_path)):
            expected_size = archive.getinfo(name).file_size
            copied = 0
            with archive.open(name, "r") as source, output.open("xb") as target:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    copied += len(chunk)
                    if copied > expected_size:
                        raise _fail(f"Backup {name} expands beyond its declared size.")
                    target.write(chunk)
                if copied != expected_size:
                    raise _fail(f"Backup {name} size changed while being staged.")
                target.flush()
                os.fsync(target.fileno())
        contacts, transactions = _validate_database(database_path)
        if _hash_archive_handle(archive) != metadata["archive_sha256"]:
            raise _fail("Backup archive changed while its data was being staged.")
        metadata["contact_count"] = contacts
        metadata["transaction_count"] = transactions
        metadata["integrity"] = "verified"
        return database_path, {**metadata, "opening_balances": settings, "settings_path": settings_path}
    except OSError as exc:
        raise _fail("Backup could not be extracted to the restore staging area.", exc)
    finally:
        archive.close()
