"""Framework-independent price value objects."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class PriceStatus(Enum):
    """Freshness of the latest accepted price snapshot."""

    FALLBACK = "fallback"
    CACHED = "cached"
    LIVE = "live"


@dataclass(frozen=True, slots=True)
class PriceReading:
    """Immutable pair of supported asset prices and their freshness."""

    usdt_irt: float
    gold_irt: float
    status: PriceStatus
