import pytest

from stock_advisor.adapters.demo import DemoMarket, DemoNews
from stock_advisor.application.advisor import Advisor
from stock_advisor.bootstrap import NoKeyChat, build


@pytest.fixture(autouse=True)
def default_provider(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no .env here, so no real key is picked up
    for name in ("LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL", "LLM_API_KEY_ENV"):
        monkeypatch.delenv(name, raising=False)


def test_demo_agent_mode_runs_the_real_agent_on_frozen_data(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "not-a-real-key")
    app = build("demo-agent")
    assert isinstance(app.chat, Advisor)
    assert isinstance(app.portfolio.market, DemoMarket)
    assert isinstance(app.chat.news.source, DemoNews)
    assert app.chat.fundamentals is None  # nothing that needs the network
    assert app.portfolio.news is None  # the agent weighs news, not the demo stand-in
    assert "Agent unavailable" not in app.demo.scenarios
    assert not app.keyword_chat and app.portfolio.lots()


def test_demo_agent_mode_without_a_key_says_so(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    assert isinstance(build("demo-agent").chat, NoKeyChat)


def test_demo_mode_needs_no_key(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    assert build("demo").keyword_chat
