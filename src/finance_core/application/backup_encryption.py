"""Password-based authenticated encryption for portable Saldo backup ZIPs.

The encrypted envelope is deliberately separate from ZIP's legacy format. It
uses scrypt for password derivation and streaming AES-256-GCM for encryption,
so large database backups are never loaded into memory as one byte string.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from ..errors import ValidationError

MAGIC = b"SALDOENC"
ENVELOPE_VERSION = 1
SALT_SIZE = 16
NONCE_SIZE = 12
TAG_SIZE = 16
HEADER_SIZE = len(MAGIC) + 1 + SALT_SIZE + NONCE_SIZE
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_BYTES = 1024
CHUNK_SIZE = 1024 * 1024
MAX_ENCRYPTED_ARCHIVE_BYTES = 8 * 1024**3 + 128 * 1024**2

_SCRYPT_N = 2**15
_SCRYPT_R = 8
_SCRYPT_P = 1
_KEY_SIZE = 32


def _crypto_primitives():
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    except ImportError as exc:  # pragma: no cover - environment-specific packaging guard
        raise RuntimeError(
            "Encrypted backups require the 'cryptography' package. "
            "Install the runtime dependencies from requirements/base.txt."
        ) from exc
    return Cipher, algorithms, modes, Scrypt, InvalidTag


def validate_backup_password(password: str) -> bytes:
    """Return UTF-8 passphrase bytes after applying the public password policy."""
    if not isinstance(password, str):
        raise ValidationError("Enter a backup password.")
    try:
        encoded = password.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValidationError("The backup password contains unsupported characters.") from exc
    if not password.strip():
        raise ValidationError("The backup password must contain non-whitespace characters.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationError(
            f"Use a backup password with at least {MIN_PASSWORD_LENGTH} characters."
        )
    if len(encoded) > MAX_PASSWORD_BYTES:
        raise ValidationError("The backup password is too long.")
    return encoded


def is_encrypted_backup(path: str | Path) -> bool:
    """Identify the encrypted container by its magic header, not its extension."""
    source = Path(path).expanduser()
    try:
        with source.open("rb") as stream:
            return stream.read(len(MAGIC)) == MAGIC
    except OSError:
        return False


def _derive_key(password: bytes, salt: bytes) -> bytes:
    _Cipher, _algorithms, _modes, Scrypt, _InvalidTag = _crypto_primitives()
    return Scrypt(
        salt=salt,
        length=_KEY_SIZE,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
    ).derive(password)


def _fingerprint_size(path: Path) -> int:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ValidationError("The backup file is not available.") from exc
    if size <= 0 or size > MAX_ENCRYPTED_ARCHIVE_BYTES:
        raise ValidationError("The backup file is empty or exceeds the supported size limit.")
    return size



def _write_atomic_encrypted(
    source: Path,
    destination: Path,
    password: str,
) -> None:
    Cipher, algorithms, modes, _Scrypt, _InvalidTag = _crypto_primitives()
    password_bytes = validate_backup_password(password)
    source_size = _fingerprint_size(source)
    target = destination.expanduser()
    if target.suffix.lower() != ".sbackup":
        raise ValidationError("Encrypted Saldo backups must use the .sbackup extension.")
    if not target.parent.is_dir():
        raise ValidationError("The selected backup directory does not exist.")
    if target.exists() and target.is_dir():
        raise ValidationError("The encrypted backup destination must be a file.")
    required_space = source_size + HEADER_SIZE + TAG_SIZE + 1024 * 1024
    if shutil.disk_usage(target.parent).free < required_space:
        raise ValidationError("There is not enough free disk space to encrypt this backup safely.")

    salt = os.urandom(SALT_SIZE)
    nonce = os.urandom(NONCE_SIZE)
    header = MAGIC + bytes((ENVELOPE_VERSION,)) + salt + nonce
    key = _derive_key(password_bytes, salt)
    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(header)

    temporary: Path | None = None
    try:
        descriptor, name = tempfile.mkstemp(
            prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
        )
        os.close(descriptor)
        temporary = Path(name)
        with source.open("rb") as input_stream, temporary.open("wb") as output_stream:
            output_stream.write(header)
            copied = 0
            while True:
                chunk = input_stream.read(CHUNK_SIZE)
                if not chunk:
                    break
                copied += len(chunk)
                if copied > source_size:
                    raise ValidationError("The backup archive changed while it was being encrypted.")
                encrypted = encryptor.update(chunk)
                if encrypted:
                    output_stream.write(encrypted)
            if copied != source_size:
                raise ValidationError("The backup archive changed while it was being encrypted.")
            final = encryptor.finalize()
            if final:
                output_stream.write(final)
            output_stream.write(encryptor.tag)
            output_stream.flush()
            os.fsync(output_stream.fileno())
        # Never publish a partial ciphertext; an existing destination survives
        # every failure up to this atomic replacement.
        os.replace(temporary, target)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def encrypt_backup_archive(
    source: str | Path,
    destination: str | Path,
    password: str,
) -> dict[str, int | str]:
    """Encrypt an existing verified ZIP as a versioned authenticated envelope."""
    source_path = Path(source).expanduser()
    if not source_path.is_file():
        raise ValidationError("The verified backup archive is not available.")
    target = Path(destination).expanduser()
    _write_atomic_encrypted(source_path, target, password)
    return {
        "filename": target.name,
        "size_bytes": target.stat().st_size,
        "encryption_version": ENVELOPE_VERSION,
    }


def decrypt_backup_archive(
    source: str | Path,
    destination: str | Path,
    password: str,
) -> Path:
    """Authenticate and decrypt an encrypted backup into a private staging file.

    GCM may emit plaintext before tag verification. The staging file is never
    returned to callers until ``finalize()`` authenticates the complete file;
    it is deleted on every failure.
    """
    Cipher, algorithms, modes, _Scrypt, InvalidTag = _crypto_primitives()
    password_bytes = validate_backup_password(password)
    encrypted_path = Path(source).expanduser()
    file_size = _fingerprint_size(encrypted_path)

    target = Path(destination).expanduser()
    if not target.parent.is_dir():
        raise ValidationError("The private restore staging directory is unavailable.")
    if target.exists():
        raise ValidationError("The restore staging file already exists.")
    plaintext_size = file_size - HEADER_SIZE - TAG_SIZE
    if shutil.disk_usage(target.parent).free < plaintext_size + 1024 * 1024:
        raise ValidationError("There is not enough temporary disk space to decrypt this backup safely.")

    temporary: Path | None = None
    try:
        with encrypted_path.open("rb") as input_stream:
            header = input_stream.read(HEADER_SIZE)
            if len(header) < len(MAGIC) + 1 or header[:len(MAGIC)] != MAGIC:
                raise ValidationError("This file is not an encrypted Saldo backup.")
            if len(header) != HEADER_SIZE or file_size < HEADER_SIZE + TAG_SIZE:
                raise ValidationError("The encrypted backup file is incomplete or invalid.")
            version = header[len(MAGIC)]
            if version != ENVELOPE_VERSION:
                raise ValidationError("This encrypted backup uses an unsupported format version.")
            salt_start = len(MAGIC) + 1
            salt = header[salt_start:salt_start + SALT_SIZE]
            nonce = header[salt_start + SALT_SIZE:HEADER_SIZE]
            input_stream.seek(-TAG_SIZE, os.SEEK_END)
            tag = input_stream.read(TAG_SIZE)
            if len(tag) != TAG_SIZE:
                raise ValidationError("The encrypted backup authentication data is incomplete.")
            ciphertext_end = file_size - TAG_SIZE
            ciphertext_size = ciphertext_end - HEADER_SIZE
            input_stream.seek(HEADER_SIZE)

            key = _derive_key(password_bytes, salt)
            decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
            decryptor.authenticate_additional_data(header)
            descriptor, name = tempfile.mkstemp(
                prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
            )
            os.close(descriptor)
            temporary = Path(name)
            with temporary.open("wb") as output_stream:
                remaining = ciphertext_size
                while remaining:
                    chunk = input_stream.read(min(CHUNK_SIZE, remaining))
                    if not chunk:
                        raise ValidationError("The encrypted backup was truncated while reading.")
                    remaining -= len(chunk)
                    plaintext = decryptor.update(chunk)
                    if plaintext:
                        output_stream.write(plaintext)
                final = decryptor.finalize()
                if final:
                    output_stream.write(final)
                output_stream.flush()
                os.fsync(output_stream.fileno())

        # Rename only after GCM authentication succeeds. The destination is
        # created exclusively and cannot overwrite an existing stage file.
        os.replace(temporary, target)
        temporary = None
        return target
    except InvalidTag as exc:
        raise ValidationError(
            "The password is incorrect or the encrypted backup is damaged."
        ) from exc
    except ValidationError:
        raise
    except (OSError, ValueError) as exc:
        raise ValidationError("The encrypted backup could not be decrypted safely.") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
