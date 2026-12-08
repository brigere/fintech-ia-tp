from datetime import date, timedelta

import pytest

from stock_advisor.domain.models import Action, Risk
from stock_advisor.domain.rules import RuleInput, evaluate, sma

TODAY = date(2026, 12, 8)


def facts(**changes):
    """A healthy, flat position that should be a Hold."""
    base = {"price": 100.0, "previous_close": 100.0, "price_date": TODAY - timedelta(days=1),
            "today": TODAY, "pnl_pct": 0.0, "weight_pct": 10.0, "sma50": 100.0, "sma200": 100.0}
    return RuleInput(**{**base, **changes})


def test_nothing_triggered_is_hold():
    result = evaluate(facts(), Risk.MODERATE)
    assert (result.action, result.locked) == (Action.HOLD, False)


@pytest.mark.parametrize("changes", [
    {"price": None, "price_date": None},
    {"price_date": TODAY - timedelta(days=5)},
    {"previous_close": 140.0},  # -28.6% in a day
    {"previous_close": 75.0},  # +33% in a day
])
def test_bad_data_gives_no_recommendation(changes):
    result = evaluate(facts(**changes), Risk.MODERATE)
    assert (result.action, result.locked) == (Action.NO_RECOMMENDATION, True)


@pytest.mark.parametrize("changes", [
    {"price_date": TODAY - timedelta(days=4)},
    {"previous_close": 80.0},  # exactly +25%
])
def test_data_at_the_limit_is_accepted(changes):
    assert evaluate(facts(**changes), Risk.MODERATE).action == Action.HOLD


def test_bad_data_warns_when_stop_loss_may_be_breached():
    result = evaluate(facts(previous_close=140.0, pnl_pct=-30.0), Risk.MODERATE)
    assert result.action == Action.NO_RECOMMENDATION
    assert "stop-loss may be breached" in result.rule


@pytest.mark.parametrize("risk,stop", [(Risk.CONSERVATIVE, 8), (Risk.MODERATE, 12),
                                       (Risk.AGGRESSIVE, 20)])
def test_stop_loss_boundary_locks_sell(risk, stop):
    at_limit = evaluate(facts(pnl_pct=-stop), risk)
    assert (at_limit.action, at_limit.locked) == (Action.SELL, True)
    assert evaluate(facts(pnl_pct=-stop + 0.1), risk).action == Action.HOLD


def test_stop_loss_survives_float_rounding():
    pnl_pct = (8.8 - 10.0) / 10.0 * 100  # -11.999999999999993
    assert evaluate(facts(pnl_pct=pnl_pct), Risk.MODERATE).action == Action.SELL


@pytest.mark.parametrize("risk,take", [(Risk.CONSERVATIVE, 20), (Risk.MODERATE, 30),
                                       (Risk.AGGRESSIVE, 50)])
def test_take_profit_boundary(risk, take):
    at_limit = evaluate(facts(pnl_pct=take), risk)
    assert (at_limit.action, at_limit.locked) == (Action.TAKE_PARTIAL_PROFITS, False)
    assert evaluate(facts(pnl_pct=take - 0.1), risk).action == Action.HOLD


@pytest.mark.parametrize("risk,limit", [(Risk.CONSERVATIVE, 20), (Risk.MODERATE, 30),
                                        (Risk.AGGRESSIVE, 40)])
def test_uptrend_buys_only_below_max_weight(risk, limit):
    uptrend = {"sma50": 90.0, "sma200": 80.0}
    assert evaluate(facts(**uptrend, weight_pct=limit - 0.1), risk).action == Action.BUY
    assert evaluate(facts(**uptrend, weight_pct=limit), risk).action == Action.HOLD


def test_short_history_never_buys():
    result = evaluate(facts(sma50=90.0, sma200=None), Risk.MODERATE)
    assert result.action == Action.HOLD
    assert "history" in result.rule


def test_sma_needs_a_full_window():
    assert sma([1, 2, 3, 4], 2) == 3.5
    assert sma([1], 2) is None
