#!/usr/bin/env python3
"""Safely apply Saldo Patch 21 on top of the exact Patch 20 source baseline."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path, PurePosixPath, PureWindowsPath

PATCH_DIR = Path(__file__).resolve().parent
FILES_DIR = PATCH_DIR / "files"
MANIFEST_PATH = PATCH_DIR / "manifest.json"
BACKUP_NAME = "patch-21"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_relative_path(raw_path: str) -> Path:
    if not isinstance(raw_path, str) or not raw_path or "\\" in raw_path:
        raise ValueError(f"Unsafe manifest path: {raw_path!r}")
    posix = PurePosixPath(raw_path)
    windows = PureWindowsPath(raw_path)
    if posix.is_absolute() or windows.is_absolute() or windows.drive:
        raise ValueError(f"Absolute manifest paths are not allowed: {raw_path}")
    if any(part in ("", ".", "..") or ":" in part for part in posix.parts):
        raise ValueError(f"Unsafe manifest path component: {raw_path}")
    return Path(*posix.parts)


def resolve_inside(root: Path, relative: Path) -> Path:
    resolved_root = root.resolve()
    resolved = (root / relative).resolve()
    if resolved != resolved_root and resolved_root not in resolved.parents:
        raise ValueError(f"Path escapes its root: {relative.as_posix()}")
    return resolved


def atomic_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        descriptor, name = tempfile.mkstemp(
            prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
        )
        temporary = Path(name)
        with os.fdopen(descriptor, "wb") as output, source.open("rb") as input_stream:
            shutil.copyfileobj(input_stream, output, length=1024 * 1024)
            output.flush()
            os.fsync(output.fileno())
        shutil.copystat(source, temporary)
        os.replace(temporary, destination)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="Path to the Saldo project root")
    parser.add_argument("--check-only", action="store_true", help="Validate without writing files")
    args = parser.parse_args()

    project = args.project.expanduser().resolve()
    if not project.is_dir():
        parser.error(f"Project directory does not exist: {project}")

    try:
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        if manifest.get("patch_id") != "saldo-patch-21":
            raise ValueError("Unexpected patch identity.")
        required_files = [safe_relative_path(item) for item in manifest.get("required_files", [])]
        required_content = {
            safe_relative_path(raw): snippets
            for raw, snippets in manifest.get("required_content", {}).items()
        }
        entries = [(entry, safe_relative_path(entry["path"])) for entry in manifest.get("files", [])]
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(f"Unable to read or validate patch manifest: {exc}", file=sys.stderr)
        return 2

    errors: list[str] = []
    install: list[dict] = []
    skipped: list[dict] = []
    seen: set[str] = set()

    for relative in required_files:
        try:
            target = resolve_inside(project, relative)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if not target.is_file():
            errors.append(f"Patch 20 prerequisite is missing: {relative.as_posix()}")

    for relative, snippets in required_content.items():
        try:
            target = resolve_inside(project, relative)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if not target.is_file():
            continue
        try:
            content = target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"Unable to read Patch 20 prerequisite {relative.as_posix()}: {exc}")
            continue
        for snippet in snippets:
            if not isinstance(snippet, str) or snippet not in content:
                errors.append(
                    f"Expected Patch 20 marker missing from {relative.as_posix()}: {snippet!r}"
                )

    for entry, relative in entries:
        raw_path = relative.as_posix()
        normalized = raw_path.casefold()
        if normalized in seen:
            errors.append(f"Duplicate manifest target: {raw_path}")
            continue
        seen.add(normalized)
        try:
            target = resolve_inside(project, relative)
            source = resolve_inside(FILES_DIR, relative)
        except ValueError as exc:
            errors.append(str(exc))
            continue

        if not source.is_file():
            errors.append(f"Patch payload missing: {raw_path}")
            continue
        expected_new = entry.get("new_sha256")
        if not isinstance(expected_new, str) or sha256(source) != expected_new:
            errors.append(f"Patch payload SHA-256 mismatch: {raw_path}")
            continue

        expected_old = entry.get("original_sha256")
        if expected_old is not None and (not isinstance(expected_old, str) or len(expected_old) != 64):
            errors.append(f"Invalid original SHA-256 in manifest: {raw_path}")
            continue
        if target.exists():
            current = sha256(target)
            if current == expected_new:
                skipped.append(entry)
                continue
            if expected_old is None or current != expected_old:
                errors.append(
                    f"Local file differs from the exact Patch 20 baseline: {raw_path}"
                )
                continue
        elif expected_old is not None:
            errors.append(f"Expected existing file is missing: {raw_path}")
            continue
        install.append(entry)

    if errors:
        print("Patch preflight failed. No files were changed:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 3

    print(f"Project: {project}")
    print(f"Files to add/update: {len(install)}; already applied: {len(skipped)}")
    if args.check_only:
        print("Preflight passed; no files were changed.")
        return 0

    backup_root = project.parent / f"{project.name}-patch-backups" / BACKUP_NAME
    changed: list[tuple[Path, Path | None]] = []
    try:
        for entry in install:
            relative = safe_relative_path(entry["path"])
            target = resolve_inside(project, relative)
            source = resolve_inside(FILES_DIR, relative)
            backup: Path | None = None
            if target.exists():
                backup = resolve_inside(backup_root, relative)
                backup.parent.mkdir(parents=True, exist_ok=True)
                if backup.exists():
                    if sha256(backup) != entry["original_sha256"]:
                        raise OSError(
                            f"Existing backup differs from expected original: {relative.as_posix()}"
                        )
                else:
                    atomic_copy(target, backup)
            atomic_copy(source, target)
            changed.append((target, backup))
            if sha256(target) != entry["new_sha256"]:
                raise OSError(f"Post-copy SHA-256 mismatch: {relative.as_posix()}")
    except Exception as exc:
        rollback_errors: list[str] = []
        for target, backup in reversed(changed):
            try:
                if backup is None:
                    target.unlink(missing_ok=True)
                else:
                    atomic_copy(backup, target)
            except OSError as rollback_exc:
                rollback_errors.append(f"{target}: {rollback_exc}")
        print(f"Patch application failed: {exc}", file=sys.stderr)
        if rollback_errors:
            print("Rollback also encountered errors:", file=sys.stderr)
            for error in rollback_errors:
                print(f"  - {error}", file=sys.stderr)
        return 4

    added = sum(1 for entry in install if entry["original_sha256"] is None)
    updated = len(install) - added
    print(f"Patch applied: {added} added, {updated} updated, {len(skipped)} already applied.")
    if backup_root.exists():
        print(f"Original-file backups: {backup_root}")
    print("Run the verification commands in PATCH-21.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
