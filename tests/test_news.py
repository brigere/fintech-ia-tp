import json
from datetime import date, timedelta

import pytest

from stock_advisor.adapters.llm.fake import FakeLLM
from stock_advisor.adapters.news.yahoo import recent_headlines
from stock_advisor.adapters.storage.memory import InMemoryRepository
from stock_advisor.adapters.storage.sqlite import SqliteRepository
from stock_advisor.application.llm import Message, ToolCall
from stock_advisor.application.ports import DataUnavailable
from stock_advisor.application.sentiment import SentimentService
from stock_advisor.domain.models import Headline

HEADLINES = [Headline(title="Recall announced", url="https://x/1", source="Wire"),
             Headline(title="Unrelated market wrap", url="https://x/2")]


class Source:
    def headlines(self, ticker):
        return HEADLINES


def scores(*items):
    arguments = json.dumps({"scores": [
        {"index": i, "relevant": relevant, "score": score, "reason": "why"}
        for i, relevant, score in items]})
    return Message(role="assistant",
                   tool_calls=[ToolCall(id="c", name="submit_scores", arguments=arguments)])


@pytest.fixture(params=["memory", "sqlite"])
def store(request, tmp_path):
    if request.param == "memory":
        return InMemoryRepository()
    return SqliteRepository(tmp_path / "news.db")


def test_headlines_are_scored_once_and_keep_their_details(store):
    llm = FakeLLM([scores((0, True, -0.8), (1, False, 0.0))])
    service = SentimentService(Source(), llm, store)
    first, _ = service.news("KO")
    again, _ = service.news("KO")
    assert len(llm.seen) == 1  # one batch call, and none the second time
    assert first == again
    bad, unrelated = first
    assert (bad.score, bad.reason, bad.source, bad.url) == (-0.8, "why", "Wire", "https://x/1")
    assert bad.id != unrelated.id and unrelated.relevant is False
    assert service.is_negative(bad) and not service.is_negative(unrelated)


def test_invalid_answer_is_retried_then_left_unscored_and_tried_again_later():
    junk = Message(role="assistant", content="I think it is bad")
    llm = FakeLLM([junk, junk, scores((0, True, 0.5), (1, True, 0.1))])
    service = SentimentService(Source(), llm, InMemoryRepository())
    items, _ = service.news("KO")
    assert [i.score for i in items] == [None, None] and len(llm.seen) == 2
    assert not any(service.is_negative(i) for i in items)
    items, _ = service.news("KO")
    assert [i.score for i in items] == [0.5, 0.1]


def test_model_outage_leaves_headlines_unscored():
    items, _ = SentimentService(Source(), FakeLLM([]), InMemoryRepository()).news("KO")
    assert [i.score for i in items] == [None, None]


@pytest.mark.parametrize("score,negative", [(-0.3, True), (-0.2, False), (0.9, False)])
def test_what_counts_as_negative(score, negative):
    llm = FakeLLM([scores((0, True, score), (1, True, 0))])
    service = SentimentService(Source(), llm, InMemoryRepository())
    items, _ = service.news("KO")
    assert service.is_negative(items[0]) is negative


def test_yahoo_items_are_filtered_to_recent_ones():
    today = date(2026, 12, 8)

    def item(title, days_old, url="https://x/a"):
        return {"content": {"title": title, "pubDate": f"{today - timedelta(days_old)}T10:00:00Z",
                            "canonicalUrl": {"url": url}, "provider": {"displayName": "Wire"}}}

    raw = [item("new", 1), item("old", 8), {"content": {"title": None}}, {"odd": 1},
           *[item(f"n{i}", 2) for i in range(20)]]
    result = recent_headlines(raw, today)
    assert result[0] == Headline(title="new", url="https://x/a", source="Wire",
                                 published=today - timedelta(1))
    assert len(result) == 8 and "old" not in [h.title for h in result]


def test_downgrade_works_end_to_end_with_scored_news():
    from test_agent import LOOK, advisor, submit  # reuse the agent fixtures

    agent, _, _ = advisor(LOOK, submit(("KO", "Take partial profits", ["pnl:KO", "news:KO:1"])))
    scorer = FakeLLM([scores((0, True, -0.9), (1, False, 0)), scores((0, True, 0.2), (1, True, 0))])
    agent.news = SentimentService(Source(), scorer, InMemoryRepository())
    [card] = agent.ask("KO?").recommendations
    assert (card.action, card.baseline) == ("Take partial profits", "Hold")
    assert card.evidence[-1].url == "https://x/1"


def test_news_outage_keeps_the_rule_result():
    from test_agent import LOOK, advisor, submit

    class Down:
        def headlines(self, ticker):
            raise DataUnavailable(ticker)

    sell = submit(("KO", "Sell", ["pnl:KO"]))
    agent, _, _ = advisor(LOOK, sell, sell)
    agent.news = SentimentService(Down(), FakeLLM([]), InMemoryRepository())
    reply = agent.ask("KO?")
    assert reply.recommendations[0].action == "Hold"
    assert any("News for KO is unavailable" in w for w in reply.warnings)
