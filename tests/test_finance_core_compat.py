"""Regression tests for the finance_core extraction and legacy imports."""

import importlib


def test_legacy_modules_are_identity_aliases_of_finance_core():
    module_names = (
        "config",
        "core",
        "db",
        "economy",
        "exporters",
        "importers",
        "ledger",
        "price",
        "price_service",
        "settings",
    )

    for name in module_names:
        legacy = importlib.import_module(f"src.{name}")
        canonical = importlib.import_module(f"src.finance_core.{name}")
        assert legacy is canonical


def test_public_finance_core_exports_match_legacy_economy_import():
    from src.economy import Economy as LegacyEconomy
    from src.finance_core import Economy

    assert Economy is LegacyEconomy


def test_src_package_exposes_application_version():
    import src
    from src.version import __version__

    assert src.__version__ == __version__
