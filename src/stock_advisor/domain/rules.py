"""Deterministic recommendation rules. Pure code: no I/O and no model calls."""

from collections.abc import Callable
from datetime import date

from pydantic import BaseModel

from .models import Action, Risk

MAX_PRICE_AGE_DAYS = 4
MAX_DAILY_MOVE_PCT = 25


class Limits(BaseModel):
    stop_loss_pct: float
    take_profit_pct: float
    max_weight_pct: float


LIMITS = {
    Risk.CONSERVATIVE: Limits(stop_loss_pct=8, take_profit_pct=20, max_weight_pct=20),
    Risk.MODERATE: Limits(stop_loss_pct=12, take_profit_pct=30, max_weight_pct=30),
    Risk.AGGRESSIVE: Limits(stop_loss_pct=20, take_profit_pct=50, max_weight_pct=40),
}


class RuleInput(BaseModel):
    price: float | None
    previous_close: float | None
    price_date: date | None
    today: date
    pnl_pct: float | None
    weight_pct: float | None
    sma50: float | None
    sma200: float | None


class RuleResult(BaseModel):
    action: Action
    locked: bool
    rule: str


def sma(closes: list[float], window: int) -> float | None:
    if len(closes) < window:
        return None
    return sum(closes[-window:]) / window


def sma_series(closes: list[float], window: int) -> list[float | None]:
    """The average at every day, empty until `window` closes exist."""
    series: list[float | None] = [None] * min(window - 1, len(closes))
    series += [sma(closes[: i + 1], window) for i in range(window - 1, len(closes))]
    return series


def _reaches_stop(facts: RuleInput, limits: Limits) -> bool:
    # Rounding keeps a loss of exactly the limit from slipping through on float error.
    return facts.pnl_pct is not None and round(facts.pnl_pct, 6) <= -limits.stop_loss_pct


def bad_data(facts: RuleInput, limits: Limits) -> RuleResult | None:
    if facts.price is None or facts.price_date is None:
        problem = "No price is available."
    elif (facts.today - facts.price_date).days > MAX_PRICE_AGE_DAYS:
        problem = f"Last price is from {facts.price_date}, too old to advise."
    elif (facts.previous_close
          and abs(facts.price / facts.previous_close - 1) * 100 > MAX_DAILY_MOVE_PCT):
        problem = f"Price moved over {MAX_DAILY_MOVE_PCT}% in one day; check it before acting."
    else:
        return None
    if _reaches_stop(facts, limits):
        problem += " The stop-loss may be breached."
    return RuleResult(action=Action.NO_RECOMMENDATION, locked=True, rule=problem)


def stop_loss(facts: RuleInput, limits: Limits) -> RuleResult | None:
    if not _reaches_stop(facts, limits):
        return None
    rule = f"Stop-loss: loss reached the -{limits.stop_loss_pct:g}% limit."
    return RuleResult(action=Action.SELL, locked=True, rule=rule)


def take_profit(facts: RuleInput, limits: Limits) -> RuleResult | None:
    if facts.pnl_pct is None or round(facts.pnl_pct, 6) < limits.take_profit_pct:
        return None
    rule = f"Gain reached the +{limits.take_profit_pct:g}% target."
    return RuleResult(action=Action.TAKE_PARTIAL_PROFITS, locked=False, rule=rule)


def uptrend(facts: RuleInput, limits: Limits) -> RuleResult | None:
    if facts.sma50 is None or facts.sma200 is None or facts.weight_pct is None:
        return None
    if not (facts.price > facts.sma50 > facts.sma200):
        return None
    if facts.weight_pct >= limits.max_weight_pct:
        return None
    rule = f"Uptrend and weight below the {limits.max_weight_pct:g}% maximum."
    return RuleResult(action=Action.BUY, locked=False, rule=rule)


def otherwise_hold(facts: RuleInput, limits: Limits) -> RuleResult:
    if facts.sma50 is None or facts.sma200 is None:
        rule = "No limit triggered, and not enough price history to judge the trend."
    else:
        rule = "No limit or trend condition triggered."
    return RuleResult(action=Action.HOLD, locked=False, rule=rule)


# Order matters: the first rule that answers wins.
RULES: list[Callable[[RuleInput, Limits], RuleResult | None]] = [
    bad_data, stop_loss, take_profit, uptrend, otherwise_hold,
]


def evaluate(facts: RuleInput, risk: Risk) -> RuleResult:
    limits = LIMITS[risk]
    return next(result for rule in RULES if (result := rule(facts, limits)))
