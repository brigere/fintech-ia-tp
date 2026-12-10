from datetime import date, timedelta

import pytest

from stock_advisor.adapters.storage.memory import InMemoryRepository
from stock_advisor.application.portfolio import PortfolioService
from stock_advisor.application.ports import DataUnavailable
from stock_advisor.domain.models import Bar, Lot, PriceHistory, Profile, Risk
from stock_advisor.domain.rules import sma, sma_series

TODAY = date(2026, 12, 8)


def history(closes, refresh_failed=False):
    first = TODAY - timedelta(days=len(closes))
    return PriceHistory(refresh_failed=refresh_failed, bars=[
        Bar(day=first + timedelta(days=i + 1), open=c, high=c, low=c, close=c, volume=1)
        for i, c in enumerate(closes)])


class Market:
    def __init__(self, series):
        self.series = series

    def history(self, ticker):
        if ticker not in self.series:
            raise DataUnavailable(ticker)
        return self.series[ticker]


def service(series, lots, risk=Risk.MODERATE):
    repository = InMemoryRepository(
        [Lot(ticker=t, quantity=q, entry_price=p, acquired=date(2026, 1, 1)) for t, q, p in lots])
    repository.save_profile(Profile(risk=risk))
    return PortfolioService(repository, Market(series), today=lambda: TODAY)


def test_series_is_empty_until_the_window_fills():
    assert sma_series([1, 2, 3, 4], 3) == [None, None, 2, 3]
    assert sma_series([1, 2], 3) == [None, None]


@pytest.mark.parametrize("window", [3, 50, 200])
def test_series_ends_where_the_rules_average_is(window):
    closes = [float((i * 7) % 23 + 10) for i in range(260)]
    assert sma_series(closes, window)[-1] == pytest.approx(sma(closes, window))


def test_chart_has_prices_averages_and_cost():
    closes = [10.0 + i for i in range(460)]
    chart = service({"KO": history(closes)}, [("KO", 2, 100), ("KO", 2, 200)]).chart("KO")
    assert chart.average_cost == 150
    assert chart.closes == closes[-252:] and len(chart.days) == 252
    assert chart.days[-1] == TODAY
    assert chart.sma50[-1] == pytest.approx(sma(closes, 50))
    assert chart.sma200[-1] == pytest.approx(sma(closes, 200))
    assert None not in chart.sma200  # 460 bars: 252 charted days plus 199 to fill the window


def test_chart_leaves_gaps_when_history_is_short():
    chart = service({"KO": history([10.0] * 120)}, [("KO", 1, 10)]).chart("KO")
    assert len(chart.closes) == 120
    assert chart.sma50[:49] == [None] * 49 and chart.sma50[49] == 10
    assert set(chart.sma200) == {None}


def test_chart_says_when_prices_are_old():
    chart = service({"KO": history([10.0] * 60, refresh_failed=True)}, [("KO", 1, 10)]).chart("KO")
    assert chart.refresh_failed


def test_no_chart_for_a_holding_without_prices():
    held = service({"KO": history([10.0] * 60)}, [("KO", 1, 10), ("ZZZZ", 1, 10)])
    assert held.chart("ZZZZ") is None
    assert held.chart("KO")


def test_no_chart_for_a_stock_that_is_not_held():
    assert service({"KO": history([10.0] * 60)}, [("KO", 1, 10)]).chart("MSFT") is None


def test_allocation_sums_to_100_and_follows_the_risk_profile():
    series = {"KO": history([60.0] * 60), "AAPL": history([200.0] * 60)}
    lots = [("KO", 30, 60), ("AAPL", 3, 200)]  # $1,800 and $600
    moderate = service(series, lots).allocation()
    assert list(moderate.weights) == ["KO", "AAPL"]  # largest first
    assert sum(moderate.weights.values()) == pytest.approx(100)
    assert moderate.weights["KO"] == pytest.approx(75)
    assert moderate.max_weight_pct == 30
    assert service(series, lots, Risk.AGGRESSIVE).allocation().max_weight_pct == 40


def test_allocation_leaves_out_holdings_without_a_price():
    allocation = service({"KO": history([60.0] * 60)}, [("KO", 1, 60), ("ZZZZ", 1, 5)]).allocation()
    assert allocation.weights == {"KO": 100}


def test_a_one_year_history_leaves_the_200_day_line_short():
    chart = service({"KO": history([10.0] * 252)}, [("KO", 1, 10)]).chart("KO")
    assert sum(v is not None for v in chart.sma200) == 53
