"""PyWebView adapter for the finance application use cases.

This module is intentionally an adapter boundary: it translates JavaScript
calls into application-service calls and translates exceptions into the legacy
JSON-safe response envelope. Finance calculations and validation live in
``src.finance_core.application`` instead of this desktop-specific module.
"""

from __future__ import annotations

import hmac
import logging
import os
import secrets
import tempfile
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from ..finance_core import Economy
from ..finance_core.application import FinanceApplicationService
from ..version import __version__
from config.app import PRODUCT_NAME, PRODUCT_SLUG

logger = logging.getLogger(__name__)
_RESTORE_PREVIEW_TTL_SECONDS = 10 * 60


class EconomyAPI:
    """Expose the application service to PyWebView using stable JS methods."""

    def __init__(
        self,
        year: str | None = None,
        db_path: str | Path | None = None,
        settings_path: str | Path | None = None,
    ):
        economy_options: dict[str, Any] = {}
        if db_path is not None:
            economy_options["db_path"] = db_path
        if settings_path is not None:
            economy_options["settings_path"] = settings_path
        self.economy = Economy(year=year, **economy_options)
        self.application = FinanceApplicationService(
            self.economy,
            self.economy.repository,
            product_name=PRODUCT_NAME,
            app_version=__version__,
            backup_provider=self.economy.repository,
            restore_provider=self.economy.repository,
            settings_path=self.economy.settings_path,
        )
        # Retain this attribute for integrations/tests that used the bridge's
        # old lock. The lock itself is now owned by the application service.
        self._lock = self.application.lock
        self._window = None
        self._closed = False
        self._pending_restore: dict[str, Any] | None = None
        self._selected_encrypted_restore: dict[str, Any] | None = None

    def _attach_window(self, window) -> None:
        """Attach the native window used only for desktop file dialogs."""
        self._window = window

    @staticmethod
    def _success(data: Any = None, message: str = "") -> dict:
        return {"ok": True, "data": data, "message": message}

    @staticmethod
    def _failure(message: str) -> dict:
        return {"ok": False, "error": message}

    def _execute(
        self,
        operation: Callable[[], Any],
        *,
        message: str = "",
        include_data: bool = True,
        log_message: str | None = None,
    ) -> dict:
        try:
            result = operation()
            return self._success(result if include_data else None, message)
        except Exception as exc:  # bridge boundary: no exception crosses into JS
            if log_message:
                logger.exception(log_message)
            return self._failure(str(exc))

    def get_state(self, year: str | None = None) -> dict:
        return self._execute(lambda: self.application.get_state(year))

    def add_transaction(self, payload: dict) -> dict:
        return self._execute(
            lambda: {"id": self.application.add_transaction(payload)},
            message="Transaction added.",
        )

    def update_transaction(self, transaction_id: int, payload: dict) -> dict:
        return self._execute(
            lambda: self.application.update_transaction(transaction_id, payload),
            message="Transaction updated.",
            include_data=False,
        )

    def delete_transaction(self, transaction_id: int) -> dict:
        return self._execute(
            lambda: self.application.delete_transaction(transaction_id),
            message="Transaction deleted.",
            include_data=False,
        )

    def add_user(self, name: str, contact_type: int = 1) -> dict:
        return self._execute(
            lambda: self.application.add_contact(name, contact_type),
            message="Contact saved.",
        )

    def rename_user(
        self, user_id: int, name: str, contact_type: int | None = None
    ) -> dict:
        return self._execute(
            lambda: self.application.rename_contact(user_id, name, contact_type),
            message="Contact updated.",
            include_data=False,
        )

    def delete_user(self, user_id: int) -> dict:
        return self._execute(
            lambda: self.application.delete_contact(user_id),
            message="User deleted.",
            include_data=False,
        )

    def refresh_prices(self) -> dict:
        return self._execute(
            self.application.refresh_prices,
            message="Price refresh started.",
            include_data=False,
        )

    def import_file(self) -> dict:
        def operation() -> dict[str, Any] | None:
            import webview

            if self._window is None:
                raise RuntimeError("The desktop window is not ready.")
            file_types = (
                "Supported files (*.txt;*.csv;*.json;*.toml;*.yaml;*.yml;*.sql;*.sqlite3;*.db)",
                "All files (*.*)",
            )
            dialog_type = (
                webview.FileDialog.OPEN
                if hasattr(webview, "FileDialog")
                else webview.OPEN_DIALOG
            )
            selection = self._window.create_file_dialog(
                dialog_type, allow_multiple=False, file_types=file_types
            )
            if not selection:
                return None
            file_path = Path(selection[0])
            result = self.application.import_file(file_path)
            result["filename"] = file_path.name
            return result

        result = self._execute(operation, message="Import completed.", log_message="Import failed")
        if result.get("ok") and result.get("data") is None:
            result["message"] = "Import cancelled."
        return result

    def export_file(self, export_format: str, year: str | None = None) -> dict:
        def operation() -> dict[str, Any] | None:
            import webview

            normalized_format = str(export_format or "").lower()
            extensions = {
                "csv": ("CSV files (*.csv)", ".csv"),
                "json": ("JSON files (*.json)", ".json"),
                "txt": ("Text files (*.txt)", ".txt"),
                "toml": ("TOML files (*.toml)", ".toml"),
                "yaml": ("YAML files (*.yaml;*.yml)", ".yaml"),
                "sql": ("SQL files (*.sql)", ".sql"),
            }
            if normalized_format not in extensions:
                raise ValueError("Unsupported export format.")
            if self._window is None:
                raise RuntimeError("The desktop window is not ready.")

            description, extension = extensions[normalized_format]
            selected_year = str(year or self.economy.year)
            default_name = f"{PRODUCT_SLUG}-{selected_year}{extension}"
            dialog_type = (
                webview.FileDialog.SAVE
                if hasattr(webview, "FileDialog")
                else webview.SAVE_DIALOG
            )
            selection = self._window.create_file_dialog(
                dialog_type,
                save_filename=default_name,
                file_types=(description, "All files (*.*)"),
            )
            if not selection:
                return None

            destination = Path(selection[0])
            count = self.application.export_file(
                destination, normalized_format, year=selected_year
            )
            return {"count": count, "filename": destination.name}

        result = self._execute(operation, log_message="Export failed")
        if result.get("ok"):
            result["message"] = (
                f"Exported {result['data']['count']} transaction(s)."
                if result.get("data") is not None
                else "Export cancelled."
            )
        return result

    def backup_database(self) -> dict:
        """Save a portable archive containing the ledger and opening balances."""
        def operation() -> dict[str, Any] | None:
            import webview

            if self._window is None:
                raise RuntimeError("The desktop window is not ready.")

            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            default_name = f"{PRODUCT_SLUG}-backup-{timestamp}.zip"
            dialog_type = (
                webview.FileDialog.SAVE
                if hasattr(webview, "FileDialog")
                else webview.SAVE_DIALOG
            )
            selection = self._window.create_file_dialog(
                dialog_type,
                save_filename=default_name,
                file_types=("Saldo backup archives (*.zip)", "All files (*.*)"),
            )
            if not selection:
                return None

            destination = Path(selection[0]).expanduser()
            if destination.suffix.lower() != ".zip":
                destination = destination.with_suffix(".zip")
            return self.application.create_backup_archive(destination)

        result = self._execute(operation, log_message="Database backup failed")
        if result.get("ok"):
            result["message"] = (
                f"Backup created: {result['data']['filename']}"
                if result.get("data") is not None
                else "Backup cancelled."
            )
        return result

    def backup_encrypted_database(self, password: str) -> dict:
        """Save a password-protected backup using the native Save dialog."""
        def operation() -> dict[str, Any] | None:
            import webview

            if self._window is None:
                raise RuntimeError("The desktop window is not ready.")
            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            default_name = f"{PRODUCT_SLUG}-backup-{timestamp}.sbackup"
            dialog_type = (
                webview.FileDialog.SAVE
                if hasattr(webview, "FileDialog")
                else webview.SAVE_DIALOG
            )
            selection = self._window.create_file_dialog(
                dialog_type,
                save_filename=default_name,
                file_types=("Encrypted Saldo backups (*.sbackup)", "All files (*.*)"),
            )
            if not selection:
                return None
            destination = Path(selection[0]).expanduser()
            if destination.suffix.lower() != ".sbackup":
                destination = destination.with_suffix(".sbackup")
            return self.application.create_encrypted_backup_archive(destination, password)

        result = self._execute(operation, log_message="Encrypted database backup failed")
        if result.get("ok"):
            result["message"] = (
                f"Encrypted backup created: {result['data']['filename']}"
                if result.get("data") is not None
                else "Encrypted backup cancelled."
            )
        return result

    def _clear_pending_restore(self, pending: dict[str, Any] | None = None) -> None:
        if pending is None:
            pending, self._pending_restore = self._pending_restore, None
        elif self._pending_restore is pending:
            self._pending_restore = None
        if pending:
            temporary = pending.get("temp_dir")
            if temporary is not None:
                try:
                    temporary.cleanup()
                except OSError:
                    logger.warning("Unable to remove a temporary decrypted backup stage.")

    def _clear_selected_encrypted_restore(self) -> None:
        self._selected_encrypted_restore = None

    def _make_restore_preview(
        self, source: Path, preview: dict[str, Any], *, temp_dir: Any = None
    ) -> dict[str, Any]:
        stat = source.stat()
        token = secrets.token_urlsafe(32)
        self._pending_restore = {
            "token": token,
            "path": source,
            "size": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
            "inode": getattr(stat, "st_ino", None),
            "archive_sha256": preview.pop("archive_sha256"),
            "expires_at": time.monotonic() + _RESTORE_PREVIEW_TTL_SECONDS,
            "temp_dir": temp_dir,
        }
        return {"restore_id": token, **preview}

    def inspect_backup(self, password: str | None = None) -> dict:
        """Select a ZIP or encrypted backup, then inspect it before restore."""
        def operation() -> dict[str, Any] | None:
            import webview

            selected = self._selected_encrypted_restore
            if selected is None:
                if password is not None:
                    raise ValueError("Select an encrypted backup before entering its password.")
                self._clear_pending_restore()
                if self._window is None:
                    raise RuntimeError("The desktop window is not ready.")
                dialog_type = (
                    webview.FileDialog.OPEN
                    if hasattr(webview, "FileDialog")
                    else webview.OPEN_DIALOG
                )
                selection = self._window.create_file_dialog(
                    dialog_type,
                    allow_multiple=False,
                    file_types=(
                        "Saldo backups (*.zip;*.sbackup)",
                        "ZIP backups (*.zip)",
                        "Encrypted backups (*.sbackup)",
                        "All files (*.*)",
                    ),
                )
                if not selection:
                    return None
                source = Path(selection[0]).expanduser().resolve()
                stat = source.stat()
                if self.application.is_encrypted_backup_archive(source):
                    self._selected_encrypted_restore = {
                        "path": source,
                        "size": stat.st_size,
                        "mtime_ns": stat.st_mtime_ns,
                        "inode": getattr(stat, "st_ino", None),
                        "expires_at": time.monotonic() + _RESTORE_PREVIEW_TTL_SECONDS,
                        "attempts": 0,
                    }
                    return {"requires_password": True, "filename": source.name}
                preview = self.application.inspect_backup_archive(source)
                return self._make_restore_preview(source, preview)

            if time.monotonic() >= selected["expires_at"]:
                self._clear_selected_encrypted_restore()
                raise ValueError("The backup selection expired. Select the file again.")
            if not isinstance(password, str):
                raise ValueError("Enter the password for this encrypted backup.")
            source: Path = selected["path"]
            try:
                stat = source.stat()
            except OSError as exc:
                self._clear_selected_encrypted_restore()
                raise ValueError("The selected encrypted backup is no longer available.") from exc
            identity = (stat.st_size, stat.st_mtime_ns, getattr(stat, "st_ino", None))
            expected = (selected["size"], selected["mtime_ns"], selected["inode"])
            if identity != expected:
                self._clear_selected_encrypted_restore()
                raise ValueError("The selected encrypted backup changed. Select it again.")

            temporary = tempfile.TemporaryDirectory(prefix="saldo-encrypted-restore-")
            try:
                stage_directory = Path(temporary.name)
                if os.name != "nt":
                    stage_directory.chmod(0o700)
                staged_archive = stage_directory / "verified-backup.zip"
                self.application.decrypt_backup_archive(source, password, staged_archive)
                preview = self.application.inspect_backup_archive(staged_archive)
                preview["filename"] = source.name
                data = self._make_restore_preview(
                    staged_archive, preview, temp_dir=temporary
                )
                temporary = None
                self._clear_selected_encrypted_restore()
                return data
            except Exception as exc:
                selected["attempts"] += 1
                if selected["attempts"] >= 5:
                    self._clear_selected_encrypted_restore()
                    raise ValueError(
                        "Backup verification failed five times. Close this dialog and select the file again."
                    ) from exc
                raise
            finally:
                if temporary is not None:
                    temporary.cleanup()

        with self._lock:
            result = self._execute(operation)
            if result.get("ok"):
                data = result.get("data")
                if isinstance(data, dict) and data.get("requires_password"):
                    result["message"] = "This backup is encrypted. Enter its password to inspect it."
                elif data is not None:
                    result["message"] = "Backup validated. Review its contents before restoring."
                else:
                    result["message"] = "Restore selection cancelled."
            return result

    def cancel_restore_preview(self) -> dict:
        """Discard selected files, decrypted staging data, and one-use tokens."""
        with self._lock:
            self._clear_pending_restore()
            self._clear_selected_encrypted_restore()
        return self._success(message="Restore selection cleared.")

    def restore_backup(self, restore_id: str) -> dict:
        """Restore only the exact archive that was inspected by this API instance."""
        with self._lock:
            pending = self._pending_restore
            consumed = False

            def operation() -> dict[str, Any]:
                nonlocal consumed
                if not pending or not isinstance(restore_id, str) or not hmac.compare_digest(
                    pending["token"], restore_id
                ):
                    raise ValueError("The backup preview has expired. Select and validate the file again.")
                if time.monotonic() >= pending["expires_at"]:
                    consumed = True
                    self._pending_restore = None
                    raise ValueError("The backup preview has expired. Select and validate the file again.")
                # From this point the one-use preview is consumed. Its private
                # decrypted staging directory is removed regardless of restore result.
                consumed = True
                self._pending_restore = None
                source: Path = pending["path"]
                try:
                    stat = source.stat()
                except OSError as exc:
                    raise ValueError("The selected backup file is no longer available.") from exc
                identity = (stat.st_size, stat.st_mtime_ns, getattr(stat, "st_ino", None))
                expected = (pending["size"], pending["mtime_ns"], pending["inode"])
                if identity != expected:
                    raise ValueError("The selected backup file changed after validation. Select it again.")
                return self.application.restore_backup_archive(
                    source, expected_archive_sha256=pending["archive_sha256"]
                )

            try:
                result = self._execute(operation, log_message="Database restore failed")
            finally:
                if consumed:
                    self._clear_pending_restore(pending)
            if result.get("ok"):
                result["message"] = "Backup restored successfully. The previous data was preserved in an emergency recovery point during the operation."
            return result

    def open_external_url(self, url: str) -> dict:
        allowed_prefixes = (
            "https://github.com/",
            "https://t.me/",
            "https://linkedin.com/",
            "https://www.linkedin.com/",
        )
        if not str(url).startswith(allowed_prefixes):
            return self._failure("This external address is not allowed.")
        return self._execute(lambda: webbrowser.open_new_tab(url), message="Link opened.", include_data=False)

    def close(self) -> None:
        """Stop background workers and release persistence resources once."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._clear_pending_restore()
            self._clear_selected_encrypted_restore()
            self.application.close()

    def _shutdown(self) -> None:
        """Backward-compatible alias for the former desktop shutdown hook."""
        self.close()
