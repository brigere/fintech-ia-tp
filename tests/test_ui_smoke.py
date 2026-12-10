import pytest
from streamlit.testing.v1 import AppTest

from stock_advisor.adapters.demo import SCENARIOS
from stock_advisor.domain.models import Reply


@pytest.fixture(autouse=True)
def demo_mode(monkeypatch):
    monkeypatch.setenv("STOCK_ADVISOR_MODE", "demo")


def run_app():
    return AppTest.from_file("../app.py", default_timeout=30).run()


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_app_renders_and_chats(scenario):
    app = run_app()
    app.sidebar.radio[0].set_value(scenario).run()
    app.checkbox(key="consent").check().run()
    app.chat_input[0].set_value("review my portfolio").run()
    assert not app.exception
    assert len(app.chat_message) == 2


def test_empty_portfolio_renders():
    app = run_app()
    app.session_state["app"].portfolio.save_lots([])
    app.run()
    assert not app.exception
    assert any("No holdings" in warning.value for warning in app.warning)


def test_a_refused_proposal_is_marked_on_its_card():
    app = run_app()
    rec = app.session_state["app"].portfolio.recommendations({"INTC"})[0]
    reply = Reply(text="Here is my view.",
                  recommendations=[rec.model_copy(update={"refused": "Buy"})])
    app.session_state["messages"] = [("assistant", reply)]
    app.checkbox(key="consent").check().run()
    assert any("Safety check refused Buy" in m.value for m in app.markdown)


def charts(app):
    return app.get("vega_lite_chart")


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_portfolio_tab_draws_both_charts(scenario):
    app = run_app()
    app.sidebar.radio[0].set_value(scenario).run()
    assert not app.exception
    assert len(charts(app)) == 2


def test_price_chart_follows_the_selected_holding():
    app = run_app()
    app.selectbox(key="chart_ticker").set_value("INTC").run()
    assert not app.exception
    caption = [c.value for c in app.caption if c.value.startswith("Last close")]
    assert len(caption) == 1 and "average cost" in caption[0]


def test_a_holding_without_a_price_says_so_instead_of_failing():
    app = run_app()
    portfolio = app.session_state["app"].portfolio
    market = portfolio.market
    original = market.history
    market.history = lambda ticker: original("NVDA") if ticker != "TSLA" else original("ZZZZ")
    app.run()
    assert not app.exception
    app.selectbox(key="chart_ticker").set_value("TSLA").run()
    assert any("no chart" in c.value for c in app.caption)
    assert len(charts(app)) == 1  # the allocation chart still draws


def test_no_charts_without_holdings():
    app = run_app()
    app.session_state["app"].portfolio.save_lots([])
    app.run()
    assert not app.exception and not charts(app)
