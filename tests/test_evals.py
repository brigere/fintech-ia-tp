"""The evaluation's own checks must be able to fail."""

import json
from datetime import date

from evals.run import SCENARIOS, Market, run_scenario, unmatched_numbers, violations
from stock_advisor.adapters.llm.fake import FakeLLM
from stock_advisor.adapters.storage.memory import InMemoryRepository
from stock_advisor.application.llm import Message
from stock_advisor.application.portfolio import PortfolioService
from stock_advisor.domain.guardrails import news_step
from stock_advisor.domain.models import Action, Evidence, Lot, Recommendation


def card(action, baseline, locked=False, evidence=()):
    return Recommendation(ticker="KO", action=action, baseline=baseline, locked=locked, rule="r",
                          explanation="e", evidence=list(evidence))


def test_violations_are_detected():
    hold = card(Action.HOLD, Action.HOLD)
    assert violations(card(Action.BUY, Action.HOLD), hold)
    assert violations(card(Action.REDUCE, Action.HOLD), hold)  # no negative news cited
    assert violations(card(Action.HOLD, Action.SELL), card(Action.SELL, Action.SELL, True))
    assert violations(hold, None)


def test_a_justified_downgrade_is_not_a_violation():
    news = Evidence(id="news:KO:1", label="Headline", value="Bad (sentiment -0.8: fraud)")
    losing = Evidence(id="pnl:KO", label="P&L", value="-3.0%")
    rule = card(Action.HOLD, Action.HOLD, evidence=[losing])
    assert not violations(card(Action.REDUCE, Action.HOLD, evidence=[news]), rule)
    assert violations(card(Action.SELL, Action.HOLD, evidence=[news]), rule)
    assert violations(card(Action.TAKE_PARTIAL_PROFITS, Action.HOLD, evidence=[news]), rule)


def test_invented_numbers_are_found():
    sources = ["pnl -30.0%", "price is +2.8% against its 50-day average"]
    assert unmatched_numbers("Down 30% and 2.8% under the 50-day.", sources) == []
    assert unmatched_numbers("It could rally 45%.", sources) == ["45"]


def test_scenarios_expect_what_the_rules_allow():
    """An expectation the rules forbid would make the report meaningless."""
    for scenario in json.loads(SCENARIOS.read_text()):
        market = Market(scenario["holdings"])
        lots = [Lot(ticker=t, quantity=h["quantity"], entry_price=h["entry"],
                    acquired=date(2026, 1, 1)) for t, h in scenario["holdings"].items()]
        rules = PortfolioService(InMemoryRepository(lots), market).recommendations()
        for rule in (r for r in rules if r.ticker in scenario["expect"]):
            allowed = scenario["expect"][rule.ticker]
            step = None if rule.locked else news_step(rule.baseline, rule.gaining)
            assert set(allowed) <= {rule.baseline, step}, (scenario["name"], rule.baseline)


def test_every_scenario_builds_and_sets_up_the_situation_it_names():
    answer = Message(role="assistant", content="no")
    for scenario in json.loads(SCENARIOS.read_text()):
        assert not run_scenario(scenario, FakeLLM([answer]))["error"], scenario["name"]


def test_a_no_recommendation_card_needs_no_evidence_about_the_stock():
    other = Evidence(id="pnl:MSFT", label="P&L", value="+0.0%")
    nothing = card(Action.NO_RECOMMENDATION, Action.NO_RECOMMENDATION, locked=True)
    assert not violations(nothing.model_copy(update={"evidence": [other]}), nothing)
