"""PriceService: instant startup, background refresh, honest LIVE/CACHED/FALLBACK status."""

import threading
import time

import pytest

from src import price
from src.price_service import PriceReading, PriceService, PriceStatus


def fake_providers(monkeypatch, usdt=170_000.0, gold=21_000_000.0, live=True):
    """Make get_usd_irt/get_gold_irt behave like the real ones, minus the network."""

    def get_usd():
        if live:
            price._write_cache_meta("usdt_irt", usdt, "test")
            price.PRICE_CACHE_PATH.write_text(str(usdt))
            return usdt
        return price.get_cached_or_fallback_usd_irt()

    def get_gold():
        if live:
            price._write_cache_meta("gold_irt", gold, "test")
            return gold
        return price.GOLD_PRICE_PLACEHOLDER

    monkeypatch.setattr(price, "get_usd_irt", get_usd)
    monkeypatch.setattr(price, "get_gold_irt", get_gold)


def refresh_and_wait(service, timeout=5):
    done = threading.Event()
    received = []
    service.refresh_async(lambda reading: (received.append(reading), done.set()))
    assert done.wait(timeout), "refresh callback never fired"
    return received[0]


def test_starts_with_fallback_when_no_cache(price_files):
    service = PriceService()
    assert service.snapshot() == PriceReading(price.FALLBACK_PRICE, price.GOLD_PRICE_PLACEHOLDER, PriceStatus.FALLBACK)
    service.shutdown()


def test_starts_cached_when_cache_exists(price_files):
    cache, _ = price_files
    cache.write_text("155000")
    service = PriceService()
    assert service.usdt_irt == 155_000
    assert service.status is PriceStatus.CACHED
    service.shutdown()


def test_starts_with_last_known_gold_price_from_cache_metadata(price_files):
    price._write_cache_meta("gold_irt", 23_500_000.0, "xaus+nobitex")
    service = PriceService()
    assert service.gold_irt == 23_500_000.0
    service.shutdown()


def test_corrupt_gold_metadata_falls_back_to_placeholder(price_files):
    _, meta = price_files
    meta.write_text('{"gold_irt": {"price": "oops"}}')
    service = PriceService()
    assert service.gold_irt == price.GOLD_PRICE_PLACEHOLDER
    service.shutdown()


def test_construction_never_touches_the_network(price_files, monkeypatch):
    monkeypatch.setattr(price, "get_usd_irt", lambda: pytest.fail("blocking call at startup"))
    monkeypatch.setattr(price, "get_gold_irt", lambda: pytest.fail("blocking call at startup"))
    PriceService().shutdown()


def test_startup_is_not_blocked_by_a_slow_provider(price_files, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(price, "get_usd_irt", lambda: (release.wait(5), 1.0)[1])
    monkeypatch.setattr(price, "get_gold_irt", lambda: 1.0)

    service = PriceService()
    started = time.monotonic()
    service.refresh_async()
    assert time.monotonic() - started < 0.5  # returned immediately, work continues in background
    assert service.status is PriceStatus.FALLBACK  # still showing instant values meanwhile
    release.set()
    service.shutdown()


def test_successful_refresh_is_live_and_updates_values(price_files, monkeypatch):
    fake_providers(monkeypatch, usdt=170_000.0, gold=21_000_000.0, live=True)
    service = PriceService()
    reading = refresh_and_wait(service)
    assert reading == PriceReading(170_000.0, 21_000_000.0, PriceStatus.LIVE)
    assert (service.usdt_irt, service.gold_irt, service.status) == (170_000.0, 21_000_000.0, PriceStatus.LIVE)
    service.shutdown()


def test_failed_refresh_without_cache_reports_fallback(price_files, monkeypatch):
    fake_providers(monkeypatch, live=False)
    service = PriceService()
    reading = refresh_and_wait(service)
    assert reading.status is PriceStatus.FALLBACK
    assert reading.usdt_irt == price.FALLBACK_PRICE
    service.shutdown()


def test_failed_refresh_with_cache_reports_cached(price_files, monkeypatch):
    cache, _ = price_files
    cache.write_text("150000")
    fake_providers(monkeypatch, live=False)
    service = PriceService()
    reading = refresh_and_wait(service)
    assert reading.status is PriceStatus.CACHED and reading.usdt_irt == 150_000
    service.shutdown()


def test_partial_failure_is_not_reported_as_live(price_files, monkeypatch):
    # USDT succeeds but gold silently falls back -> must NOT claim LIVE.
    fake_providers(monkeypatch, live=True)
    monkeypatch.setattr(price, "get_gold_irt", lambda: price.GOLD_PRICE_PLACEHOLDER)
    service = PriceService()
    reading = refresh_and_wait(service)
    assert reading.status is PriceStatus.CACHED  # the usdt cache file now exists
    service.shutdown()


def test_repeated_refreshes_reuse_a_single_worker_thread(price_files, monkeypatch):
    seen = set()

    def get_usd():
        seen.add(threading.current_thread().name)
        return 1.0

    monkeypatch.setattr(price, "get_usd_irt", get_usd)
    monkeypatch.setattr(price, "get_gold_irt", lambda: 1.0)
    service = PriceService()
    for _ in range(5):
        refresh_and_wait(service)
    assert len(seen) == 1 and next(iter(seen)).startswith("price-refresh")
    service.shutdown()


def test_shutdown_twice_is_safe(price_files):
    service = PriceService()
    service.shutdown()
    service.shutdown()


def test_economy_picks_up_live_prices_via_callback(tmp_path, price_files, monkeypatch):
    """EconomyCore + a *real* PriceService with fake providers: starts instantly
    on fallback values, then switches to live ones and notifies the callback."""
    from src import core
    from src.economy import Economy

    monkeypatch.setattr(core, "load_settings", lambda: {"base_money": 0, "base_usd_amount": 0, "base_usdt_amount": 0})
    fake_providers(monkeypatch, usdt=170_000.0, gold=21_000_000.0, live=True)

    eco = Economy(year="2026", db_path=tmp_path / "e.sqlite3")
    try:
        # The refresh was kicked off during construction; wait for it to land.
        deadline = time.monotonic() + 5
        while eco.price_status != "live" and time.monotonic() < deadline:
            time.sleep(0.01)
        assert (eco.usdt_irt, eco.gold_irt, eco.price_status) == (170_000.0, 21_000_000.0, "live")

        eco.add_transaction(1, False, "2026-01-01", asset_type="USDT", asset_quantity=10)
        assert eco.get_crypto_money() == 10 * 170_000.0  # valuation uses the live price
    finally:
        eco.shutdown()
