"""Invented prices and news, with switchable failures."""

from datetime import date, timedelta

from ...application.ports import DataUnavailable
from ...domain.models import Bar, Headline, Lot, PriceHistory

SCENARIOS = ["Normal", "News unavailable", "Prices stale", "Agent unavailable"]
SESSIONS = 460  # a charted year plus the 200-day window

# ticker: (last price, trend)
MARKET = {
    "AAPL": (232.0, "up"),
    "AMZN": (221.0, "up"),
    "INTC": (35.0, "down"),
    "KO": (64.0, "flat"),
    "MSFT": (430.0, "up"),
    "NVDA": (178.0, "up"),
    "TSLA": (240.0, "down"),
}
# trend: price at the start of the series, as a multiple of the last price
START = {"up": 0.7, "down": 1.3, "flat": 1.0}

NEWS = {
    "AAPL": Headline(title="[MOCK] Services revenue beats expectations"),
    "INTC": Headline(title="[MOCK] Foundry customer delays order"),
    "KO": Headline(title="[MOCK] Dividend unchanged this quarter"),
    "NVDA": Headline(title="[MOCK] Data center demand stays strong"),
    "TSLA": Headline(title="[MOCK] Regulator opens probe into braking software", negative=True),
}

DEMO_LOTS = [
    Lot(ticker="AAPL", quantity=10, entry_price=190, acquired=date(2026, 3, 2)),
    Lot(ticker="NVDA", quantity=8, entry_price=95, acquired=date(2025, 6, 11)),
    Lot(ticker="INTC", quantity=40, entry_price=44, acquired=date(2026, 8, 20)),
    Lot(ticker="KO", quantity=30, entry_price=62, acquired=date(2026, 1, 15)),
    Lot(ticker="TSLA", quantity=6, entry_price=250, acquired=date(2026, 9, 30)),
]


class DemoControls:
    def __init__(self, scenarios: list[str] = SCENARIOS) -> None:
        self.scenarios = scenarios
        self.scenario = "Normal"

    def check_agent(self) -> None:
        if self.scenario == "Agent unavailable":
            raise DataUnavailable("agent")


class DemoMarket:
    def __init__(self, controls: DemoControls) -> None:
        self.controls = controls

    def history(self, ticker: str) -> PriceHistory:
        if ticker not in MARKET:
            raise DataUnavailable(ticker)
        price, trend = MARKET[ticker]
        age = 9 if self.controls.scenario == "Prices stale" else 1
        last_day = date.today() - timedelta(days=age)
        bars = []
        for index in range(SESSIONS):
            progress = index / (SESSIONS - 1)
            close = price * (START[trend] + (1 - START[trend]) * progress)
            day = last_day - timedelta(days=SESSIONS - 1 - index)
            bars.append(Bar(day=day, open=close, high=close, low=close, close=close, volume=1e6))
        return PriceHistory(bars=bars)


class DemoNews:
    def __init__(self, controls: DemoControls) -> None:
        self.controls = controls

    def headlines(self, ticker: str) -> list[Headline]:
        if self.controls.scenario == "News unavailable":
            raise DataUnavailable("news")
        return [NEWS[ticker]] if ticker in NEWS else []
