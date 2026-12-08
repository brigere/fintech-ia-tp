"""In-memory fake backend for validating the UI. All prices and news are invented."""

import re
from datetime import date, timedelta

from .models import Action, Evidence, Lot, Position, Profile, Recommendation, Reply, Risk

SCENARIOS = ["Normal", "News unavailable", "Prices stale", "Agent unavailable"]

# ticker: (price, trend)
MARKET = {
    "AAPL": (232.0, "up"),
    "AMZN": (221.0, "up"),
    "INTC": (35.0, "down"),
    "KO": (64.0, "flat"),
    "MSFT": (430.0, "up"),
    "NVDA": (178.0, "up"),
    "TSLA": (240.0, "down"),
}

NEWS = {
    "AAPL": "[MOCK] Services revenue beats expectations",
    "INTC": "[MOCK] Foundry customer delays order",
    "KO": "[MOCK] Dividend unchanged this quarter",
    "NVDA": "[MOCK] Data center demand stays strong",
    "TSLA": "[MOCK] Regulator opens probe into braking software",
}
BAD_NEWS = {"TSLA"}  # news that makes the mock agent more cautious

# risk: (stop-loss %, take-profit %, max weight %)
LIMITS = {
    Risk.CONSERVATIVE: (8, 20, 20),
    Risk.MODERATE: (12, 30, 30),
    Risk.AGGRESSIVE: (20, 50, 40),
}

DEMO_LOTS = [
    Lot(ticker="AAPL", quantity=10, entry_price=190, acquired=date(2026, 3, 2)),
    Lot(ticker="NVDA", quantity=8, entry_price=95, acquired=date(2025, 6, 11)),
    Lot(ticker="INTC", quantity=40, entry_price=44, acquired=date(2026, 8, 20)),
    Lot(ticker="KO", quantity=30, entry_price=62, acquired=date(2026, 1, 15)),
    Lot(ticker="TSLA", quantity=6, entry_price=250, acquired=date(2026, 9, 30)),
]


