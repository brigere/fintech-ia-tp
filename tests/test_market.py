from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from stock_advisor.adapters.market.yahoo import completed_sessions
from stock_advisor.adapters.storage.memory import InMemoryRepository
from stock_advisor.application.caching import CachedMarketData
from stock_advisor.application.portfolio import PortfolioService
from stock_advisor.application.ports import DataUnavailable
from stock_advisor.domain.models import Action, Bar, Lot, PriceHistory

NOW = datetime(2026, 12, 8, 12, 0)


def bar(day, close=10.0):
    return Bar(day=day, open=close, high=close, low=close, close=close, volume=1)


class FakeMarket:
    def __init__(self):
        self.calls = 0
        self.down = False

    def history(self, ticker):
        self.calls += 1
        if self.down:
            raise DataUnavailable(ticker)
        return PriceHistory(bars=[bar(date(2026, 12, 7))])


def cached(market, clock):
    return CachedMarketData(market, InMemoryRepository(), now=lambda: clock[0])


def test_recent_prices_are_not_fetched_again():
    market, clock = FakeMarket(), [NOW]
    data = cached(market, clock)
    data.history("KO")
    clock[0] += timedelta(minutes=59)
    data.history("KO")
    assert market.calls == 1
    clock[0] += timedelta(minutes=2)
    data.history("KO")
    assert market.calls == 2


def test_failed_refresh_serves_cache_and_says_so():
    market, clock = FakeMarket(), [NOW]
    data = cached(market, clock)
    data.history("KO")
    market.down = True
    clock[0] += timedelta(hours=2)
    history = data.history("KO")
    assert history.refresh_failed and history.bars[-1].day == date(2026, 12, 7)


def test_failure_without_cache_raises():
    market = FakeMarket()
    market.down = True
    with pytest.raises(DataUnavailable):
        cached(market, [NOW]).history("KO")


def test_unpriced_holding_is_listed_without_a_recommendation():
    market = FakeMarket()
    market.down = True
    lot = Lot(ticker="KO", quantity=1, entry_price=10, acquired=date(2026, 1, 1))
    service = PortfolioService(InMemoryRepository([lot]), market)
    view = service.view()
    assert view.positions[0].price is None and "KO" in view.warnings[0]
    assert service.recommendations()[0].action == Action.NO_RECOMMENDATION


@pytest.mark.parametrize("hour,expected_last", [(11, 7), (16, 8)])
def test_todays_bar_counts_only_after_the_close(hour, expected_last):
    now = datetime(2026, 12, 8, hour, 0, tzinfo=ZoneInfo("America/New_York"))
    bars = [bar(date(2026, 12, 7)), bar(date(2026, 12, 8))]
    assert completed_sessions(bars, now)[-1].day == date(2026, 12, expected_last)


def test_enough_history_is_fetched_to_fill_the_200_day_line_over_a_year(monkeypatch):
    import pandas

    from stock_advisor.adapters.market import yahoo

    asked = {}

    class Ticker:
        def __init__(self, symbol):
            pass

        def history(self, period, auto_adjust):
            asked["period"] = period
            index = pandas.to_datetime(["2026-12-07"])
            return pandas.DataFrame(
                {"Open": [1.0], "High": [1.0], "Low": [1.0], "Close": [1.0], "Volume": [1.0]},
                index=index)

    monkeypatch.setattr(yahoo.yfinance, "Ticker", Ticker)
    monkeypatch.setattr(yahoo, "completed_sessions", lambda bars, now: bars)
    yahoo.YahooMarket().history("KO")
    assert asked["period"] == "2y"


def test_demo_prices_cover_a_year_of_charted_days_and_the_200_day_window():
    from stock_advisor.adapters.demo import DemoControls, DemoMarket

    assert len(DemoMarket(DemoControls()).history("KO").bars) >= 252 + 199
