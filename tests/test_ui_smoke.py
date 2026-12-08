from streamlit.testing.v1 import AppTest

from stock_advisor.mock_backend import SCENARIOS, MockBackend
from stock_advisor.models import Action


def test_demo_portfolio_shows_each_outcome():
    backend = MockBackend()
    recs = {r.ticker: r for r in map(backend.recommendation, backend.positions())}
    assert recs["AAPL"].action == Action.BUY
    assert recs["KO"].action == Action.HOLD
    assert recs["NVDA"].action == Action.TAKE_PARTIAL_PROFITS
    assert recs["INTC"].action == Action.SELL and recs["INTC"].locked
    assert recs["TSLA"].baseline == Action.HOLD and recs["TSLA"].action == Action.SELL


def test_invalid_rows_save_nothing():
    backend = MockBackend()
    before = list(backend.lots)
    errors = backend.save_lots(
        [{"ticker": "ZZZ", "quantity": 1, "entry_price": 1, "acquired": "2026-01-01"}]
    )
    assert errors and backend.lots == before


def test_app_renders_and_chats_in_every_scenario():
    for scenario in SCENARIOS:
        app = AppTest.from_file("../app.py", default_timeout=30).run()
        app.sidebar.radio[0].set_value(scenario).run()
        app.checkbox(key="consent").check().run()
        app.chat_input[0].set_value("review my portfolio").run()
        assert not app.exception
        assert len(app.chat_message) == 2


def test_empty_portfolio_renders():
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    app.session_state["backend"].lots = []
    app.run()
    assert not app.exception