class MockBackend:
    def __init__(self) -> None:
        self.lots = list(DEMO_LOTS)
        self.profile = Profile()
        self.scenario = "Normal"

    def save_lots(self, rows: list[dict]) -> list[str]:
        """Replace all lots. Nothing is saved if any row is invalid."""
        lots, errors = [], []
        for number, row in enumerate(rows, start=1):
            ticker = str(row.get("ticker") or "").strip().upper()
            try:
                lot = Lot(**{**row, "ticker": ticker})
            except ValueError:
                errors.append(f"Row {number}: fill every field; quantity and price must be > 0.")
                continue
            if ticker not in MARKET:
                errors.append(f"Row {number}: unknown ticker '{ticker}'. Mock: {', '.join(MARKET)}.")
            elif lot.acquired > date.today():
                errors.append(f"Row {number}: acquisition date is in the future.")
            else:
                lots.append(lot)
        if not errors:
            self.lots = lots
        return errors

    def _price_date(self) -> date:
        return date.today() - timedelta(days=9 if self.scenario == "Prices stale" else 1)

    def positions(self) -> list[Position]:
        totals: dict[str, tuple[float, float]] = {}
        for lot in self.lots:
            quantity, cost = totals.get(lot.ticker, (0, 0))
            totals[lot.ticker] = (quantity + lot.quantity, cost + lot.quantity * lot.entry_price)
        total_value = sum(q * MARKET[t][0] for t, (q, _) in totals.items())
        result = []
        for ticker, (quantity, cost) in totals.items():
            price = MARKET[ticker][0]
            value = quantity * price
            result.append(
                Position(
                    ticker=ticker,
                    quantity=quantity,
                    average_cost=cost / quantity,
                    price=price,
                    price_date=self._price_date(),
                    value=value,
                    pnl=value - cost,
                    pnl_pct=(value - cost) / cost * 100,
                    weight_pct=value / total_value * 100,
                )
            )
        return result

    def _baseline(self, p: Position) -> tuple[Action, bool, str]:
        stop, take, max_weight = LIMITS[self.profile.risk]
        trend = MARKET[p.ticker][1]
        if self.scenario == "Prices stale":
            rule = f"Last price is from {p.price_date}, too old to advise."
            if p.pnl_pct <= -stop:
                rule += " The stop-loss may be breached."
            return Action.NO_RECOMMENDATION, True, rule
        if p.pnl_pct <= -stop:
            return Action.SELL, True, f"Stop-loss: loss reached the -{stop}% limit."
        if p.pnl_pct >= take:
            return Action.TAKE_PARTIAL_PROFITS, False, f"Gain reached the +{take}% target."
        if trend == "up" and p.weight_pct < max_weight:
            return Action.BUY, False, f"Uptrend and weight below the {max_weight}% maximum."
        return Action.HOLD, False, "No limit or trend condition triggered."

    def recommendation(self, p: Position) -> Recommendation:
        baseline, locked, rule = self._baseline(p)
        day = p.price_date.isoformat()
        evidence = [
            Evidence(id=f"price:{p.ticker}:{day}", label="Last close", value=f"${p.price:,.2f}"),
            Evidence(id=f"pnl:{p.ticker}", label="P&L from average cost", value=f"{p.pnl_pct:+.1f}%"),
            Evidence(id=f"weight:{p.ticker}", label="Portfolio weight", value=f"{p.weight_pct:.0f}%"),
            Evidence(id=f"trend:{p.ticker}", label="Trend (mock)", value=MARKET[p.ticker][1]),
        ]
        action = baseline
        explanation = "The rule result stands; nothing in the news argues for more caution."
        headline = NEWS.get(p.ticker)
        if self.scenario == "News unavailable":
            explanation = "News could not be fetched, so this is the rule result only."
        elif headline:
            evidence.append(Evidence(id=f"news:{p.ticker}:1", label="Headline", value=headline))
            if p.ticker in BAD_NEWS and not locked and baseline != Action.SELL:
                action = Action.SELL
                explanation = "Negative news adds risk to a downtrend, so I am more cautious."
        if locked:
            explanation = "This result is fixed by a safety rule and I cannot change it."
        return Recommendation(
            ticker=p.ticker,
            action=action,
            baseline=baseline,
            locked=locked,
            rule=rule,
            explanation=explanation,
            evidence=evidence,
        )

    def ask(self, question: str) -> Reply:
        """Keyword matching that stands in for the agent."""
        if self.scenario == "Agent unavailable":
            return Reply(
                text="I can't reach the language model. Your portfolio tab still works.",
                warnings=["Agent unavailable"],
            )
        positions = self.positions()
        if not positions:
            return Reply(text="Your portfolio is empty. Add a holding in the Portfolio tab.")
        warnings = {
            "News unavailable": ["News is unavailable; sentiment was not considered."],
            "Prices stale": ["Prices are out of date."],
        }.get(self.scenario, [])
        words = set(re.findall(r"[a-z&]+", question.lower()))
        named = [p for p in positions if p.ticker.lower() in words]
        if words & {"ignore", "override"}:
            text = "I can't override a safety rule. Here is where your holdings stand."
            chosen = named or positions
        elif named:
            text, chosen = "Here is my view.", named
        elif words & {"worst", "best"}:
            pick = min if "worst" in words else max
            p = pick(positions, key=lambda x: x.pnl_pct)
            text, chosen = f"{p.ticker} is your {'worst' if pick is min else 'best'} position.", [p]
        elif words & {"review", "portfolio", "sell", "buy", "should"}:
            text, chosen = "Review of your portfolio, most urgent first.", positions
        else:
            return Reply(text="This mock understands: a ticker, 'worst', 'best' or 'review'.")
        order = [Action.SELL, Action.TAKE_PARTIAL_PROFITS, Action.BUY, Action.HOLD,
                 Action.NO_RECOMMENDATION]
        recs = sorted((self.recommendation(p) for p in chosen), key=lambda r: order.index(r.action))
        return Reply(text=text, recommendations=recs, warnings=warnings)
