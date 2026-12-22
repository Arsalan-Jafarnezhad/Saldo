"""Shared finance exceptions retain built-in compatibility contracts."""

from src.finance_core.errors import (
    FinanceError,
    PersistenceError,
    ProviderError,
    ResourceNotFoundError,
    ServiceClosedError,
    ValidationError,
)


def test_validation_error_remains_value_error_compatible():
    assert issubclass(ValidationError, ValueError)
    assert issubclass(ValidationError, FinanceError)


def test_not_found_error_remains_value_error_compatible():
    assert issubclass(ResourceNotFoundError, ValueError)
    assert issubclass(ResourceNotFoundError, FinanceError)


def test_operational_errors_remain_runtime_error_compatible():
    for error_type in (PersistenceError, ProviderError, ServiceClosedError):
        assert issubclass(error_type, RuntimeError)
        assert issubclass(error_type, FinanceError)
