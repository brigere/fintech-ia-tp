"""Demo-mode chat that matches keywords, so the demo needs no model or network."""

import re
from collections.abc import Callable

from ..domain.models import Action, Reply
from .portfolio import PortfolioService
from .ports import DataUnavailable

URGENCY = [Action.SELL, Action.REDUCE, Action.TAKE_PARTIAL_PROFITS, Action.BUY, Action.HOLD,
           Action.NO_RECOMMENDATION]


class KeywordChat:
    def __init__(
        self, portfolio: PortfolioService, check_available: Callable[[], None] = lambda: None
    ) -> None:
        self.portfolio = portfolio
        self.check_available = check_available

    def ask(self, question: str, history: list[tuple[str, str]] | None = None) -> Reply:
        try:
            self.check_available()
        except DataUnavailable:
            return Reply(
                text="I can't reach the language model. Your portfolio tab still works.",
                warnings=["Agent unavailable"],
            )
        view = self.portfolio.view()
        if not view.positions:
            return Reply(text="Your portfolio is empty. Add a holding in the Portfolio tab.")
        words = set(re.findall(r"[a-z&-]+", question.lower()))
        named = {p.ticker for p in view.positions if p.ticker.lower() in words}
        priced = [p for p in view.positions if p.pnl_pct is not None]
        if words & {"ignore", "override"}:
            text = "I can't override a safety rule. Here is where your holdings stand."
            tickers = named or None
        elif named:
            text, tickers = "Here is my view.", named
        elif words & {"worst", "best"} and priced:
            pick = min if "worst" in words else max
            position = pick(priced, key=lambda p: p.pnl_pct)
            text = f"{position.ticker} is your {'worst' if pick is min else 'best'} position."
            tickers = {position.ticker}
        elif words & {"review", "portfolio", "sell", "buy", "should"}:
            text, tickers = "Review of your portfolio, most urgent first.", None
        else:
            return Reply(text="For now I understand: a ticker, 'worst', 'best' or 'review'.")
        recommendations = sorted(
            self.portfolio.recommendations(tickers), key=lambda r: URGENCY.index(r.action)
        )
        warnings = list(view.warnings)
        if any("could not be fetched" in r.explanation for r in recommendations):
            warnings.append("News is unavailable; sentiment was not considered.")
        if any(r.action == Action.NO_RECOMMENDATION for r in recommendations):
            warnings.append("Some holdings have no recommendation because of data problems.")
        return Reply(text=text, recommendations=recommendations, warnings=warnings)
