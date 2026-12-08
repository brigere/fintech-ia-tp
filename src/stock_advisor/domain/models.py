"""Domain types shared by every layer."""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field


class Action(StrEnum):
    BUY = "Buy"
    HOLD = "Hold"
    TAKE_PARTIAL_PROFITS = "Take partial profits"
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
    negative: bool = False  # demo data only, until sentiment scoring exists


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


class Evidence(BaseModel):
    id: str
    label: str
    value: str


class Recommendation(BaseModel):
    ticker: str
    action: Action
    baseline: Action
    locked: bool
    rule: str
    explanation: str
    evidence: list[Evidence]


class Reply(BaseModel):
    text: str
    recommendations: list[Recommendation] = []
    warnings: list[str] = []
