"""Shared fixtures. Nothing here touches the real data/ folder or network."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import core  # noqa: E402
from src.economy import Economy  # noqa: E402
from src.price_service import PriceReading, PriceStatus  # noqa: E402

TEST_USDT_IRT = 100_000
TEST_GOLD_IRT = 10_000_000
TEST_SETTINGS = {"base_money": 1_000_000, "base_usd_amount": 10, "base_usdt_amount": 5}


class FakePriceService:
    """Deterministic, offline stand-in for PriceService."""

    def __init__(self) -> None:
        self.usdt_irt = TEST_USDT_IRT
        self.gold_irt = TEST_GOLD_IRT
        self.status = PriceStatus.FALLBACK
        self.refresh_calls = 0

    def snapshot(self) -> PriceReading:
        return PriceReading(self.usdt_irt, self.gold_irt, self.status)

    def refresh_async(self, on_done=None) -> None:
        self.refresh_calls += 1

    def shutdown(self) -> None:
        pass


@pytest.fixture
def economy_factory(tmp_path, monkeypatch):
    """Build Economy instances on temp databases with fixed prices/settings."""
    monkeypatch.setattr(core, "PriceService", FakePriceService)
    monkeypatch.setattr(core, "load_settings", lambda: dict(TEST_SETTINGS))

    def make(name: str = "test.sqlite3", year: str = "2026") -> Economy:
        return Economy(year=year, db_path=tmp_path / name)

    return make


@pytest.fixture
def economy(economy_factory) -> Economy:
    return economy_factory()


@pytest.fixture
def price_files(tmp_path, monkeypatch):
    """Redirect every price cache file into tmp_path (never the real data/)."""
    from src import price

    cache = tmp_path / "price_cache.txt"
    meta = tmp_path / "price_cache_meta.json"
    monkeypatch.setattr(price, "PRICE_CACHE_PATH", cache)
    monkeypatch.setattr(price, "PRICE_CACHE_META_PATH", meta)
    return cache, meta
