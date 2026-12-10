"""Domain types shared by every layer."""

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class Action(StrEnum):
    BUY = "Buy"
    HOLD = "Hold"
    TAKE_PARTIAL_PROFITS = "Take partial profits"
    REDUCE = "Reduce"  # sell part of a position that is not gaining; only bad news leads here
    SELL = "Sell"
    NO_RECOMMENDATION = "No recommendation"


class Risk(StrEnum):
    CONSERVATIVE = "Conservative"
    MODERATE = "Moderate"
    AGGRESSIVE = "Aggressive"


class Profile(BaseModel):
    risk: Risk = Risk.MODERATE
    horizon: str = "Medium"
    expected_return_pct: float = 10.0


class Lot(BaseModel):
    ticker: str
    quantity: float = Field(gt=0)
    entry_price: float = Field(gt=0)
    acquired: date


class Bar(BaseModel):
    """One completed trading session."""

    day: date
    open: float
    high: float
    low: float
    close: float
    volume: float


class PriceHistory(BaseModel):
    bars: list[Bar]  # oldest first
    refresh_failed: bool = False  # bars come from cache because fetching failed


class Headline(BaseModel):
    title: str
    url: str = ""
    source: str = ""
    published: date | None = None
    negative: bool = False  # set by demo data only


class NewsItem(BaseModel):
    """A headline with the model's reading of it."""

    id: int = 0
    ticker: str
    title: str
    url: str = ""
    source: str = ""
    published: date | None = None
    model: str  # which model scored it
    relevant: bool | None = None  # None: not scored
    score: float | None = None  # -1 (bad) to 1 (good)
    reason: str = ""


class Fundamentals(BaseModel):
    pe: float | None = None
    target_price: float | None = None


class Decision(BaseModel):
    """One checked proposal from the model, kept for audit."""

    at: datetime
    model: str
    ticker: str
    proposed: str
    final: str
    accepted: bool
    reasons: list[str] = []


class Position(BaseModel):
    """A holding. Market figures are None when there is no price."""

    ticker: str
    quantity: float
    average_cost: float
    price: float | None = None
    price_date: date | None = None
    value: float | None = None
    pnl: float | None = None
    pnl_pct: float | None = None
    weight_pct: float | None = None


class PortfolioView(BaseModel):
    positions: list[Position]
    warnings: list[str] = []


class PriceChart(BaseModel):
    """What one price chart draws. The lists are aligned, oldest first."""

    ticker: str
    days: list[date]
    closes: list[float]
    sma50: list[float | None]  # None until 50 closes exist
    sma200: list[float | None]
    average_cost: float
    refresh_failed: bool = False  # prices come from cache because fetching failed


class Allocation(BaseModel):
    weights: dict[str, float]  # ticker -> % of the priced portfolio, largest first
    max_weight_pct: float  # the limit for the investor's risk profile


class Evidence(BaseModel):
    id: str
    label: str
    value: str  # shown to the user
    shared: str = ""  # what the model is told; never prices or money
    url: str = ""


class Recommendation(BaseModel):
    ticker: str
    action: Action
    baseline: Action
    locked: bool
    rule: str
    explanation: str
    evidence: list[Evidence]
    gaining: bool = False  # above average cost, which decides what bad news may change it to
    refused: str = ""  # an action the model proposed and the safety check turned down


class Reply(BaseModel):
    text: str
    recommendations: list[Recommendation] = []
    warnings: list[str] = []
    commentary: bool = False  # free text from the model, not a checked recommendation
    usage: str = ""
