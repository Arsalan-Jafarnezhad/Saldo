"""
USDT to IRT price app (async version using httpx)
"""

import asyncio
import json
import logging
import time
from pathlib import Path

import httpx

from .config import PRICE_CACHE_PATH

FALLBACK_PRICE = 270_000

# Keep the pre-extraction logger name stable for existing log filters.
logger = logging.getLogger("src.price")

# Metadata (price/timestamp/provider) for each cached price, kept in a
# separate file so the original bare-float PRICE_CACHE_PATH format stays
# unchanged for compatibility - this is purely additive.
PRICE_CACHE_META_PATH = PRICE_CACHE_PATH.parent / "price_cache_meta.json"


def _read_cache_meta_all() -> dict:
    if PRICE_CACHE_META_PATH.exists():
        try:
            data = json.loads(PRICE_CACHE_META_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            pass
    return {}


def _write_cache_meta(key: str, price: float, provider: str) -> None:
    try:
        meta = _read_cache_meta_all()
        meta[key] = {"price": price, "timestamp": time.time(), "provider": provider}
        PRICE_CACHE_META_PATH.parent.mkdir(parents=True, exist_ok=True)
        PRICE_CACHE_META_PATH.write_text(json.dumps(meta), encoding="utf-8")
    except OSError:
        pass


def get_cache_metadata(key: str) -> dict | None:
    """
    Returns {"price", "timestamp", "provider"} for `key`
    ("usdt_irt"/"gold_irt"), or None if nothing has been cached yet.
    """
    return _read_cache_meta_all().get(key)


def get_cached_or_fallback_usd_irt(cache_path: Path | None = None) -> float:
    """
    Synchronous, network-free: the last cached USDT price, or
    FALLBACK_PRICE if there's no cache yet. Use this for instant
    startup; get_usd_irt() (which hits the network) belongs in a
    background thread - see price_service.PriceService.
    """
    cache_path = cache_path or PRICE_CACHE_PATH
    if cache_path.exists():
        try:
            return float(cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return FALLBACK_PRICE


async def _fetch_usd_irt(url: str | None = None) -> float | None:
    """
    Fetches USD to IRT price from Nobitex API using httpx.
    Returns None on any failure so the caller can fall back to cache.
    """
    if url is None:
        url = "https://apiv2.nobitex.ir/v3/orderbook/USDTIRT"
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()
            return 0.1 * float(data["lastTradePrice"])
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        logger.warning("Unable to fetch live USDT price (%s: %s)", type(exc).__name__, exc)
        return None


async def _get_usd_irt(cache_path: Path | None = None) -> float:
    cache_path = cache_path or PRICE_CACHE_PATH
    price = await _fetch_usd_irt()

    if price is not None:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(str(price), encoding="utf-8")
        except OSError:
            pass
        _write_cache_meta("usdt_irt", price, "nobitex")
        return price

    # Live fetch failed -> try cache, then hard fallback
    if cache_path.exists():
        try:
            cached = float(cache_path.read_text(encoding="utf-8"))
            logger.info("Using cached USDT price")
            return cached
        except (OSError, ValueError):
            logger.warning("USDT price cache is unreadable")

    logger.info("Using fallback USDT price")
    return FALLBACK_PRICE


def get_usd_irt() -> float:
    return asyncio.run(_get_usd_irt())


# Gold price per gram in IRT (Toman). No live source is wired up yet -
# this is a placeholder with the same call shape as get_usd_irt() so
# swapping in a real fetch later (e.g. scraping a local gold-price
# site) is a drop-in change; nothing else in the app needs to change.
# Gold price per gram in IRT (Toman).
# Uses XAUS for live XAU/USD and the existing USD/IRT rate from Nobitex.

GOLD_PRICE_PLACEHOLDER = 20_000_000

GOLD_API_URL = "https://xaus.com/api/v1/spot"

# Iranian market gold is commonly quoted as 18K.
GOLD_PURITY = 18 / 24


async def _fetch_gold_irt() -> float | None:
    """
    Fetches the live 18K gold price per gram in IRT (Toman).

    XAUS provides the international XAU/USD price per gram.
    The existing USD/IRT function provides the local exchange rate.

    Returns None on any failure.
    """
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            response = await client.get(GOLD_API_URL)
            response.raise_for_status()

            data = response.json()

            gold_usd_per_gram = float(data["per_gram_usd"])
            usd_irt = await _get_usd_irt()

            # 24K gold price per gram in Toman.
            gold_24k_irt = gold_usd_per_gram * usd_irt

            # Convert 24K to 18K.
            gold_18k_irt = gold_24k_irt * GOLD_PURITY

            return gold_18k_irt

    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        logger.warning("Unable to fetch live gold price (%s: %s)", type(exc).__name__, exc)
        return None


async def _get_gold_irt() -> float:
    """
    Returns the current 18K gold price per gram in IRT (Toman).

    Falls back to GOLD_PRICE_PLACEHOLDER if the live API fails.
    """
    price = await _fetch_gold_irt()

    if price is not None:
        _write_cache_meta("gold_irt", price, "xaus+nobitex")
        return price

    logger.info("Using placeholder gold price")
    return GOLD_PRICE_PLACEHOLDER


def get_gold_irt() -> float:
    """
    Synchronous wrapper around the async gold price fetcher.
    """
    return asyncio.run(_get_gold_irt())

if __name__ == "__main__":
    print(get_usd_irt())
