# CLAUDE.md

CEIA course project, solo, 1-2 weeks: a chat advisor for a US stock portfolio. Keep it simple.

Current state: all plan tasks are built. Open: the Checkpoint 3 review. `evals/headlines.csv` holds hand labels; do not overwrite or edit them. Read `tasks/plan.md` (design, rules, tasks) and `tasks/todo.md` (progress) before implementing. `docs/ideas/stock-advisor-mvp.md` narrows the SRS in `docs/`; where they differ, the idea summary and plan win.

## Commands

```bash
uv sync
uv run streamlit run app.py
uv run pytest
uv run ruff check .
uv run python evals/run.py   # real model calls, a few US cents at most
```

Use `uv` for everything. Python is pinned to 3.12; the system Python is newer.

## Working agreements

- Commit only when the user says so.
- Work one task at a time from the plan, and stop at its checkpoints for review.
- Never read out, print or commit API keys. They live in `.env` (see `.env.example`).
- Keep model costs minimal: `deepseek-flash`, thinking off, cache what can be cached.

## Design invariants

- Caution order is `Buy < Hold < Take partial profits = Reduce < Sell`. The model may keep the rule baseline, or move one step on negative news: `Buy` to `Hold`; `Hold` to `Take partial profits` (gaining) or `Reduce` (flat or losing). Nothing else, and never to `Sell`: only the stop-loss rule gives `Sell`. Rules never give `Reduce`.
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

Streamlit, SQLite through stdlib `sqlite3`, Pydantic, `yfinance` (prices, fundamentals, news), and the `openai` SDK pointed at DeepSeek (default provider), with an `anthropic` SDK adapter as the second. Both SDKs use `httpx2`, not `httpx`. Do not add LangChain, LangGraph, CrewAI, MCP, FastAPI, an ORM or a vector database without asking.

## Notes

- `STOCK_ADVISOR_MODE=demo` runs on invented data with no model; tests use it. `demo-agent` is the same data with the real model. `STOCK_ADVISOR_DB` overrides the database path.
- Demo mode has no model: `application/keyword_chat.py` and the negative-headline downgrade in `application/portfolio.py` stand in for the agent there.
- Escape `$` in Streamlit markdown, or it renders as LaTeX (see `md()` in `app.py`).
- Structured model output goes through a tool call (not JSON mode), validated with Pydantic.
- Anything sent to the model comes from `Evidence.shared`, never `Evidence.value`.
- Headlines and model text are untrusted: pass them through `md()` before rendering.
- Evidence rule: every cited ID must exist, and at least one must belong to the recommended ticker. Comparing against other tickers is allowed.
