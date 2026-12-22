"""Independent finance engine package used by the desktop application.

This package contains the application's finance and persistence logic. It is
intentionally free of PyWebView, browser, and UI imports so other adapters can
reuse it without changing the engine.
"""

from .core import ASSET_TYPES, CONTACT_TYPES, EconomyCore, normalize_contact_type
from .economy import Economy
from .errors import (
    FinanceError,
    PersistenceError,
    ProviderError,
    ResourceNotFoundError,
    ServiceClosedError,
    ValidationError,
)

__all__ = [
    "ASSET_TYPES",
    "CONTACT_TYPES",
    "Economy",
    "EconomyCore",
    "FinanceError",
    "PersistenceError",
    "ProviderError",
    "ResourceNotFoundError",
    "ServiceClosedError",
    "ValidationError",
    "normalize_contact_type",
]
