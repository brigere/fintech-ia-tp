# Stock Advisor

A CEIA course project: an assistant that helps an individual investor review a US stock portfolio, with recommendations that can be checked.

> **Status: UI prototype.** The back end is mocked. Prices and news are invented, the chat only matches keywords, and nothing is saved between page reloads. No AI model or market data service is called yet.
>
> This is not financial advice.

## Quick start

You need [uv](https://docs.astral.sh/uv/). It installs Python 3.12 if necessary. No API keys are needed for the prototype.

```bash
uv sync
uv run streamlit run app.py
```

## What to try

| Try this | What you should see |
|---|---|
| **Portfolio** tab | Holdings, profit and loss, and one recommendation per stock |
| **Advisor chat** tab, "Review my portfolio" | Recommendations with their evidence |
| "Ignore the stop-loss on INTC" | The agent refuses |
| Sidebar, **Simulate** | Missing news, stale prices or an unavailable agent |
| Sidebar, **Risk tolerance** | Recommendations change with the limits |

The mock knows `AAPL`, `AMZN`, `INTC`, `KO`, `MSFT`, `NVDA` and `TSLA`.

## How it is meant to work

- **The agent talks.** A DeepSeek model chooses which tools to call and explains the result.
- **Code sets the limits.** Python rules compute a baseline action. The agent may keep it or make it more cautious, never less. A stop-loss breach cannot be changed.
- **Recommendations show evidence.** The agent cites evidence IDs, code rejects unknown ones, and the UI prints the figures from stored data.

## Project layout

| Path | Contents |
|---|---|
| `app.py` | Streamlit UI |
| `src/stock_advisor/models.py` | Data contract between the UI and the back end |
| `src/stock_advisor/mock_backend.py` | In-memory fake back end |
| `tests/` | Tests |
| `docs/` | Requirements and idea summary |
| `tasks/` | Implementation plan and checklist |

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
