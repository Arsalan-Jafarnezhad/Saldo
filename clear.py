
from pathlib import Path
import shutil


# Directories to remove (exact folder names).
CACHE_DIR_NAMES = {
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    # ".hypothesis",
}

# Set to True to preview deletions without removing anything.
DRY_RUN = False

# Project root: directory containing this script.
ROOT = Path(__file__).resolve().parent


def clean_cache(root: Path) -> None:
    """Recursively remove configured cache directories."""
    removed = 0
    failed = 0

    print(f"Scanning: {root}\n")

    for current_path, directories, _ in __import__("os").walk(
        root,
        topdown=True,
        followlinks=False,
    ):
        current = Path(current_path)

        for directory in directories.copy():
            if directory not in CACHE_DIR_NAMES:
                continue

            cache_path = current / directory

            # Never follow directory symlinks.
            try:
                if DRY_RUN:
                    print(f"[DRY RUN] {cache_path}")
                elif cache_path.is_symlink():
                    cache_path.unlink()
                    print(f"[DELETED] {cache_path}")
                else:
                    shutil.rmtree(cache_path)
                    print(f"[DELETED] {cache_path}")

                removed += 1

            except OSError as exc:
                print(f"[ERROR] {cache_path}: {exc}")
                failed += 1

            # Don't traverse a directory scheduled for removal.
            directories.remove(directory)

    print("\n" + "-" * 45)
    print(f"Cache directories found/removed: {removed}")
    print(f"Failed: {failed}")
    print("Dry run:" if DRY_RUN else "Finished.", DRY_RUN if DRY_RUN else "")


if __name__ == "__main__":
    clean_cache(ROOT)
