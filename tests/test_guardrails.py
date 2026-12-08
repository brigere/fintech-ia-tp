import pytest

from stock_advisor.domain.guardrails import news_step, violations
from stock_advisor.domain.models import Action

KNOWN = {"pnl:KO": "KO", "news:KO:1": "KO", "news:KO:2": "KO", "pnl:INTC": "INTC",
         "news:INTC:3": "INTC"}
NEGATIVE = {"news:KO:2", "news:INTC:3"}


def check(action, ids, baseline=Action.HOLD, locked=False, gaining=False):
    return violations("KO", action, ids, baseline, locked, KNOWN, NEGATIVE, gaining=gaining)


def test_keeping_the_baseline_with_own_evidence_is_fine():
    assert check(Action.HOLD, ["pnl:KO"]) == []
    assert check(Action.HOLD, ["pnl:KO", "pnl:INTC"]) == []  # comparing is allowed


@pytest.mark.parametrize("ids", [[], ["pnl:KO", "made:up"], ["pnl:INTC"]])
def test_evidence_must_exist_and_include_the_ticker(ids):
    assert check(Action.HOLD, ids)


@pytest.mark.parametrize("baseline,action", [
    (Action.HOLD, Action.BUY), (Action.SELL, Action.HOLD),
    (Action.TAKE_PARTIAL_PROFITS, Action.HOLD), (Action.HOLD, Action.NO_RECOMMENDATION),
])
def test_the_model_cannot_be_less_cautious(baseline, action):
    assert check(action, ["pnl:KO", "news:KO:2"], baseline)


def test_more_caution_needs_negative_news_about_the_ticker():
    assert check(Action.REDUCE, ["pnl:KO", "news:KO:2"]) == []
    assert check(Action.REDUCE, ["pnl:KO"])
    assert check(Action.REDUCE, ["pnl:KO", "news:KO:1"])  # not negative
    assert check(Action.REDUCE, ["pnl:KO", "news:INTC:3"])  # another company


@pytest.mark.parametrize("baseline,gaining,allowed", [
    (Action.BUY, True, Action.HOLD),
    (Action.BUY, False, Action.HOLD),
    (Action.HOLD, True, Action.TAKE_PARTIAL_PROFITS),
    (Action.HOLD, False, Action.REDUCE),
    (Action.TAKE_PARTIAL_PROFITS, True, None),
])
def test_bad_news_moves_one_step_and_never_to_sell(baseline, gaining, allowed):
    assert news_step(baseline, gaining) == allowed
    for action in Action:
        passes = not check(action, ["news:KO:2"], baseline, gaining=gaining)
        assert passes == (action in (baseline, allowed)), action


@pytest.mark.parametrize("baseline", [Action.SELL, Action.NO_RECOMMENDATION])
def test_locked_results_cannot_change(baseline):
    assert check(baseline, ["pnl:KO"], baseline, locked=True) == []
    other = Action.HOLD if baseline == Action.SELL else Action.SELL
    assert check(other, ["pnl:KO", "news:KO:2"], baseline, locked=True)


def test_a_stock_with_no_data_needs_no_evidence_to_report_that():
    assert violations("ZZZZ", Action.NO_RECOMMENDATION, [], Action.NO_RECOMMENDATION, True,
                      {}, set()) == []
