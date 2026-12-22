"""
User-editable starting-balance configuration.

_base_money / _base_usd_amount / _base_usdt_amount represent money and
assets you already had before you started tracking transactions in the
app - they're personal financial data, not application configuration,
so they live in a small JSON file under DATA_DIR (git-ignored, just
like the database) instead of being hardcoded in source. Changing your
starting balance is then a matter of editing that file, not the code.
"""

import json
from pathlib import Path

from .config import DATA_DIR, BASE_IRT_AMOUNT, BASE_USD_AMOUNT, BASE_USDT_AMOUNT

SETTINGS_PATH: Path = DATA_DIR / "settings.json"

# These match the values that used to be hardcoded in core.py, so
# existing installs see no behavior change on first run - the file is
# simply created with these as defaults, ready to hand-edit afterward.
DEFAULT_SETTINGS: dict = {
    "base_money": BASE_IRT_AMOUNT,
    "base_usd_amount": BASE_USD_AMOUNT,
    "base_usdt_amount": BASE_USDT_AMOUNT,
}


def load_settings(settings_path: Path | str = SETTINGS_PATH) -> dict:
    """
    Load starting-balance settings, creating the file with defaults on
    first run so it exists to edit by hand (or, later, via a Settings
    UI) without touching source code. Missing keys in an existing file
    fall back to their default value.
    """
    settings_path = Path(settings_path)

    if settings_path.exists():
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {**DEFAULT_SETTINGS, **data}
        except (OSError, ValueError):
            pass

    save_settings(DEFAULT_SETTINGS, settings_path)
    return dict(DEFAULT_SETTINGS)


def save_settings(settings: dict, settings_path: Path | str = SETTINGS_PATH) -> None:
    settings_path = Path(settings_path)
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(settings, indent=2), encoding="utf-8")
