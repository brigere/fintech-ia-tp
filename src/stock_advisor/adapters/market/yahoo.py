"""Daily prices from Yahoo Finance through yfinance."""

from datetime import datetime, time
from zoneinfo import ZoneInfo

import yfinance

from ...application.ports import DataUnavailable
from ...domain.models import Bar, Fundamentals, PriceHistory

EXCHANGE_TIME = ZoneInfo("America/New_York")
CLOSE = time(16, 0)


def completed_sessions(bars: list[Bar], now: datetime) -> list[Bar]:
    """Drop today's bar while the session is still open."""
    now = now.astimezone(EXCHANGE_TIME)
    return [b for b in bars if b.day < now.date() or (b.day == now.date() and now.time() >= CLOSE)]


class YahooMarket:
    def history(self, ticker: str) -> PriceHistory:
        try:
            # Close is split-adjusted but not dividend-adjusted, so it compares with entry prices.
            frame = yfinance.Ticker(ticker).history(period="1y", auto_adjust=False)
            bars = [
                Bar(day=index.date(), open=row.Open, high=row.High, low=row.Low,
                    close=row.Close, volume=row.Volume)
                for index, row in zip(frame.index, frame.itertuples(index=False), strict=True)
                if row.Close == row.Close  # skip NaN
            ]
        except Exception as error:  # yfinance raises many unrelated types
            raise DataUnavailable(ticker) from error
        bars = completed_sessions(bars, datetime.now(EXCHANGE_TIME))
        if not bars:
            # yfinance returns an empty frame for unknown symbols and for many outages.
            raise DataUnavailable(ticker)
        return PriceHistory(bars=bars)


class YahooFundamentals:
    def fundamentals(self, ticker: str) -> Fundamentals:
        try:
            info = yfinance.Ticker(ticker).info
            return Fundamentals(
                pe=info.get("trailingPE"), target_price=info.get("targetMeanPrice"))
        except Exception as error:  # yfinance raises many unrelated types
            raise DataUnavailable(ticker) from error
