"""The only module that chooses concrete adapters."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from .adapters.demo import DEMO_LOTS, SCENARIOS, DemoControls, DemoMarket, DemoNews
from .adapters.llm.anthropic import AnthropicLLM
from .adapters.llm.openai_compatible import OpenAICompatibleLLM
from .adapters.market.yahoo import YahooFundamentals, YahooMarket
from .adapters.news.yahoo import YahooNews
from .adapters.storage.memory import InMemoryRepository
from .adapters.storage.sqlite import SqliteRepository
from .application.advisor import Advisor
from .application.caching import CachedMarketData
from .application.keyword_chat import KeywordChat
from .application.llm import LLMProvider
from .application.portfolio import PortfolioService
from .application.sentiment import SentimentService
from .config import LLMSettings, llm_settings
from .domain.models import Reply


class NoKeyChat:
    def __init__(self, key_variable: str) -> None:
        self.key_variable = key_variable

    def ask(self, question: str, history: list[tuple[str, str]] | None = None) -> Reply:
        return Reply(
            text=f"The advisor needs an API key: set {self.key_variable} in .env and restart.",
            warnings=["Agent unavailable"],
        )


@dataclass
class App:
    portfolio: PortfolioService
    chat: Advisor | KeywordChat | NoKeyChat
    provider: str = "an AI provider"  # named in the consent notice
    demo: DemoControls | None = None  # set when the data is invented
    keyword_chat: bool = False  # no model: nothing is sent anywhere


def build_llm(settings: LLMSettings, api_key: str) -> LLMProvider:
    if settings.provider == "anthropic":
        return AnthropicLLM(settings.model, api_key, settings.base_url, thinking=(
            settings.options or {}).get("thinking"))
    return OpenAICompatibleLLM(settings.model, api_key, settings.base_url,
                               extra_body=settings.options)


def _chat(portfolio, log, fundamentals, news_source, news_store) -> tuple[object, str]:
    """The agent for the configured provider, and the name the consent notice shows."""
    load_dotenv(Path(".env"))  # does not override variables already set
    settings = llm_settings(os.environ)
    api_key = os.environ.get(settings.key_variable)
    if not api_key:
        return NoKeyChat(settings.key_variable), settings.label
    llm = build_llm(settings, api_key)
    sentiment = SentimentService(news_source, llm, news_store)
    return Advisor(llm, portfolio, log, fundamentals, sentiment), settings.label


def build(mode: str | None = None) -> App:
    """live: real data and model. demo: invented data, no model. demo-agent: invented data,
    real model."""
    mode = mode or os.environ.get("STOCK_ADVISOR_MODE", "live")
    if mode == "demo":
        controls = DemoControls()
        portfolio = PortfolioService(
            InMemoryRepository(DEMO_LOTS), DemoMarket(controls), DemoNews(controls)
        )
        chat = KeywordChat(portfolio, controls.check_agent)
        return App(portfolio, chat, demo=controls, keyword_chat=True)
    if mode == "demo-agent":
        controls = DemoControls([s for s in SCENARIOS if s != "Agent unavailable"])
        repository = InMemoryRepository(DEMO_LOTS)
        portfolio = PortfolioService(repository, DemoMarket(controls))
        chat, provider = _chat(portfolio, repository, None, DemoNews(controls), repository)
        return App(portfolio, chat, provider, demo=controls)
    if mode != "live":
        raise ValueError(f"Unknown mode: {mode}")
    load_dotenv(Path(".env"))  # STOCK_ADVISOR_DB may be set there
    repository = SqliteRepository(os.environ.get("STOCK_ADVISOR_DB", "stock_advisor.db"))
    portfolio = PortfolioService(repository, CachedMarketData(YahooMarket(), repository))
    chat, provider = _chat(portfolio, repository, YahooFundamentals(), YahooNews(), repository)
    return App(portfolio, chat, provider)
