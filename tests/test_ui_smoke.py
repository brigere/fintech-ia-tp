import pytest
from streamlit.testing.v1 import AppTest

from stock_advisor.adapters.demo import SCENARIOS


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
