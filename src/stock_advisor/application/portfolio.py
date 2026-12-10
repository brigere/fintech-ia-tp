"""Holdings, valuation and rule-based recommendations."""

import re
from collections.abc import Callable
from datetime import date

from ..domain.guardrails import news_step
from ..domain.models import (
    Allocation,
    Evidence,
    Headline,
    Lot,
    PortfolioView,
    Position,
    PriceChart,
    PriceHistory,
    Profile,
    Recommendation,
)
from ..domain.rules import LIMITS, RuleInput, evaluate, sma, sma_series
from .ports import DataUnavailable, MarketData, NewsSource, Repository

US_TICKER = re.compile(r"^[A-Z]{1,5}(-[A-Z])?$")


class PortfolioService:
    def __init__(
        self,
        repository: Repository,
        market: MarketData,
        news: NewsSource | None = None,
        today: Callable[[], date] = date.today,
    ) -> None:
        self.repository = repository
        self.market = market
        self.news = news
        self.today = today

    def profile(self) -> Profile:
        return self.repository.load_profile()

    def save_profile(self, profile: Profile) -> None:
        self.repository.save_profile(profile)

    def lots(self) -> list[Lot]:
        return self.repository.load_lots()

    def save_lots(self, rows: list[dict]) -> list[str]:
        """Replace all lots. Nothing is saved if any row is invalid."""
        held = {lot.ticker for lot in self.lots()}
        lots, errors = [], []
        for number, row in enumerate(rows, start=1):
            ticker = str(row.get("ticker") or "").strip().upper()
            try:
                lot = Lot(**{**row, "ticker": ticker})
            except ValueError:
                errors.append(f"Row {number}: fill every field; quantity and price must be > 0.")
                continue
            if not US_TICKER.match(ticker):
                errors.append(f"Row {number}: '{ticker}' is not a US ticker symbol.")
            elif lot.acquired > self.today():
                errors.append(f"Row {number}: acquisition date is in the future.")
            elif ticker not in held and not self._has_prices(ticker):
                errors.append(f"Row {number}: no price data for '{ticker}'. Check the symbol, "
                              "or try again later.")
            else:
                lots.append(lot)
        if not errors:
            self.repository.save_lots(lots)
        return errors

    def _has_prices(self, ticker: str) -> bool:
        return self._history(ticker) is not None

    def _history(self, ticker: str) -> PriceHistory | None:
        try:
            history = self.market.history(ticker)
        except DataUnavailable:
            return None
        return history if history.bars else None

    def _valued(self) -> tuple[PortfolioView, dict[str, PriceHistory]]:
        totals: dict[str, tuple[float, float]] = {}
        for lot in self.lots():
            quantity, cost = totals.get(lot.ticker, (0.0, 0.0))
            totals[lot.ticker] = (quantity + lot.quantity, cost + lot.quantity * lot.entry_price)

        histories, positions, warnings = {}, [], []
        for ticker, (quantity, cost) in totals.items():
            position = Position(ticker=ticker, quantity=quantity, average_cost=cost / quantity)
            history = self._history(ticker)
            if history is None:
                warnings.append(f"No price for {ticker}; totals leave it out.")
            else:
                histories[ticker] = history
                last = history.bars[-1]
                if history.refresh_failed:
                    warnings.append(f"Could not refresh {ticker}; showing {last.day}.")
                position.price, position.price_date = last.close, last.day
                position.value = quantity * last.close
                position.pnl = position.value - cost
                position.pnl_pct = position.pnl / cost * 100
            positions.append(position)

        total = sum(p.value for p in positions if p.value is not None)
        for position in positions:
            if position.value is not None:
                position.weight_pct = position.value / total * 100
        return PortfolioView(positions=positions, warnings=warnings), histories

    def last_price(self, ticker: str) -> float | None:
        history = self._history(ticker)
        return history.bars[-1].close if history else None

    def view(self) -> PortfolioView:
        return self._valued()[0]

    def allocation(self) -> Allocation:
        weights = {p.ticker: p.weight_pct for p in self.view().positions
                   if p.weight_pct is not None}
        ordered = dict(sorted(weights.items(), key=lambda item: -item[1]))
        limit = LIMITS[self.profile().risk].max_weight_pct
        return Allocation(weights=ordered, max_weight_pct=limit)

    def chart(self, ticker: str, sessions: int = 252) -> PriceChart | None:
        """The last `sessions` days, with averages computed over all the history we have."""
        lots = [lot for lot in self.lots() if lot.ticker == ticker]
        history = self._history(ticker) if lots else None
        if history is None:
            return None
        closes = [bar.close for bar in history.bars]
        cost = sum(lot.quantity * lot.entry_price for lot in lots)
        return PriceChart(
            ticker=ticker,
            days=[bar.day for bar in history.bars][-sessions:],
            closes=closes[-sessions:],
            sma50=sma_series(closes, 50)[-sessions:],
            sma200=sma_series(closes, 200)[-sessions:],
            average_cost=cost / sum(lot.quantity for lot in lots),
            refresh_failed=history.refresh_failed,
        )

    def recommendations(self, tickers: set[str] | None = None) -> list[Recommendation]:
        view, histories = self._valued()
        risk = self.profile().risk
        return [
            self._recommend(position, histories.get(position.ticker), risk)
            for position in view.positions
            if tickers is None or position.ticker in tickers
        ]

    def _recommend(self, position: Position, history: PriceHistory | None, risk) -> Recommendation:
        ticker = position.ticker
        closes = [bar.close for bar in history.bars] if history else []
        sma50, sma200 = sma(closes, 50), sma(closes, 200)
        result = evaluate(
            RuleInput(
                price=position.price,
                previous_close=closes[-2] if len(closes) > 1 else None,
                price_date=position.price_date,
                today=self.today(),
                pnl_pct=position.pnl_pct,
                weight_pct=position.weight_pct,
                sma50=sma50,
                sma200=sma200,
            ),
            risk,
        )

        evidence = []

        def cite(key: str, label: str, value: str, shared: str = "", url: str = "") -> None:
            item = Evidence(id=key, label=label, value=value, shared=shared or value, url=url)
            evidence.append(item)

        # Prices stay local: with the P&L % they would reveal the entry price.
        if position.price is not None:
            day = f"{(position.price / closes[-2] - 1) * 100:+.1f}% that day" if len(
                closes) > 1 else "first session"
            cite(f"price:{ticker}:{position.price_date}", "Last close",
                 f"${position.price:,.2f}", f"close of {position.price_date}: {day}")
            cite(f"pnl:{ticker}", "P&L from average cost", f"{position.pnl_pct:+.1f}%")
            cite(f"weight:{ticker}", "Portfolio weight", f"{position.weight_pct:.0f}%")
        for window, average in ((50, sma50), (200, sma200)):
            if average is not None and position.price is not None:
                gap = (position.price / average - 1) * 100
                cite(f"sma{window}:{ticker}", f"{window}-day average", f"${average:,.2f}",
                     f"price is {gap:+.1f}% against its {window}-day average")

        action = result.action
        headlines: list[Headline] = []
        if self.news is None:
            explanation = "Rule result only. Ask the advisor chat to weigh the news."
        else:
            try:
                headlines = self.news.headlines(ticker)
                explanation = "The rule result stands; nothing in the news argues for more caution."
            except DataUnavailable:
                explanation = "News could not be fetched, so this is the rule result only."
        for number, headline in enumerate(headlines, start=1):
            cite(f"news:{ticker}:{number}", "Headline", headline.title)
        # Demo mode only: it has no agent, so marked headlines stand in for one.
        gaining = position.pnl_pct is not None and position.pnl_pct > 0
        step = news_step(result.action, gaining)
        if step and not result.locked and any(h.negative for h in headlines):
            action = step
            explanation = "Negative news adds risk, so I am one step more cautious."
        if result.locked:
            explanation = "This result is fixed by a safety rule and I cannot change it."

        return Recommendation(
            ticker=ticker,
            action=action,
            baseline=result.action,
            locked=result.locked,
            gaining=gaining,
            rule=result.rule,
            explanation=explanation,
            evidence=evidence,
        )
