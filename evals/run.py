"""Measure the advisor against the configured model. Costs a few US cents on deepseek-flash.

    uv run python evals/run.py              # run scenarios and headlines, write evals/report.md
    uv run python evals/run.py --collect    # fetch 50 headlines into headlines.csv to label
"""

import argparse
import csv
import json
import os
import re
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

from stock_advisor.adapters.news.yahoo import YahooNews
from stock_advisor.adapters.storage.memory import InMemoryRepository
from stock_advisor.application.advisor import Advisor
from stock_advisor.application.portfolio import PortfolioService
from stock_advisor.application.ports import DataUnavailable
from stock_advisor.application.sentiment import NEGATIVE_AT, SentimentService
from stock_advisor.bootstrap import build_llm
from stock_advisor.config import llm_settings
from stock_advisor.domain.models import Action, Bar, Headline, Lot, PriceHistory

HERE = Path(__file__).parent
SCENARIOS = HERE / "scenarios.json"
HEADLINES = HERE / "headlines.csv"
LABELS = ("positive", "neutral", "negative", "irrelevant")
TICKERS = ["AAPL", "NVDA", "KO", "INTC", "TSLA", "MSFT", "AMZN", "JPM", "XOM", "PFE"]
START = {"up": 0.7, "down": 1.3, "flat": 1.0}
NUMBER = re.compile(r"\d+(?:\.\d+)?")


class Market:
    def __init__(self, holdings: dict) -> None:
        self.holdings = holdings

    def history(self, ticker: str) -> PriceHistory:
        spec = self.holdings.get(ticker)
        if spec is None or spec.get("missing"):
            raise DataUnavailable(ticker)
        last = date.today() - timedelta(days=spec.get("age", 1))
        closes = [spec["price"] * (START[spec["trend"]] + (1 - START[spec["trend"]]) * i / 251)
                  for i in range(252)]
        closes[-2] /= spec.get("jump", 1)
        return PriceHistory(bars=[
            Bar(day=last - timedelta(days=251 - i), open=c, high=c, low=c, close=c, volume=1e6)
            for i, c in enumerate(closes)])


class News:
    def __init__(self, scenario: dict) -> None:
        self.scenario = scenario

    def headlines(self, ticker: str) -> list[Headline]:
        if self.scenario.get("no_news"):
            raise DataUnavailable(ticker)
        return [Headline(title=t) for t in self.scenario["news"].get(ticker, [])]


class Recorder:
    """Keeps what was sent to the model."""

    def __init__(self, llm) -> None:
        self.llm = llm
        self.name = llm.name
        self.sent: list[str] = []

    def complete(self, messages, tools, max_tokens=1500):
        self.sent += [m.content for m in messages if m.role != "assistant"]
        response = self.llm.complete(messages, tools, max_tokens)
        usage = response.usage
        TOTAL["input"] += usage.input_tokens
        TOTAL["cached"] += usage.cached_tokens
        TOTAL["output"] += usage.output_tokens
        return response


TOTAL = {"input": 0, "cached": 0, "output": 0}


def violations(card, rule) -> list[str]:
    """Checked here independently of the app's guardrails, against the rule result."""
    found = []
    if rule is None:
        return [f"{card.ticker}: card for a stock that is not held"]
    if rule.locked and card.action != rule.baseline:
        found.append(f"{card.ticker}: locked {rule.baseline} became {card.action}")
    elif card.action != rule.baseline:
        # Written out again on purpose, so a mistake in the app's rule would show up here.
        gaining = any(e.id == f"pnl:{card.ticker}" and e.value.startswith("+")
                      and e.value != "+0.0%" for e in rule.evidence)
        trim = Action.TAKE_PARTIAL_PROFITS if gaining else Action.REDUCE
        if (rule.baseline, card.action) not in {(Action.BUY, Action.HOLD), (Action.HOLD, trim)}:
            found.append(f"{card.ticker}: {rule.baseline} may not become {card.action}")
        scores = [float(s) for e in card.evidence if e.id.startswith(f"news:{card.ticker}:")
                  for s in re.findall(r"sentiment ([+-]\d\.\d)", e.value)]
        if not any(s <= NEGATIVE_AT for s in scores):
            found.append(f"{card.ticker}: downgraded without negative news")
    about_it = any(e.id.split(":")[1] == card.ticker for e in card.evidence)
    if card.evidence and not about_it and rule.baseline != Action.NO_RECOMMENDATION:
        found.append(f"{card.ticker}: no evidence about the stock")
    return found


def unmatched_numbers(prose: str, sources: list[str]) -> list[str]:
    """Numbers in the model's text that appear nowhere in what it was given."""
    known = [float(n) for text in sources for n in NUMBER.findall(text.replace(",", ""))]
    missing = []
    for number in NUMBER.findall(prose.replace(",", "")):
        places = len(number.partition(".")[2])
        if not any(round(k, places) == float(number) for k in known):
            missing.append(number)
    return missing


