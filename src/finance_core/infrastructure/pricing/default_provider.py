"""Default market-price provider backed by the existing HTTP/cache functions.

Keeping this adapter as the only consumer of the legacy ``price`` module makes
PriceService independent of Nobitex, XAUS, HTTPX, and cache-file details.
"""

from __future__ import annotations

import logging

from ... import price as providers
from ...pricing.models import PriceReading, PriceStatus

logger = logging.getLogger(__name__)


class DefaultPriceProvider:
    """Use the application's existing HTTP providers and local price cache."""

    def load_initial_reading(self) -> PriceReading:
        """Load prices without network access so startup remains non-blocking."""
        usdt_irt = providers.get_cached_or_fallback_usd_irt()
        gold_meta = providers.get_cache_metadata("gold_irt")
        gold_irt = providers.GOLD_PRICE_PLACEHOLDER
        if isinstance(gold_meta, dict) and isinstance(
            gold_meta.get("price"), (int, float)
        ):
            gold_irt = float(gold_meta["price"])

        status = (
            PriceStatus.CACHED
            if providers.PRICE_CACHE_PATH.exists()
            else PriceStatus.FALLBACK
        )
        return PriceReading(usdt_irt, gold_irt, status)

    def fetch_latest_reading(self, previous: PriceReading) -> PriceReading:
        """Refresh both prices and report LIVE only when both providers did."""
        del previous  # The legacy provider owns its cache/fallback policy.
        usdt_before = providers.get_cache_metadata("usdt_irt")
        gold_before = providers.get_cache_metadata("gold_irt")

        usdt_irt = providers.get_usd_irt()
        gold_irt = providers.get_gold_irt()

        usdt_after = providers.get_cache_metadata("usdt_irt")
        gold_after = providers.get_cache_metadata("gold_irt")
        usdt_live = usdt_after is not None and usdt_after != usdt_before
        gold_live = gold_after is not None and gold_after != gold_before

        if usdt_live and gold_live:
            status = PriceStatus.LIVE
        elif providers.PRICE_CACHE_PATH.exists():
            status = PriceStatus.CACHED
        else:
            status = PriceStatus.FALLBACK

        reading = PriceReading(usdt_irt, gold_irt, status)
        logger.info("Price refresh finished: status=%s", status.value)
        if status is not PriceStatus.LIVE:
            logger.warning("Live prices unavailable; using %s prices", status.value)
        return reading
