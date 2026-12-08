"""The agent's tools for one question, and the record of what they showed the model."""

from ..domain.guardrails import news_step
from ..domain.models import Action, Evidence, Recommendation
from .llm import ToolSpec, Usage
from .portfolio import PortfolioService
from .ports import DataUnavailable, FundamentalsSource


def _object(**properties) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


_TEXT = {"type": "string"}
_TEXTS = {"type": "array", "items": _TEXT}

# A fixed order and wording keeps the request prefix identical, so providers can cache it.
TOOLS = [
    ToolSpec(name="get_portfolio",
             description="Investor profile and every holding's P&L % and weight %.",
             parameters=_object()),
    ToolSpec(name="get_stocks",
             description="Rule result, trend, fundamentals and scored news for some holdings. "
                         "Ask for every ticker you need in one call.",
             parameters=_object(tickers=_TEXTS)),
    ToolSpec(name="submit_recommendations",
             description="Give your recommendations, all in one call. This ends your turn.",
             parameters=_object(recommendations={"type": "array", "items": _object(
                 ticker=_TEXT,
                 action={"type": "string", "enum": [a.value for a in Action]},
                 evidence_ids=_TEXTS,
                 explanation={"type": "string", "description": "One or two sentences."},
             )})),
]


class ToolSession:
    def __init__(
        self,
        portfolio: PortfolioService,
        fundamentals: FundamentalsSource | None = None,
        news=None,  # SentimentService
    ) -> None:
        self.portfolio = portfolio
        self.fundamentals = fundamentals
        self.news = news
        self.evidence: dict[str, tuple[str, Evidence]] = {}
        self.negative_news: set[str] = set()
        self.warnings: list[str] = []
        self.usage = Usage()
        self._rules: dict[str, Recommendation] | None = None
        self._details: dict[str, list[Evidence]] = {}

    def rules(self) -> dict[str, Recommendation]:
        """The rule result per held ticker, computed once per question."""
        if self._rules is None:
            self._rules = {r.ticker: r for r in self.portfolio.recommendations()}
            self.warnings += self.portfolio.view().warnings
        return self._rules

    def _show(self, ticker: str, items: list[Evidence]) -> list[dict]:
        self.evidence.update({e.id: (ticker, e) for e in items})
        return [{"id": e.id, "label": e.label, "value": e.shared} for e in items]

    def get_portfolio(self) -> dict:
        holdings = [
            {"ticker": ticker, "evidence": self._show(
                ticker, [e for e in r.evidence if e.id.startswith(("pnl:", "weight:"))])}
            for ticker, r in self.rules().items()
        ]
        return {"profile": self.portfolio.profile().model_dump(mode="json"), "holdings": holdings,
                "warnings": self.warnings}

    def get_stocks(self, tickers: list[str]) -> dict:
        stocks = []
        for ticker in dict.fromkeys(str(t).upper() for t in tickers):
            rule = self.rules().get(ticker)
            if rule is None:
                stocks.append({"ticker": ticker, "error": "not in the portfolio"})
                continue
            if rule.baseline == Action.NO_RECOMMENDATION:
                self.warnings.append(f"No recommendation for {ticker}: {rule.rule}")
            if ticker not in self._details:
                self._details[ticker] = [
                    *rule.evidence, *self._fundamentals(ticker), *self._headlines(ticker)]
            stock = {
                "ticker": ticker, "rule_result": rule.baseline.value, "locked": rule.locked,
                "rule": rule.rule, "evidence": self._show(ticker, self._details[ticker]),
            }
            step = None if rule.locked else news_step(rule.baseline, rule.gaining)
            if step:
                stock["may_change_to"] = step.value
            shown = {e.id for e in self._details[ticker]}
            wanted = {f"pe:{ticker}": "P/E ratio", f"target:{ticker}": "analyst target"}
            missing = [label for key, label in wanted.items() if key not in shown]
            if self.fundamentals and missing:
                stock["missing"] = missing
            stocks.append(stock)
        return {"stocks": stocks, "warnings": self.warnings}

    def _fundamentals(self, ticker: str) -> list[Evidence]:
        if self.fundamentals is None:
            return []
        try:
            data = self.fundamentals.fundamentals(ticker)
        except DataUnavailable:
            self.warnings.append(f"Fundamentals for {ticker} are unavailable.")
            return []
        items = []
        if data.pe is not None:
            items.append(Evidence(id=f"pe:{ticker}", label="P/E ratio", value=f"{data.pe:.1f}",
                                  shared=f"{data.pe:.1f}"))
        price = self.portfolio.last_price(ticker)
        if data.target_price is not None and price:
            upside = (data.target_price / price - 1) * 100
            items.append(Evidence(
                id=f"target:{ticker}", label="Analyst target", value=f"${data.target_price:,.2f}",
                shared=f"mean analyst target is {upside:+.1f}% from the current price"))
        return items

    def _headlines(self, ticker: str) -> list[Evidence]:
        if self.news is None:
            return []
        try:
            items, usage = self.news.news(ticker)
        except DataUnavailable:
            self.warnings.append(f"News for {ticker} is unavailable.")
            return []
        self.usage += usage
        if any(i.score is None for i in items):
            self.warnings.append(f"Some headlines for {ticker} could not be scored.")
        evidence = []
        for item in items:
            if item.relevant is False:
                continue
            key = f"news:{ticker}:{item.id}"
            if item.score is None:
                reading = "not scored"
            else:
                reading = f"sentiment {item.score:+.1f}: {item.reason}"
            if self.news.is_negative(item):
                self.negative_news.add(key)
            evidence.append(Evidence(
                id=key, label="Headline", value=f"{item.title} ({reading})",
                shared=f"{item.title} ({reading})", url=item.url))
        return evidence
