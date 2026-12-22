"""Non-blocking, provider-agnostic price service with explicit lifecycle.

The service owns scheduling and the latest immutable reading. A provider owns
HTTP, cache, source selection, and fallback policy. Repeated refresh requests
while a refresh is running are coalesced into that in-flight operation; their
callbacks all receive the same resulting snapshot.
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from .errors import ProviderError, ServiceClosedError
from .pricing.models import PriceReading, PriceStatus
from .pricing.ports import PriceProvider

logger = logging.getLogger(__name__)


class PriceService:
    """Schedule provider refreshes while keeping startup and reads non-blocking."""

    def __init__(self, provider: PriceProvider | None = None) -> None:
        if provider is None:
            # Keep the scheduler independent from any particular provider.
            # The default adapter is wired lazily for the desktop product;
            # tests, alternative data sources, and future deployments inject
            # their own implementation through the PriceProvider port.
            from .infrastructure.pricing import DefaultPriceProvider

            provider = DefaultPriceProvider()
        self._provider = provider
        try:
            initial = self._provider.load_initial_reading()
        except Exception as exc:
            raise ProviderError("Unable to load the initial price snapshot.") from exc
        if not isinstance(initial, PriceReading):
            raise ProviderError("Price provider returned an invalid initial reading.")

        self._executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="price-refresh"
        )
        self._lock = threading.RLock()
        self._reading = initial
        self._closed = False
        self._refreshing = False
        self._callbacks: list[Callable[[PriceReading], None]] = []
        self._last_error: str | None = None

    @property
    def usdt_irt(self) -> float:
        return self.snapshot().usdt_irt

    @property
    def gold_irt(self) -> float:
        return self.snapshot().gold_irt

    @property
    def status(self) -> PriceStatus:
        return self.snapshot().status

    @property
    def is_refreshing(self) -> bool:
        with self._lock:
            return self._refreshing

    @property
    def is_closed(self) -> bool:
        with self._lock:
            return self._closed

    @property
    def last_error(self) -> str | None:
        """Diagnostic-only summary of the last failed provider refresh."""
        with self._lock:
            return self._last_error

    def snapshot(self) -> PriceReading:
        with self._lock:
            return self._reading

    def refresh_async(
        self, on_done: Callable[[PriceReading], None] | None = None
    ) -> bool:
        """Schedule one refresh, coalescing requests during an active refresh.

        Returns ``True`` when a new worker job is submitted and ``False`` when
        the caller joins an already running refresh. A closed service rejects
        new work with ``ServiceClosedError``.
        """
        with self._lock:
            if self._closed:
                raise ServiceClosedError("Price service is closed.")

            if self._refreshing:
                if on_done is not None:
                    self._callbacks.append(on_done)
                return False

            self._refreshing = True
            self._callbacks = [on_done] if on_done is not None else []
            try:
                self._executor.submit(self._refresh)
            except RuntimeError as exc:
                self._refreshing = False
                self._callbacks.clear()
                raise ServiceClosedError("Price service is closed.") from exc
            return True

    def _refresh(self) -> None:
        previous = self.snapshot()
        try:
            reading = self._provider.fetch_latest_reading(previous)
            if not isinstance(reading, PriceReading):
                raise ProviderError("Price provider returned an invalid reading.")
            error_message = None
        except Exception as exc:  # provider boundary: preserve last known-good prices
            error_message = f"{type(exc).__name__}: {exc}"
            logger.exception("Price provider refresh failed; retaining last reading")
            reading = previous

        with self._lock:
            if self._closed:
                self._refreshing = False
                self._callbacks.clear()
                return
            self._reading = reading
            self._last_error = error_message
            callbacks = tuple(self._callbacks)
            self._callbacks.clear()
            self._refreshing = False

        for callback in callbacks:
            # Callback failures must not prevent other listeners from seeing
            # the completed snapshot or escape the worker thread.
            with self._lock:
                if self._closed:
                    break
            try:
                callback(reading)
            except Exception:  # noqa: BLE001 - listener boundary
                logger.exception("Price refresh callback failed")

    def shutdown(self, *, wait: bool = False) -> None:
        """Reject new refreshes and suppress callbacks after shutdown.

        By default this is non-blocking for desktop close. ``wait=True`` is
        available to deterministic test/CLI shutdown paths. A running provider
        call is allowed to finish; queued jobs are cancelled.
        """
        with self._lock:
            self._closed = True
            self._callbacks.clear()
        # Do not hold _lock here: a running worker needs it to finish cleanly.
        self._executor.shutdown(wait=wait, cancel_futures=True)


# Re-exported for the legacy ``src.price_service`` import path.
__all__ = ["PriceReading", "PriceService", "PriceStatus"]
