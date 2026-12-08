# CLAUDE.md

CEIA course project, solo, 1-2 weeks: a chat advisor for a US stock portfolio. Keep it simple.

Current state: portfolio, prices and rules are real (Tasks 0-5); news and the agent are not built. Read `tasks/plan.md` (design, rules, tasks) and `tasks/todo.md` (progress) before implementing. `docs/ideas/stock-advisor-mvp.md` narrows the SRS in `docs/`; where they differ, the idea summary and plan win.

## Commands

```bash
uv sync
uv run streamlit run app.py
uv run pytest
uv run ruff check .
```

Use `uv` for everything. Python is pinned to 3.12; the system Python is newer.

## Working agreements

- Commit only when the user says so.
- Work one task at a time from the plan, and stop at its checkpoints for review.
- Never read out, print or commit API keys. They live in `.env` (`DEEPSEEK_API_KEY`, `FINNHUB_API_KEY`).

## Design invariants

- Caution order is `Buy < Hold < Take partial profits < Sell`. The model may keep the rule baseline or move toward `Sell`, never the other way.
- Locked results (stop-loss breach, bad or stale data) cannot be changed by the model.
- Recommendations cite evidence IDs that code validates. The UI renders figures from stored data, not from model text.
- The model receives tickers, weights and percentages, never quantities, cost basis or dollar values.
- News text is untrusted input.
- Rules code has no I/O and no LLM calls.
- The UI talks only to the services from `bootstrap.py` and the types in `domain/models.py`.

## Architecture

Layout (see `tasks/plan.md`): `domain` <- `application` <- `adapters`, wired in `bootstrap.py`.

- `domain` and `application` never import adapters, Streamlit or vendor SDKs.
- Every external service sits behind a port in `application/ports.py`.
- The model provider must be switchable by configuration. No DeepSeek-specific or other vendor-specific behavior outside `adapters/llm/`.
- Add an abstraction only at an external boundary or when a second implementation exists.

## Chosen stack

Streamlit, SQLite through stdlib `sqlite3`, Pydantic, `yfinance`, Finnhub news, and the `openai` SDK pointed at DeepSeek (default provider), with an `anthropic` SDK adapter as the second. The `openai` and `anthropic` SDKs and Finnhub are not added yet. Do not add LangChain, LangGraph, CrewAI, MCP, FastAPI, an ORM or a vector database without asking.

## Notes

- `STOCK_ADVISOR_MODE=demo` runs on invented data; tests use it. `STOCK_ADVISOR_DB` overrides the database path.
- `application/advisor.py` (keyword chat) and the negative-headline downgrade in `application/portfolio.py` are stand-ins for Tasks 6b to 8.
- Escape `$` in Streamlit markdown, or it renders as LaTeX (see `md()` in `app.py`).
- DeepSeek JSON mode can return blank content; validate and retry.
- DeepSeek tool calling is verified with thinking off (`spikes/RESULTS.md`). Finnhub is not (Task 2).
- Evidence rule for Task 7: every cited ID must exist, and at least one must belong to the recommended ticker. Comparing against other tickers is allowed.
