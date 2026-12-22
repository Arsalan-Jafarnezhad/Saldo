"""Price provider contract and refresh scheduling/lifecycle regression tests."""

import threading

import pytest

from src.finance_core.errors import ProviderError, ServiceClosedError
from src.finance_core.infrastructure.pricing import DefaultPriceProvider
from src.finance_core.price_service import PriceReading, PriceService, PriceStatus


class StaticProvider:
    def __init__(self, initial=None, result=None):
        self.initial = initial or PriceReading(100.0, 200.0, PriceStatus.CACHED)
        self.result = result or PriceReading(110.0, 220.0, PriceStatus.LIVE)
        self.calls = 0

    def load_initial_reading(self):
        return self.initial

    def fetch_latest_reading(self, previous):
        self.calls += 1
        return self.result


def test_price_service_accepts_an_injected_provider():
    provider = StaticProvider()
    service = PriceService(provider=provider)
    try:
        assert service.snapshot() == provider.initial
        completed = threading.Event()
        received = []
        assert service.refresh_async(lambda reading: (received.append(reading), completed.set())) is True
        assert completed.wait(2)
        assert received == [provider.result]
        assert provider.calls == 1
    finally:
        service.shutdown(wait=True)


def test_default_provider_initial_reading_is_network_free(price_files, monkeypatch):
    from src.finance_core import price

    monkeypatch.setattr(
        price,
        "get_usd_irt",
        lambda: pytest.fail("initial provider read must not perform network I/O"),
    )
    reading = DefaultPriceProvider().load_initial_reading()
    assert reading.status is PriceStatus.FALLBACK


def test_concurrent_refresh_requests_are_coalesced():
    started = threading.Event()
    release = threading.Event()
    provider = StaticProvider()

    def slow_fetch(previous):
        provider.calls += 1
        started.set()
        assert release.wait(3)
        return provider.result

    provider.fetch_latest_reading = slow_fetch
    service = PriceService(provider=provider)
    first_done = threading.Event()
    second_done = threading.Event()
    received = []

    try:
        assert service.refresh_async(lambda reading: (received.append(reading), first_done.set())) is True
        assert started.wait(2)
        assert service.refresh_async(lambda reading: (received.append(reading), second_done.set())) is False
        assert service.refresh_async() is False
        release.set()
        assert first_done.wait(2)
        assert second_done.wait(2)
        assert provider.calls == 1
        assert received == [provider.result, provider.result]
    finally:
        release.set()
        service.shutdown(wait=True)


def test_shutdown_suppresses_callback_and_rejects_new_refreshes():
    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()
    callbacks = []
    provider = StaticProvider()

    def slow_fetch(previous):
        started.set()
        assert release.wait(3)
        finished.set()
        return provider.result

    provider.fetch_latest_reading = slow_fetch
    service = PriceService(provider=provider)
    service.refresh_async(callbacks.append)
    assert started.wait(2)

    service.shutdown()
    assert service.is_closed is True
    with pytest.raises(ServiceClosedError):
        service.refresh_async()

    release.set()
    assert finished.wait(2)
    # Wait for the worker to pass its closed-state check.
    service.shutdown(wait=True)
    assert callbacks == []


def test_provider_exception_keeps_last_known_good_reading_and_notifies():
    provider = StaticProvider()
    initial = provider.initial

    def fail(previous):
        raise OSError("provider offline")

    provider.fetch_latest_reading = fail
    service = PriceService(provider=provider)
    done = threading.Event()
    received = []
    try:
        service.refresh_async(lambda reading: (received.append(reading), done.set()))
        assert done.wait(2)
        assert service.snapshot() == initial
        assert received == [initial]
        assert "provider offline" in service.last_error
    finally:
        service.shutdown(wait=True)


def test_callback_failure_does_not_block_other_listeners(caplog):
    provider = StaticProvider()
    service = PriceService(provider=provider)
    completed = threading.Event()
    received = []

    def broken_callback(reading):
        raise RuntimeError("listener failure")

    try:
        service.refresh_async(broken_callback)
        # Join the in-flight refresh with a second callback.
        service.refresh_async(lambda reading: (received.append(reading), completed.set()))
        assert completed.wait(2)
        assert received == [provider.result]
        assert "Price refresh callback failed" in caplog.text
    finally:
        service.shutdown(wait=True)


def test_constructor_rejects_provider_that_cannot_load_initial_reading():
    class BrokenProvider:
        def load_initial_reading(self):
            raise OSError("cache unavailable")

    with pytest.raises(ProviderError, match="initial price snapshot"):
        PriceService(provider=BrokenProvider())


def test_economy_accepts_a_price_provider_and_closes_it_safely(
    tmp_path, monkeypatch
):
    from src import core
    from src.economy import Economy
    from tests.conftest import TEST_SETTINGS

    monkeypatch.setattr(core, "load_settings", lambda: dict(TEST_SETTINGS))
    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()
    provider = StaticProvider()

    def slow_fetch(previous):
        started.set()
        assert release.wait(3)
        finished.set()
        return provider.result

    provider.fetch_latest_reading = slow_fetch
    economy = Economy(
        year="2026",
        db_path=tmp_path / "injected-provider.sqlite3",
        price_provider=provider,
    )
    callbacks = []
    economy.set_price_update_callback(callbacks.append)
    assert started.wait(2)

    economy.close()
    economy.close()  # database close must be idempotent
    with pytest.raises(ServiceClosedError):
        economy.refresh_prices()

    release.set()
    assert finished.wait(2)
    economy._price_service.shutdown(wait=True)
    assert callbacks == []
    assert economy.usdt_irt == provider.initial.usdt_irt
