"""Repository that lives only as long as the process. Used for demo mode and tests."""

from datetime import datetime

from ...domain.models import Bar, Decision, Lot, NewsItem, Profile


class InMemoryRepository:
    def __init__(self, lots: list[Lot] | None = None) -> None:
        self._lots = list(lots or [])
        self._profile = Profile()
        self._prices: dict[str, tuple[datetime, list[Bar]]] = {}
        self._news: dict[tuple[str, str, str], NewsItem] = {}
        self._decisions: list[Decision] = []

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

    def find_news(self, ticker: str, key: str, model: str) -> NewsItem | None:
        return self._news.get((ticker, key, model))

    def save_news(self, key: str, item: NewsItem) -> NewsItem:
        found = self._news.get((item.ticker, key, item.model))
        saved = item.model_copy(update={"id": found.id if found else len(self._news) + 1})
        self._news[(item.ticker, key, item.model)] = saved
        return saved

    def log_decision(self, decision: Decision) -> None:
        self._decisions.append(decision)

    def decisions(self) -> list[Decision]:
        return list(self._decisions)
