"""Decorator that caches prices and falls back to the cache when fetching fails."""

from collections.abc import Callable
from datetime import datetime, timedelta

from ..domain.models import PriceHistory
from .ports import DataUnavailable, MarketData, PriceCache

FRESH_FOR = timedelta(hours=1)


class CachedMarketData:
    def __init__(
        self, source: MarketData, cache: PriceCache, now: Callable[[], datetime] = datetime.now
    ) -> None:
        self.source = source
        self.cache = cache
        self.now = now

    def history(self, ticker: str) -> PriceHistory:
        cached = self.cache.load_prices(ticker)
        if cached and self.now() - cached[0] < FRESH_FOR:
            return PriceHistory(bars=cached[1])
        try:
            history = self.source.history(ticker)
        except DataUnavailable:
            if cached:
                return PriceHistory(bars=cached[1], refresh_failed=True)
            raise
        self.cache.save_prices(ticker, self.now(), history.bars)
        return history