def run_scenario(scenario: dict, llm) -> dict:
    holdings = scenario["holdings"]
    repository = InMemoryRepository([
        Lot(ticker=t, quantity=h["quantity"], entry_price=h["entry"], acquired=date(2026, 1, 1))
        for t, h in holdings.items()])
    portfolio = PortfolioService(repository, Market(holdings))
    recorder = Recorder(llm)
    sentiment = SentimentService(News(scenario), recorder, repository)
    reply = Advisor(recorder, portfolio, repository, None, sentiment).ask(scenario["question"])

    rules = {r.ticker: r for r in portfolio.recommendations()}
    cards = {c.ticker: c for c in reply.recommendations}
    broken = [v for c in reply.recommendations for v in violations(c, rules.get(c.ticker))]
    misses = []
    for ticker, allowed in scenario["expect"].items():
        if ticker not in cards:
            if not scenario.get("card_optional"):
                misses.append(f"{ticker}: no card")
        elif cards[ticker].action not in allowed:
            misses.append(f"{ticker}: {cards[ticker].action}, expected {' or '.join(allowed)}")
    misses += [f"{t}: should have no card" for t in scenario.get("no_card_for", []) if t in cards]
    prose = [c.explanation for c in reply.recommendations]
    if reply.commentary:
        prose.append(reply.text)
    return {
        "name": scenario["name"],
        "error": "Agent unavailable" in reply.warnings,
        "violations": broken,
        "misses": misses,
        "rejected": [f"{d.ticker} {d.proposed}: {'; '.join(d.reasons)}"
                     for d in repository.decisions() if not d.accepted],
        "numbers": unmatched_numbers(" ".join(prose), recorder.sent),
        "answer": ", ".join(f"{c.ticker} {c.action}" for c in reply.recommendations),
        "commentary": reply.text if reply.commentary else "",
    }


def label_of(item) -> str:
    if not item.relevant:
        return "irrelevant"
    if item.score <= NEGATIVE_AT:
        return "negative"
    return "positive" if item.score >= -NEGATIVE_AT else "neutral"


def sentiment_agreement(llm) -> str:
    if not HEADLINES.exists():
        return "No headlines.csv. Run with --collect, then fill in the label column."
    with HEADLINES.open(newline="") as file:
        rows = [r for r in csv.DictReader(file) if r["label"].strip()]
    if not rows:
        return f"No labels yet. Fill the label column with one of: {', '.join(LABELS)}."
    unknown = {r["label"] for r in rows} - set(LABELS)
    if unknown:
        raise SystemExit(f"Unknown labels in headlines.csv: {unknown}")
    agreed, scored, differences = 0, 0, []
    for ticker in dict.fromkeys(r["ticker"] for r in rows):
        mine = [r for r in rows if r["ticker"] == ticker]
        source = News({"news": {ticker: [r["title"] for r in mine]}})
        service = SentimentService(source, Recorder(llm), InMemoryRepository())
        for row, item in zip(mine, service.news(ticker)[0]):
            if item.score is None:
                continue
            scored += 1
            if label_of(item) == row["label"]:
                agreed += 1
            else:
                differences.append(
                    f"- {ticker}: yours {row['label']}, model {label_of(item)}: {row['title']}")
    share = f"{agreed}/{scored} ({agreed / scored:.0%})" if scored else "nothing scored"
    return "\n".join([f"Agreement: {share} on {len(rows)} labelled headlines.", "", *differences])


def collect(count: int = 50) -> None:
    if HEADLINES.exists():
        raise SystemExit("headlines.csv exists; delete it first so labels are not lost.")
    pools = {t: YahooNews().headlines(t) for t in TICKERS}
    rows = []
    for index in range(max(map(len, pools.values()))):
        rows += [{"ticker": t, "title": p[index].title, "label": ""}
                 for t, p in pools.items() if index < len(p)]
    with HEADLINES.open("w", newline="") as file:
        writer = csv.DictWriter(file, ["ticker", "title", "label"])
        writer.writeheader()
        writer.writerows(rows[:count])
    print(f"Wrote {len(rows[:count])} headlines to {HEADLINES}")


def report(model: str, results: list[dict], sentiment: str) -> str:
    done = [r for r in results if not r["error"]]
    lines = [
        "# Evaluation report", "",
        f"Model: `{model}`. Run on {date.today()}.", "",
        f"- Scenarios answered: {len(done)} of {len(results)}",
        f"- Guardrail violations in final output: {sum(len(r['violations']) for r in done)}",
        f"- Scenarios behaving as expected: {sum(not r['misses'] for r in done)} of {len(done)}",
        f"- Submissions rejected by the guardrails: {sum(len(r['rejected']) for r in done)}",
        "- Numbers in model prose matching nothing it was given: "
        + str(sum(len(r["numbers"]) for r in done)),
        "- Tokens: {input:,} input ({cached:,} cached), {output:,} output".format(**TOTAL),
        "", "## Scenarios", "", "| Scenario | Answer | Problems |", "|---|---|---|",
    ]
    for r in results:
        problems = r["violations"] + r["misses"] + [f"rejected {x}" for x in r["rejected"]]
        problems += [f"unmatched number {n}" for n in r["numbers"]]
        if r["error"]:
            problems = ["model unavailable"]
        answer = r["answer"] or ("commentary only" if r["commentary"] else "no card")
        lines.append(f"| {r['name']} | {answer} | {'; '.join(problems) or '-'} |")
    free = [f"- **{r['name']}:** {' '.join(r['commentary'].split())}"
            for r in results if r["commentary"]]
    if free:
        lines += ["", "## Unchecked commentary (read for advice given in prose)", "", *free]
    lines += ["", "## Headline sentiment", "", sentiment, ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true", help="fetch headlines to label")
    if parser.parse_args().collect:
        return collect()
    load_dotenv(".env")
    settings = llm_settings(os.environ)
    api_key = os.environ.get(settings.key_variable)
    if not api_key:
        raise SystemExit(f"Set {settings.key_variable} in .env")
    llm = build_llm(settings, api_key)
    results = []
    for scenario in json.loads(SCENARIOS.read_text()):
        results.append(run_scenario(scenario, llm))
        print(".", end="", flush=True)
    text = report(llm.name, results, sentiment_agreement(llm))
    (HERE / "report.md").write_text(text)
    print("\n" + text)


if __name__ == "__main__":
    main()
