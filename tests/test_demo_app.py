from datetime import date

from stock_advisor.bootstrap import build
from stock_advisor.domain.models import Action


def demo():
    return build(mode="demo")


def recommendations(app):
    return {r.ticker: r for r in app.portfolio.recommendations()}


def test_demo_portfolio_shows_each_outcome():
    recs = recommendations(demo())
    assert recs["AAPL"].action == Action.BUY
    assert recs["KO"].action == Action.HOLD
    assert recs["NVDA"].action == Action.TAKE_PARTIAL_PROFITS
    assert recs["INTC"].action == Action.SELL and recs["INTC"].locked
    assert recs["TSLA"].baseline == Action.HOLD and recs["TSLA"].action == Action.REDUCE


def test_invalid_rows_save_nothing():
    app = demo()
    before = app.portfolio.lots()
    errors = app.portfolio.save_lots([
        {"ticker": "ZZZ", "quantity": 1, "entry_price": 1, "acquired": date(2026, 1, 1)},
        {"ticker": "KO", "quantity": -1, "entry_price": 1, "acquired": date(2026, 1, 1)},
        {"ticker": "KO", "quantity": 1, "entry_price": 1, "acquired": date(2099, 1, 1)},
        {"ticker": None, "quantity": 5, "entry_price": 1, "acquired": date(2026, 1, 1)},
    ])
    assert len(errors) == 4
    assert app.portfolio.lots() == before


def test_multiple_lots_use_weighted_average_cost():
    app = demo()
    errors = app.portfolio.save_lots([
        {"ticker": "ko", "quantity": 1, "entry_price": 10, "acquired": date(2026, 1, 1)},
        {"ticker": "KO", "quantity": 3, "entry_price": 30, "acquired": date(2026, 2, 1)},
    ])
    assert not errors
    [position] = app.portfolio.view().positions
    assert (position.quantity, position.average_cost, position.weight_pct) == (4, 25, 100)


def test_news_failure_keeps_rule_result_and_says_so():
    app = demo()
    app.demo.scenario = "News unavailable"
    assert recommendations(app)["TSLA"].action == Action.HOLD
    assert "News" in app.chat.ask("review").warnings[0]


def test_stale_prices_give_no_recommendation():
    app = demo()
    app.demo.scenario = "Prices stale"
    assert {r.action for r in recommendations(app).values()} == {Action.NO_RECOMMENDATION}


def test_agent_failure_is_reported():
    app = demo()
    app.demo.scenario = "Agent unavailable"
    reply = app.chat.ask("review")
    assert reply.warnings == ["Agent unavailable"] and not reply.recommendations
