"""Interfaces to the outside world. Adapters implement these."""

from datetime import datetime
from typing import Protocol

from ..domain.models import (
    Bar,
    Decision,
    Fundamentals,
    Headline,
    Lot,
    NewsItem,
    PriceHistory,
    Profile,
)


class DataUnavailable(Exception):
    """A data source has nothing to give, because of the symbol or the service."""


class MarketData(Protocol):
    def history(self, ticker: str) -> PriceHistory:
        """Daily bars, oldest first. Raises DataUnavailable."""


class FundamentalsSource(Protocol):
    def fundamentals(self, ticker: str) -> Fundamentals:
        """Raises DataUnavailable."""


class NewsStore(Protocol):
    def find_news(self, ticker: str, key: str, model: str) -> NewsItem | None: ...

    def save_news(self, key: str, item: NewsItem) -> NewsItem:
        """Insert or update, and return the item with its id."""


class DecisionLog(Protocol):
    def log_decision(self, decision: Decision) -> None: ...

    def decisions(self) -> list[Decision]: ...


class NewsSource(Protocol):
    def headlines(self, ticker: str) -> list[Headline]:
        """Recent headlines. Raises DataUnavailable."""


class PriceCache(Protocol):
    def load_prices(self, ticker: str) -> tuple[datetime, list[Bar]] | None:
        """When the bars were fetched, and the bars."""

    def save_prices(self, ticker: str, fetched_at: datetime, bars: list[Bar]) -> None: ...


class Repository(Protocol):
    def load_lots(self) -> list[Lot]: ...

    def save_lots(self, lots: list[Lot]) -> None:
        """Replace all lots."""

    def load_profile(self) -> Profile: ...

    def save_profile(self, profile: Profile) -> None: ...
