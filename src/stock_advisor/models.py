"""Contract between the UI and the backend. The real backend must return these."""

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


class Position(BaseModel):
    ticker: str
    quantity: float
    average_cost: float
    price: float
    price_date: date
    value: float
    pnl: float
    pnl_pct: float
    weight_pct: float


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
