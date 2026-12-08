"""Headlines from Yahoo Finance through yfinance."""

from datetime import date, timedelta

import yfinance

from ...application.ports import DataUnavailable
from ...domain.models import Headline

MAX_AGE = timedelta(days=7)
MAX_HEADLINES = 8  # each one costs tokens to score and to read


def recent_headlines(items: list[dict], today: date) -> list[Headline]:
    headlines = []
    for item in items:
        content = item.get("content") or {}
        try:
            published = date.fromisoformat(str(content["pubDate"])[:10])
        except (KeyError, ValueError):
            continue
        if not content.get("title") or today - published > MAX_AGE:
            continue
        headlines.append(Headline(
            title=content["title"][:200],
            url=(content.get("canonicalUrl") or {}).get("url") or "",
            source=(content.get("provider") or {}).get("displayName") or "",
            published=published,
        ))
    return headlines[:MAX_HEADLINES]


class YahooNews:
    def headlines(self, ticker: str) -> list[Headline]:
        try:
            return recent_headlines(yfinance.Ticker(ticker).news, date.today())
        except Exception as error:  # yfinance raises many unrelated types
            raise DataUnavailable(ticker) from error
