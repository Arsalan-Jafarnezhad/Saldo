"""Authenticated encryption tests for Saldo's portable backup envelope."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from src.finance_core.application import backup_encryption as encrypted

PASSWORD = "correct horse battery staple"


def test_encrypted_backup_round_trip_streams_without_changing_content(tmp_path, monkeypatch):
    monkeypatch.setattr(encrypted, "CHUNK_SIZE", 4093)
    source = tmp_path / "plain.zip"
    payload = (bytes(range(256)) * 32769) + b"saldo-backup-end"
    source.write_bytes(payload)
    destination = tmp_path / "archive.sbackup"
    restored = tmp_path / "stage" / "restored.zip"
    restored.parent.mkdir()

    metadata = encrypted.encrypt_backup_archive(source, destination, PASSWORD)

    assert metadata["filename"] == destination.name
    assert metadata["encryption_version"] == encrypted.ENVELOPE_VERSION
    assert encrypted.is_encrypted_backup(destination)
    assert destination.read_bytes().startswith(encrypted.MAGIC)
    assert destination.stat().st_size == source.stat().st_size + encrypted.HEADER_SIZE + encrypted.TAG_SIZE

    assert encrypted.decrypt_backup_archive(destination, restored, PASSWORD) == restored
    assert restored.read_bytes() == payload


def test_wrong_password_and_modified_ciphertext_are_rejected(tmp_path):
    source = tmp_path / "source.zip"
    source.write_bytes(os.urandom(96 * 1024))
    archive = tmp_path / "backup.sbackup"
    encrypted.encrypt_backup_archive(source, archive, PASSWORD)

    with pytest.raises(ValueError, match="password is incorrect or.*damaged"):
        encrypted.decrypt_backup_archive(archive, tmp_path / "wrong.zip", "another password value")
    assert not (tmp_path / "wrong.zip").exists()

    changed = bytearray(archive.read_bytes())
    changed[encrypted.HEADER_SIZE + 17] ^= 0x40
    damaged = tmp_path / "damaged.sbackup"
    damaged.write_bytes(changed)
    with pytest.raises(ValueError, match="password is incorrect or.*damaged"):
        encrypted.decrypt_backup_archive(damaged, tmp_path / "damaged.zip", PASSWORD)
    assert not (tmp_path / "damaged.zip").exists()


def test_encrypted_backup_rejects_bad_headers_and_truncation(tmp_path):
    invalid = tmp_path / "invalid.sbackup"
    invalid.write_bytes(b"not a Saldo encrypted archive")
    with pytest.raises(ValueError, match="not an encrypted Saldo backup"):
        encrypted.decrypt_backup_archive(invalid, tmp_path / "invalid.zip", PASSWORD)

    unsupported = tmp_path / "future.sbackup"
    unsupported.write_bytes(encrypted.MAGIC + b"\x7f" + b"0" * 64)
    with pytest.raises(ValueError, match="unsupported format version"):
        encrypted.decrypt_backup_archive(unsupported, tmp_path / "future.zip", PASSWORD)

    truncated = tmp_path / "truncated.sbackup"
    truncated.write_bytes(encrypted.MAGIC + b"\x01" + b"0" * 10)
    with pytest.raises(ValueError, match="incomplete or invalid"):
        encrypted.decrypt_backup_archive(truncated, tmp_path / "truncated.zip", PASSWORD)


def test_password_policy_and_extension_are_enforced(tmp_path):
    source = tmp_path / "source.zip"
    source.write_bytes(b"backup payload")
    with pytest.raises(ValueError, match="at least 12 characters"):
        encrypted.encrypt_backup_archive(source, tmp_path / "short.sbackup", "too short")
    with pytest.raises(ValueError, match="must use the .sbackup extension"):
        encrypted.encrypt_backup_archive(source, tmp_path / "backup.zip", PASSWORD)
    with pytest.raises(ValueError, match="password is too long"):
        encrypted.encrypt_backup_archive(source, tmp_path / "long.sbackup", "x" * 1025)


def test_decryption_does_not_overwrite_existing_staging_file(tmp_path):
    source = tmp_path / "source.zip"
    source.write_bytes(b"data")
    archive = tmp_path / "backup.sbackup"
    encrypted.encrypt_backup_archive(source, archive, PASSWORD)
    destination = tmp_path / "existing.zip"
    destination.write_bytes(b"keep me")

    with pytest.raises(ValueError, match="already exists"):
        encrypted.decrypt_backup_archive(archive, destination, PASSWORD)
    assert destination.read_bytes() == b"keep me"


def test_encrypt_and_decrypt_refuse_when_disk_space_is_insufficient(tmp_path, monkeypatch):
    from types import SimpleNamespace

    source = tmp_path / "source.zip"
    source.write_bytes(b"backup payload")
    destination = tmp_path / "backup.sbackup"

    monkeypatch.setattr(encrypted.shutil, "disk_usage", lambda _path: SimpleNamespace(free=0))
    with pytest.raises(ValueError, match="not enough free disk space"):
        encrypted.encrypt_backup_archive(source, destination, PASSWORD)
    assert not destination.exists()

    monkeypatch.undo()
    encrypted.encrypt_backup_archive(source, destination, PASSWORD)
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    monkeypatch.setattr(encrypted.shutil, "disk_usage", lambda _path: SimpleNamespace(free=0))
    with pytest.raises(ValueError, match="not enough temporary disk space"):
        encrypted.decrypt_backup_archive(destination, stage_dir / "restored.zip", PASSWORD)
    assert not (stage_dir / "restored.zip").exists()
