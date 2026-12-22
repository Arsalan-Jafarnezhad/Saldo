"""Shared, framework-independent exceptions for the finance engine.

The built-in exception base classes are intentionally preserved so existing
callers that catch ``ValueError`` / ``RuntimeError`` remain compatible.
"""


class FinanceError(Exception):
    """Base class for expected errors raised by finance application code."""


class ValidationError(FinanceError, ValueError):
    """An input or domain invariant was not satisfied."""


class ResourceNotFoundError(FinanceError, ValueError):
    """A requested finance resource does not exist."""


class ProviderError(FinanceError, RuntimeError):
    """An external price or data provider failed unexpectedly."""


class ServiceClosedError(FinanceError, RuntimeError):
    """An operation was attempted after its owning service was closed."""


class PersistenceError(FinanceError, RuntimeError):
    """A persistence adapter could not complete an operation."""
