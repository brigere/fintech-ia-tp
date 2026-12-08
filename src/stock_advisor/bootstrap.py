"""The only module that chooses concrete adapters."""

import os
from dataclasses import dataclass

from .adapters.demo import DEMO_LOTS, DemoControls, DemoMarket, DemoNews
from .adapters.market.yahoo import YahooMarket
from .adapters.storage.memory import InMemoryRepository
from .adapters.storage.sqlite import SqliteRepository
from .application.advisor import KeywordChat
from .application.caching import CachedMarketData
from .application.portfolio import PortfolioService


@dataclass
class App:
    portfolio: PortfolioService
    chat: KeywordChat
    demo: DemoControls | None = None


def build(mode: str | None = None) -> App:
    mode = mode or os.environ.get("STOCK_ADVISOR_MODE", "live")
    if mode == "demo":
        controls = DemoControls()
        portfolio = PortfolioService(
            InMemoryRepository(DEMO_LOTS), DemoMarket(controls), DemoNews(controls)
        )
        return App(portfolio, KeywordChat(portfolio, controls.check_agent), controls)
    if mode == "live":
        repository = SqliteRepository(os.environ.get("STOCK_ADVISOR_DB", "stock_advisor.db"))
        portfolio = PortfolioService(repository, CachedMarketData(YahooMarket(), repository))
        return App(portfolio, KeywordChat(portfolio))
    raise ValueError(f"Unknown mode: {mode}")
