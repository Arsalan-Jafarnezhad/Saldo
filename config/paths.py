"""Filesystem paths used by the application.

The mutable database, user settings, and price cache are outside the source
checkout. This prevents accidentally packaging personal financial data.
"""

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = REPO_ROOT / "assets"
IMAGES_DIR = ASSETS_DIR / "images"
ICON_PATH = IMAGES_DIR / "icon.ico"

# Stable legacy data-directory name. Do not derive this from PRODUCT_NAME:
# renaming the visible brand must not make existing local data disappear.
DATA_DIRECTORY_NAME = "AxiomLite Economy"


def _user_data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / DATA_DIRECTORY_NAME


DATA_DIR = _user_data_dir()
DB_PATH = DATA_DIR / "database.sqlite3"
PRICE_CACHE_PATH = DATA_DIR / "price_cache.txt"

BASE_IRT_AMOUNT = 0
BASE_USD_AMOUNT = 0
BASE_USDT_AMOUNT = 0


def resource_path(relative_path: str) -> Path:
    """Resolve a bundled resource in source and PyInstaller environments."""
    base_path = Path(getattr(sys, "_MEIPASS", REPO_ROOT))
    return base_path / relative_path
