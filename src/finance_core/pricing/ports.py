"""Ports for obtaining market-price snapshots."""

from __future__ import annotations

from typing import Protocol

from .models import PriceReading


class PriceProvider(Protocol):
    """A provider that can load a local snapshot and refresh it from sources.

    Implementations must not update UI objects. Implementations should return
    promptly from ``load_initial_reading`` and may perform bounded I/O from
    ``fetch_latest_reading`` (which the PriceService invokes in a worker).
    """

    def load_initial_reading(self) -> PriceReading:
        """Return a network-free cached or fallback reading."""

    def fetch_latest_reading(self, previous: PriceReading) -> PriceReading:
        """Return the best new reading after attempting a live refresh."""
