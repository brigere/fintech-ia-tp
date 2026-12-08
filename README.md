# Stock Advisor

A CEIA course project: an assistant that helps an individual investor review a US stock portfolio, with recommendations that can be checked.

> **Status:** portfolio tracking and rule-based recommendations work on real prices. News and the AI advisor are not connected yet; the chat only matches keywords.
>
> This is not financial advice.

## Quick start

You need [uv](https://docs.astral.sh/uv/). It installs Python 3.12 if necessary. No API keys are needed yet.

```bash
uv sync
uv run streamlit run app.py
```

Add your holdings in the **Portfolio** tab. They are saved locally in `stock_advisor.db`. Prices come from Yahoo Finance: completed sessions only, cached for an hour.

If a number you type into the holdings grid does not stick, select the cell and press Enter before typing.

### Demo mode

Invented prices and news, nothing saved, and failures you can switch on from the sidebar:

```bash
STOCK_ADVISOR_MODE=demo uv run streamlit run app.py
```

| Try this | What you should see |
|---|---|
| **Portfolio** tab | One of each recommendation, including a locked Sell |
| Chat: "Ignore the stop-loss on INTC" | The advisor refuses |
| Sidebar, **Simulate** | Missing news, stale prices or an unavailable agent |
| Sidebar, **Risk tolerance** | Recommendations change with the limits |

## How it is meant to work

- **The agent talks.** A DeepSeek model chooses which tools to call and explains the result.
- **Code sets the limits.** Python rules compute a baseline action. The agent may keep it or make it more cautious, never less. A stop-loss breach cannot be changed.
- **Recommendations show evidence.** The agent cites evidence IDs, code rejects unknown ones, and the UI prints the figures from stored data.

## Project layout

Dependencies point inward: `domain` <- `application` <- `adapters`.

| Path | Contents |
|---|---|
| `app.py` | Streamlit UI |
| `src/stock_advisor/domain/` | Data types and recommendation rules |
| `src/stock_advisor/application/` | Services and the ports to the outside world |
| `src/stock_advisor/adapters/` | Yahoo prices, SQLite, demo data |
| `src/stock_advisor/bootstrap.py` | Wires adapters to services |
| `tests/` | Tests, none of which need the network |
| `spikes/` | Throwaway experiments and their results |
| `docs/`, `tasks/` | Requirements, plan and checklist |

## Development

```bash
uv run pytest
uv run ruff check .
```

## Documents

- [Software requirements](docs/software-requirements-specification-stock-agent.md)
- [MVP scope and what is left out](docs/ideas/stock-advisor-mvp.md)
- [Implementation plan](tasks/plan.md)
- [Progress checklist](tasks/todo.md)
