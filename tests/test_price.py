"""Price providers: HTTP parsing/validation, cache and fallback. No real network."""

import asyncio
import json

import httpx
import pytest

from src import price


@pytest.fixture
def http(monkeypatch):
    """Route every httpx.AsyncClient in price.py through a controllable mock transport."""
    state = {"handler": lambda request: httpx.Response(200, json={}), "requests": []}

    class MockClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs):
            def handler(request):
                state["requests"].append(str(request.url))
                return state["handler"](request)

            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(price.httpx, "AsyncClient", MockClient)
    return state


def run(coro):
    return asyncio.run(coro)


# ------------------------------------------------------------ USDT provider
def test_usdt_parses_last_trade_price(http):
    http["handler"] = lambda r: httpx.Response(200, json={"lastTradePrice": "1670000"})
    assert run(price._fetch_usd_irt()) == pytest.approx(167_000)
    assert http["requests"] == ["https://apiv2.nobitex.ir/v3/orderbook/USDTIRT"]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, json={"lastTradePrice": "1"}),
        httpx.Response(404),
        httpx.Response(200, content=b"<html>not json</html>"),
        httpx.Response(200, json={"other": 1}),
        httpx.Response(200, json={"lastTradePrice": "abc"}),
        httpx.Response(200, json={"lastTradePrice": None}),
        httpx.Response(200, json=["unexpected", "list"]),
    ],
)
def test_usdt_bad_responses_return_none(http, response):
    http["handler"] = lambda r: response
    assert run(price._fetch_usd_irt()) is None


def test_usdt_network_errors_return_none(http):
    def boom(request):
        raise httpx.ConnectTimeout("timed out", request=request)

    http["handler"] = boom
    assert run(price._fetch_usd_irt()) is None


def test_unexpected_programming_errors_are_not_swallowed(http):
    def boom(request):
        raise RuntimeError("a real bug")

    http["handler"] = boom
    with pytest.raises(RuntimeError):
        run(price._fetch_usd_irt())


# ------------------------------------------------- USDT cache + fallback chain
def test_live_price_is_cached_with_metadata(http, price_files):
    cache, meta = price_files
    http["handler"] = lambda r: httpx.Response(200, json={"lastTradePrice": "1700000"})
    assert run(price._get_usd_irt()) == pytest.approx(170_000)
    assert float(cache.read_text()) == pytest.approx(170_000)
    saved = json.loads(meta.read_text())["usdt_irt"]
    assert saved["price"] == pytest.approx(170_000) and saved["provider"] == "nobitex"
    assert saved["timestamp"] > 0
    assert price.get_cache_metadata("usdt_irt") == saved


def test_failed_fetch_falls_back_to_cache(http, price_files):
    cache, _ = price_files
    cache.write_text("123456")
    http["handler"] = lambda r: httpx.Response(503)
    assert run(price._get_usd_irt()) == 123_456


def test_failed_fetch_without_cache_uses_constant(http, price_files):
    http["handler"] = lambda r: httpx.Response(503)
    assert run(price._get_usd_irt()) == price.FALLBACK_PRICE


def test_corrupt_cache_uses_constant(http, price_files):
    cache, _ = price_files
    cache.write_text("not a number")
    http["handler"] = lambda r: httpx.Response(503)
    assert run(price._get_usd_irt()) == price.FALLBACK_PRICE


def test_cached_or_fallback_is_network_free(price_files, monkeypatch):
    cache, _ = price_files
    monkeypatch.setattr(price.httpx, "AsyncClient", lambda *a, **k: pytest.fail("network used"))
    assert price.get_cached_or_fallback_usd_irt() == price.FALLBACK_PRICE
    cache.write_text("150000")
    assert price.get_cached_or_fallback_usd_irt() == 150_000
    cache.write_text("garbage")
    assert price.get_cached_or_fallback_usd_irt() == price.FALLBACK_PRICE


def test_metadata_helpers_tolerate_missing_or_corrupt_file(price_files):
    _, meta = price_files
    assert price.get_cache_metadata("usdt_irt") is None
    meta.write_text("{broken")
    assert price.get_cache_metadata("usdt_irt") is None
    meta.write_text(json.dumps([1, 2]))
    assert price.get_cache_metadata("usdt_irt") is None


def test_metadata_keeps_other_keys(price_files):
    price._write_cache_meta("usdt_irt", 1.0, "a")
    price._write_cache_meta("gold_irt", 2.0, "b")
    assert price.get_cache_metadata("usdt_irt")["price"] == 1.0
    assert price.get_cache_metadata("gold_irt")["price"] == 2.0


# ------------------------------------------------------------- gold provider
def test_gold_price_is_18k_per_gram_in_irt(http, monkeypatch):
    async def fake_usd():
        return 100_000.0

    monkeypatch.setattr(price, "_get_usd_irt", fake_usd)
    http["handler"] = lambda r: httpx.Response(200, json={"per_gram_usd": 60.0})
    # 60 USD/g * 100,000 T/USD = 6,000,000 T (24K) -> 18K = x 0.75
    assert run(price._fetch_gold_irt()) == pytest.approx(4_500_000)


@pytest.mark.parametrize(
    "response",
    [httpx.Response(500), httpx.Response(200, json={}), httpx.Response(200, json={"per_gram_usd": "x"}),
     httpx.Response(200, content=b"nope")],
)
def test_gold_bad_responses_return_none(http, monkeypatch, response):
    async def fake_usd():
        return 100_000.0

    monkeypatch.setattr(price, "_get_usd_irt", fake_usd)
    http["handler"] = lambda r: response
    assert run(price._fetch_gold_irt()) is None


def test_gold_falls_back_to_placeholder(http, price_files):
    http["handler"] = lambda r: httpx.Response(500)
    assert run(price._get_gold_irt()) == price.GOLD_PRICE_PLACEHOLDER


def test_gold_success_writes_metadata(http, price_files, monkeypatch):
    async def fake_usd():
        return 100_000.0

    monkeypatch.setattr(price, "_get_usd_irt", fake_usd)
    http["handler"] = lambda r: httpx.Response(200, json={"per_gram_usd": 80.0})
    assert run(price._get_gold_irt()) == pytest.approx(6_000_000)
    assert price.get_cache_metadata("gold_irt")["provider"] == "xaus+nobitex"


def test_provider_failures_are_logged_for_debugging(http, caplog):
    import logging

    http["handler"] = lambda r: httpx.Response(503)
    with caplog.at_level(logging.WARNING, logger="src.price"):
        assert run(price._fetch_usd_irt()) is None
    assert any("Unable to fetch live USDT price" in r.message for r in caplog.records)


def test_fallback_activation_is_logged(http, price_files, caplog):
    import logging

    http["handler"] = lambda r: httpx.Response(503)
    with caplog.at_level(logging.INFO, logger="src.price"):
        run(price._get_usd_irt())
    assert any("fallback USDT price" in r.message for r in caplog.records)
