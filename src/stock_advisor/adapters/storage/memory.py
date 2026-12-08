"""Repository that lives only as long as the process. Used for demo mode and tests."""

from datetime import datetime

from ...domain.models import Bar, Lot, Profile


class InMemoryRepository:
    def __init__(self, lots: list[Lot] | None = None) -> None:
        self._lots = list(lots or [])
        self._profile = Profile()
        self._prices: dict[str, tuple[datetime, list[Bar]]] = {}

    def load_lots(self) -> list[Lot]:
        return list(self._lots)

    def save_lots(self, lots: list[Lot]) -> None:
        self._lots = list(lots)

    def load_profile(self) -> Profile:
        return self._profile

    def save_profile(self, profile: Profile) -> None:
        self._profile = profile

    def load_prices(self, ticker: str) -> tuple[datetime, list[Bar]] | None:
        return self._prices.get(ticker)

    def save_prices(self, ticker: str, fetched_at: datetime, bars: list[Bar]) -> None:
        self._prices[ticker] = (fetched_at, list(bars))
