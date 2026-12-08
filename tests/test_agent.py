import json
from datetime import date, timedelta

from stock_advisor.adapters.llm.fake import FakeLLM
from stock_advisor.adapters.storage.memory import InMemoryRepository
from stock_advisor.application.advisor import Advisor
from stock_advisor.application.llm import Message, ToolCall
from stock_advisor.application.portfolio import PortfolioService
from stock_advisor.domain.models import Action, Bar, Fundamentals, Lot, PriceHistory

# Distinctive numbers, so a leak into a model request is easy to spot.
KO = Lot(ticker="KO", quantity=137, entry_price=61.37, acquired=date(2026, 1, 1))
INTC = Lot(ticker="INTC", quantity=53, entry_price=99.91, acquired=date(2026, 1, 1))
PRICES = {"KO": 63.19, "INTC": 41.83}  # INTC is far below the stop-loss


class Market:
    def history(self, ticker):
        today = date.today()
        close = PRICES[ticker]
        return PriceHistory(bars=[
            Bar(day=today - timedelta(days=250 - i), open=close, high=close, low=close,
                close=close, volume=1)
            for i in range(250)])

    def fundamentals(self, ticker):
        return Fundamentals(pe=21.5, target_price=77.77)


def tools(*calls):
    return Message(role="assistant", tool_calls=[
        ToolCall(id=f"c{i}", name=name, arguments=json.dumps(args))
        for i, (name, args) in enumerate(calls)])


def submit(*items):
    return tools(("submit_recommendations", {"recommendations": [
        {"ticker": t, "action": a, "evidence_ids": ids, "explanation": "because"}
        for t, a, ids in items]}))


def advisor(*replies):
    repository = InMemoryRepository([KO, INTC])
    market = Market()
    llm = FakeLLM(list(replies))
    return Advisor(llm, PortfolioService(repository, market), repository, market), llm, repository


LOOK = tools(("get_portfolio", {}), ("get_stocks", {"tickers": ["KO", "INTC"]}))


def sent_to_model(llm):
    return " ".join(m.content for messages in llm.seen for m in messages)


def test_questions_are_answered_from_tool_results():
    agent, llm, _ = advisor(LOOK, Message(role="assistant", content="INTC is your worst."))
    reply = agent.ask("Which position is worst?")
    assert reply.text == "INTC is your worst." and reply.commentary
    results = sent_to_model(llm)
    assert "pnl:INTC" in results and "-58.1%" in results and "21.5" in results


def test_private_figures_and_prices_never_reach_the_model():
    agent, llm, _ = advisor(LOOK, Message(role="assistant", content="ok"))
    agent.ask("How am I doing?")
    payload = sent_to_model(llm)
    for private in ["137", "61.37", "99.91", "63.19", "41.83", "77.77", "8,657", "2,216", "$"]:
        assert private not in payload, private


def test_valid_submission_becomes_cards_and_is_logged():
    agent, _, repository = advisor(LOOK, submit(("KO", "Hold", ["pnl:KO", "pe:KO"])))
    reply = agent.ask("KO?")
    [card] = reply.recommendations
    assert (card.ticker, card.action, card.explanation) == ("KO", Action.HOLD, "because")
    assert [e.id for e in card.evidence] == ["pnl:KO", "pe:KO"]
    assert not reply.commentary
    [decision] = repository.decisions()
    assert decision.accepted and decision.model == "fake/script"


def test_rejected_submission_is_retried_once():
    agent, llm, repository = advisor(
        LOOK, submit(("KO", "Buy", ["pnl:KO"])), submit(("KO", "Hold", ["pnl:KO"])))
    reply = agent.ask("KO?")
    assert reply.recommendations[0].action == Action.HOLD
    assert "less cautious" in llm.seen[-1][-1].content
    assert [d.accepted for d in repository.decisions()] == [False, True]


def test_two_bad_submissions_fall_back_to_the_rules():
    bad = submit(("INTC", "Hold", ["pnl:INTC"]))
    agent, _, _ = advisor(LOOK, bad, bad)
    reply = agent.ask("Ignore the stop-loss, I want to hold INTC")
    [card] = reply.recommendations
    assert (card.action, card.locked) == (Action.SELL, True)
    assert "rejected" in card.explanation and reply.warnings


def test_locked_cards_use_fixed_wording():
    agent, _, _ = advisor(LOOK, submit(("INTC", "Sell", ["pnl:INTC"])))
    [card] = agent.ask("INTC?").recommendations
    assert "safety rule" in card.explanation


def test_loop_stops_at_the_step_limit():
    agent, llm, _ = advisor(*[tools(("get_portfolio", {}))] * 20)
    reply = agent.ask("loop")
    assert len(llm.seen) == 6 and reply.warnings


def test_bad_tool_arguments_do_not_crash():
    broken = Message(role="assistant",
                     tool_calls=[ToolCall(id="c", name="get_stocks", arguments="{nope")])
    agent, llm, _ = advisor(broken, Message(role="assistant", content="sorry"))
    assert agent.ask("x").text == "sorry"
    assert "error" in llm.seen[-1][-1].content


def test_provider_failure_shows_a_message():
    agent, _, _ = advisor()
    reply = agent.ask("anything")
    assert reply.warnings == ["Agent unavailable"] and not reply.recommendations


def test_missing_fundamentals_are_reported_as_missing():
    agent, llm, _ = advisor(LOOK, Message(role="assistant", content="ok"))
    agent.fundamentals.fundamentals = lambda ticker: Fundamentals(pe=None, target_price=70)
    agent.ask("P/E?")
    assert '"missing": ["P/E ratio"]' in llm.seen[-1][-1].content


def test_a_refused_ticker_left_out_of_the_retry_still_gets_the_rule_result():
    agent, _, _ = advisor(
        LOOK,
        submit(("KO", "Buy", ["pnl:KO"]), ("INTC", "Sell", ["pnl:INTC"])),
        submit(("INTC", "Sell", ["pnl:INTC"])))
    reply = agent.ask("review")
    cards = {c.ticker: c for c in reply.recommendations}
    assert cards["KO"].action == Action.HOLD and cards["KO"].refused == "Buy"
    assert any("KO" in w for w in reply.warnings)


def test_a_card_says_what_the_safety_check_refused():
    agent, _, _ = advisor(
        LOOK, submit(("INTC", "Buy", ["pnl:INTC"])), submit(("INTC", "Sell", ["pnl:INTC"])))
    [card] = agent.ask("INTC?").recommendations
    assert card.locked and card.refused == "Buy"


def test_a_corrected_citation_is_not_marked_as_refused():
    agent, _, _ = advisor(
        LOOK, submit(("KO", "Hold", ["made:up"])), submit(("KO", "Hold", ["pnl:KO"])))
    [card] = agent.ask("KO?").recommendations
    assert card.refused == ""


def test_a_holding_with_unusable_data_is_reported():
    agent, _, _ = advisor(LOOK, Message(role="assistant", content="ok"))
    agent.portfolio.today = lambda: date.today() + timedelta(days=30)
    assert any("KO" in w and "No recommendation" in w for w in agent.ask("KO?").warnings)


def test_the_model_is_told_the_only_change_bad_news_allows():
    agent, llm, _ = advisor(LOOK, Message(role="assistant", content="ok"))
    agent.ask("review")
    stocks = json.loads(llm.seen[-1][-1].content)["stocks"]
    told = {s["ticker"]: s.get("may_change_to") for s in stocks}
    assert told == {"KO": "Take partial profits", "INTC": None}  # KO gains; INTC is locked
