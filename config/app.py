"""Static application identity and window configuration.

Change PRODUCT_NAME to rename the visible application. Technical storage
identifiers are intentionally kept separate so a branding change cannot
move or hide existing user data.
"""

from __future__ import annotations

import re

PRODUCT_NAME = "Saldo"


def _make_product_slug(name: str) -> str:
    """Return a filesystem-friendly slug derived from the display name."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
    return slug or "personal-finance"


PRODUCT_SLUG = _make_product_slug(PRODUCT_NAME)

# Backwards-compatible names for existing integrations. New code should use
# PRODUCT_NAME / PRODUCT_SLUG so the source of truth remains explicit.
APP_NAME = PRODUCT_NAME
APP_SLUG = PRODUCT_SLUG

WINDOW_WIDTH = 1440
WINDOW_HEIGHT = 920
WINDOW_MIN_WIDTH = 1120
WINDOW_MIN_HEIGHT = 720
DEBUG = False
