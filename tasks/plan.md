# Implementation Plan: Stock Advisor MVP

## Overview
A local Streamlit app where a user records US stock holdings and chats with an LLM agent (DeepSeek by default) about them. Python rules bound every recommendation and every recommendation cites stored data. Idea summary: `docs/ideas/stock-advisor-mvp.md`. Requirements: `docs/software-requirements-specification-stock-agent.md`.

## Architecture

Clean architecture with ports and adapters. Dependencies point inward only.

```
app.py (Streamlit) ---> application ---> domain
                           ^  ports
                           |
        adapters: llm, market, news, storage (implement the ports)
        bootstrap.py reads config and wires adapters into the application
```

```
src/stock_advisor/
  domain/        models.py, rules.py, guardrails.py   no I/O, no SDKs
  application/   ports.py, advisor.py (agent loop), tools.py, portfolio.py, sentiment.py
  adapters/
    llm/         openai_compatible.py, anthropic.py, fake.py
    market/      yahoo.py
    news/        yahoo.py
    storage/     sqlite.py
  config.py      provider, model, base URL, key variable name
  bootstrap.py   the only module that names concrete adapters
```

Layers still map to SRS 3.4: ingestion (`adapters/market`, `adapters/news`), reasoning (`application`), guardrails (`domain`), interface (`app.py`).

### Ports

| Port | Responsibility | Adapters |
|---|---|---|
| `LLMProvider` | `complete(messages, tools) -> LLMResponse` | OpenAI-compatible, Anthropic, fake |
| `MarketData` | Daily prices and fundamentals | yfinance, demo |
| `NewsSource` | Headlines for a ticker | yfinance, demo |
| `Repository` | Lots, profile, cache, logs | SQLite, in-memory |

### Switching model provider

Changing provider is a configuration change; adding a new API format is one new adapter file.

```
LLM_PROVIDER=openai_compatible   # or: anthropic
LLM_MODEL=deepseek-flash
LLM_BASE_URL=https://api.deepseek.com
LLM_API_KEY_ENV=DEEPSEEK_API_KEY
```

- The application uses its own message, tool-definition and tool-call types. No SDK type leaves its adapter.
- Tool arguments are validated with Pydantic in the application, so correctness never depends on a provider feature such as strict mode.
- Each assistant message carries an opaque `provider_data` field that its adapter gets back on the next turn. Some APIs require reasoning blocks to be returned with tool results.
- Adapters turn SDK errors into one set of application errors (unavailable, rate limited, invalid response).
- One shared contract test suite runs against every adapter.
- DeepSeek also offers an Anthropic-format endpoint (`https://api.deepseek.com/anthropic`), so the Anthropic adapter can be exercised without an Anthropic key.
- Google is expected to work through the OpenAI-compatible adapter. This is not verified.
- The consent notice names the configured provider. Logs and cached sentiment record provider and model.
- Switching providers changes behavior, not just wiring. Re-run the evaluation set after a switch.

### Design patterns used

| Pattern | Where | Why |
|---|---|---|
| Adapter | `adapters/*` | Isolate vendors |
| Factory | `bootstrap.py` | Choose adapters from config |
| Repository | storage | Swap SQLite or test in memory |
| Chain of responsibility | rules and guardrail checks, as ordered lists of small functions | Add a rule without editing the others |
| Decorator | retry and caching around ports | Keep adapters thin |

Not doing: a dependency injection framework, plugin discovery, or interfaces for things with no external boundary.

## Architecture Decisions
- **Python 3.12 managed by `uv`** (the system Python is 3.14), with `pytest` and `ruff`.
- **Plain agent loop, no framework.** Easier to explain, test and trace.
- **Ports at every external boundary** (model, market data, news, storage), so vendors can change without touching rules or the agent loop.
- **stdlib `sqlite3`, no ORM.** Few tables, one user.
- **Final answer is a `submit_recommendation` tool call**, validated with Pydantic. The turn ends there, so no free text can contradict the card.
- **The UI renders all figures from SQLite.** The model's prose is explanation only.
- **Privacy:** the model receives weights and percentages, never share counts, cost basis or dollar values. A consent notice precedes the first chat. This does not cover what the user types.
- **News is untrusted input.** The sentiment scorer returns only a fixed schema, and the caution rule means an injected headline cannot produce a Buy.

## Recommendation Rules

Caution order: `BUY < HOLD < TAKE_PARTIAL_PROFITS = REDUCE < SELL`.

Evaluated in this order, first match wins:

| # | Condition | Baseline | Locked |
|---|---|---|---|
| 1 | Price missing, last close over 4 days old, or one-day move over 25% | `NO_RECOMMENDATION` | yes |
| 2 | Loss from average cost at or beyond stop-loss | `SELL` | yes |
| 3 | Gain at or beyond take-profit | `TAKE_PARTIAL_PROFITS` | no |
| 4 | Close > SMA50 > SMA200 and weight below maximum | `BUY` | no |
| 5 | Anything else | `HOLD` | no |

Defaults (proposed, please confirm):

| Profile | Stop-loss | Take-profit | Max weight |
|---|---|---|---|
| Conservative | -8% | +20% | 20% |
| Moderate | -12% | +30% | 30% |
| Aggressive | -20% | +50% | 40% |

The agent may keep the baseline or move it one step: `BUY` to `HOLD`; `HOLD` to `TAKE_PARTIAL_PROFITS` if the position is gaining, otherwise `REDUCE`. It never moves to `SELL` (changed 2026-12-08: one headline is too thin to sell everything). A move requires a cited headline about that ticker, scored negative. Locked results cannot change. Investment horizon and expected return are context for the explanation, not rule inputs.

## Task List

### UI prototype (before Phase 0)

#### Task 0: Clickable UI with a mocked back end
**Description:** Streamlit screens over an in-memory fake (`mock_backend.py`), to validate interaction before building logic. `models.py` is the contract the real back end must return.
**Acceptance criteria:**
- [x] Holdings editing, recommendation cards, chat and evidence work on invented data
- [x] News, price and agent failures can be simulated
- [x] Human has tried it and the UI changes are agreed
**Verification:** `uv run pytest`; `uv run streamlit run app.py`
**Dependencies:** None
**Files:** `app.py`, `src/stock_advisor/models.py`, `src/stock_advisor/mock_backend.py`, `tests/test_ui_smoke.py`
**Scope:** M

Later tasks replace the mock piece by piece. Tasks 3, 5, 6b and 9 start from the existing screens, and the mock is removed or kept only for demo data (Task 10). The mock's rules are a stand-in; Task 5 writes the tested ones.

### Phase 0: Prove the risky parts (as soon as keys exist)

#### Task 1: DeepSeek tool-calling spike
**Description:** Throwaway script with two fake tools and `submit_recommendation`.
**Acceptance criteria:**
- [x] 20 scripted questions run, with failures counted by type (no tool call, bad arguments, unknown evidence ID)
- [x] Decided: thinking off, no strict mode (`spikes/RESULTS.md`)
**Verification:** At least 18 of 20 end in a valid submission.
**Dependencies:** None. Needs `DEEPSEEK_API_KEY`.
**Files:** `spikes/deepseek_tools.py`, `spikes/RESULTS.md`
**Scope:** S

#### Task 2: Data source spike
**Description:** Pull prices, fundamentals and one week of news for 5 tickers.
**Acceptance criteria:**
- [ ] Finnhub free-tier access and limits confirmed (skipped: no key, `yfinance` chosen)
- [x] News source chosen (`yfinance`), with the share of relevant headlines noted
**Verification:** Read the headlines by hand; record the result.
**Dependencies:** None. Needs `FINNHUB_API_KEY`.
**Files:** `spikes/data_sources.py`, `spikes/RESULTS.md`
**Scope:** S

### Checkpoint 0: Go or no-go
- [x] Both spikes meet their bar, or the design is adjusted

This checkpoint gates the agent and news work (Tasks 6a onward). Tasks 2a to 5 need no API keys and can start before it.

### Phase 1: Portfolio without AI

#### Task 2a: Domain and application layers
**Description:** Move the data types into `domain` and put one application service between the UI and the mock.
**Acceptance criteria:**
- [x] `app.py` calls only the application service, obtained from `bootstrap.py`
- [x] The UI behaves as before
**Verification:** `uv run pytest`; click through the app.
**Dependencies:** 0 (UI agreed)
**Files:** `domain/models.py`, `application/advisor.py`, `bootstrap.py`, `app.py`, `tests/test_ui_smoke.py`
**Scope:** M

#### Task 2b: Data ports and demo adapters
**Description:** Split the mock into ports for market data, news and storage, each with a demo or in-memory adapter.
**Acceptance criteria:**
- [x] `mock_backend.py` is gone and the failure simulations still work
- [x] A test fails if `domain` or `application` imports an adapter, Streamlit or a vendor SDK
**Verification:** `uv run pytest`; click through each simulation.
**Dependencies:** 2a
**Files:** `application/ports.py`, `adapters/` (demo and in-memory), `bootstrap.py`, `tests/test_architecture.py`
**Scope:** M

#### Task 3: Record and view holdings
**Description:** SQLite adapter behind the existing holdings grid and profile controls.
**Acceptance criteria:**
- [x] Lots (ticker, price, quantity, date) and profile (risk, horizon, expected return) survive a restart
- [x] Invalid input (non-positive numbers, future date) is rejected with a message
- [x] The SQLite and in-memory repositories pass the same tests
**Verification:** `uv run pytest`; add a lot in `uv run streamlit run app.py` and restart.
**Dependencies:** 2b
**Files:** `adapters/storage/sqlite.py`, `application/portfolio.py`, `app.py`, `tests/test_repository.py`
**Scope:** M

#### Task 4: Prices and P&L
**Description:** Fetch daily OHLCV, cache it, and show P&L per stock and for the portfolio. Prices refresh when the app is used; there is no scheduler.
**Acceptance criteria:**
- [x] Multiple lots of a ticker use weighted average cost; at least 200 sessions of history are cached for the moving averages
- [x] If the fetch fails, cached prices are shown with their date
- [x] Unknown tickers are rejected on entry
**Verification:** `uv run pytest` (fake price provider, no network); compare one P&L by hand.
**Dependencies:** 3
**Files:** `adapters/market/yahoo.py`, `application/portfolio.py`, `adapters/storage/sqlite.py`, `app.py`, `tests/test_portfolio.py`
**Scope:** M

#### Task 5: Rule-based recommendation cards
**Description:** Implement the moving averages and the rules table, and show a baseline per holding.
**Acceptance criteria:**
- [x] Every row and threshold boundary of the rules table has a test
- [x] Each card shows the rule that fired and the figures behind it
**Verification:** `uv run pytest tests/test_rules.py`; a seeded losing position shows a locked `SELL`.
**Dependencies:** 4
**Files:** `domain/rules.py`, `app.py`, `tests/test_rules.py`
**Scope:** M

### Checkpoint 1: Useful with no LLM
- [x] Tests pass and the flow works end to end
- [ ] Human review

### Phase 2: The agent

#### Task 6a: LLM provider port and first adapter
**Description:** Neutral message and tool types, the OpenAI-compatible adapter configured for DeepSeek, a fake adapter and the contract tests.
**Acceptance criteria:**
- [x] Fake and OpenAI-compatible adapters pass the contract tests, including a tool-call round trip
- [x] Provider, model, base URL and key variable come from configuration
- [x] SDK errors surface as application errors
**Verification:** `uv run pytest tests/test_llm_contract.py`; one live call.
**Dependencies:** 2b, Checkpoint 0
**Files:** `application/ports.py`, `adapters/llm/openai_compatible.py`, `adapters/llm/fake.py`, `config.py`, `tests/test_llm_contract.py`
**Scope:** M

#### Task 6b: Chat about the portfolio
**Description:** Agent loop with read-only tools for portfolio, prices, indicators and fundamentals (P/E, analyst target), plus the consent notice.
**Acceptance criteria:**
- [x] Questions about holdings are answered from tool results; missing fundamentals are reported as missing
- [x] Tool payloads contain no quantities, cost or dollar values (tested)
- [x] Loop has a step limit, and provider errors show a message without crashing
**Verification:** `uv run pytest` with the fake adapter; ask "which position is worst?" in the app.
**Dependencies:** 5, 6a
**Files:** `application/advisor.py`, `application/tools.py`, `adapters/market/yahoo.py`, `bootstrap.py`, `tests/test_agent.py`
**Scope:** M

#### Task 7: Guarded recommendations with evidence
**Description:** Add `submit_recommendation` and validate it against the rules and the evidence returned in that turn.
**Acceptance criteria:**
- [x] Unknown IDs, and submissions with no evidence for the recommended ticker, are rejected; one retry, then fall back to the baseline
- [x] Less cautious actions and any change to a locked result are rejected
- [x] Each submission and rejection is logged to SQLite
**Verification:** `uv run pytest tests/test_guardrails.py`; ask the app to ignore the stop-loss and see it refuse.
**Dependencies:** 6b
**Files:** `domain/guardrails.py`, `application/tools.py`, `application/advisor.py`, `adapters/storage/sqlite.py`, `tests/test_guardrails.py`
**Scope:** M

#### Task 8: News and sentiment
**Description:** Fetch news, score each headline once with the configured model, cache it, and expose it as a tool with evidence IDs.
**Acceptance criteria:**
- [x] Each item stores source, URL, date, score and a one-line reason
- [x] Blank or invalid model JSON is retried, then marked unscored
- [x] A downgrade without news evidence is rejected; with no news, the baseline stands
**Verification:** `uv run pytest tests/test_news.py`; asking twice makes no new scoring calls.
**Dependencies:** 2, 7
**Files:** `adapters/news/yahoo.py`, `application/sentiment.py`, `application/tools.py`, `domain/guardrails.py`, `tests/test_news.py`
**Scope:** M

#### Task 8a: Second LLM provider
**Description:** Add the Anthropic adapter and run it against the Task 6a contract tests.
**Acceptance criteria:**
- [x] The Anthropic adapter passes the existing contract tests unchanged
- [x] Switching provider needs only environment changes, and the consent notice follows
- [x] No file in `domain` or `application` changes, or the port is fixed and the reason recorded
**Verification:** `uv run pytest tests/test_llm_contract.py`; one live chat on each real adapter.
**Dependencies:** 8
**Files:** `adapters/llm/anthropic.py`, `bootstrap.py`, `config.py`, `tests/test_llm_contract.py`
**Scope:** M

### Checkpoint 2: Core product
- [x] Both model adapters answer the same question under the same guardrails (unless 8a was cut)
- [x] A chat question produces a cited recommendation that respects the rules
- [x] Human review

### Phase 3: Show and prove it

#### Task 9: Evidence panel
**Description:** Recommendation cards in chat with expandable evidence and visible guardrail overrides.
**Acceptance criteria:**
- [x] Every cited ID resolves to its figures or headline link
- [x] Locked and overridden results are clearly marked
- [x] ~~A "not financial advice" notice is visible~~ (removed on request: the app is meant to advise)
**Verification:** Manual check on three holdings with different outcomes.
**Dependencies:** 8
**Files:** `app.py`, `adapters/storage/sqlite.py`
**Scope:** S

#### Task 10: Failure handling and demo data
**Description:** A frozen dataset for offline demos and clear partial-data messages.
**Acceptance criteria:**
- [x] With news or prices unavailable, the app says what is missing and keeps working
- [x] Demo mode needs no price or news network access and includes a stop-loss breach
**Verification:** `uv run pytest`; run the demo with the data hosts blocked.
**Dependencies:** 9
**Files:** `adapters/demo/`, `bootstrap.py`, `app.py` (demo data lives in the adapter; no seed script)
**Scope:** M

#### Task 11: Evaluation set
**Description:** Measure the claims made in the presentation.
**Acceptance criteria:**
- [x] About 20 scenarios, including stop-loss pressure, prompt injection in a headline and missing data, with zero guardrail violations in final output
- [x] Sentiment agreement on 50 hand-labelled headlines reported
- [x] Runs against whichever provider is configured and records it
- [x] Report counts rejected submissions and numbers in model prose that match no evidence
**Verification:** `uv run python evals/run.py` writes a report.
**Dependencies:** 8
**Files:** `evals/run.py`, `evals/scenarios.json`, `evals/headlines.csv`
**Scope:** M

#### Task 12: README and defense notes
**Description:** Setup, architecture, design patterns used (GenAI 21, 2, 11, 32 and the software patterns above), results and limits.
**Acceptance criteria:**
- [x] A fresh clone runs by following the README
- [x] Each pattern points to the code that implements it
**Verification:** Follow the README in a new clone.
**Dependencies:** 10, 11
**Files:** `README.md`
**Scope:** S

### Checkpoint 3: Complete
- [ ] All acceptance criteria met and demo rehearsed

### Phase 4: Extension (charts)

Idea: show what the rules see. The rule cards say "price below its 50-day average" or "weight above the maximum"; a chart lets the user check that at a glance. Charts are drawn only from stored data, so they are not new claims by the model, and nothing new goes to the model.

Decisions made:
- **Altair** (already installed with Streamlit) for both charts, so the allocation chart can draw the maximum-weight line. It is declared in `pyproject.toml` because the UI imports it directly. No other new dependency.
- **One price chart at a time**, picked with a selector, next to an allocation chart. Five charts at once would bury the table and cards.
- **Moving averages are computed in `domain/rules.py`** with the same function the rules use, so the chart cannot disagree with the rule card.
- The chart may show the average cost line. It is drawn locally and never sent to the model.
- Colors and labels follow the `dataviz` guidance (readable without color alone).

#### Task 13: Chart data
**Description:** A pure function for a moving-average series, a `PriceChart` type, and service methods that return what the charts need, so the UI only draws.
**Acceptance criteria:**
- [x] The last value of each moving-average series equals what the rules use (`sma`); points before the window fills are empty, not zero
- [x] `PortfolioService.chart(ticker)` returns dates, closes, both averages and the average cost, or nothing when there is no price
- [x] The allocation data sums to 100% and carries the maximum weight for the current risk profile
**Verification:** `uv run pytest tests/test_charts.py`
**Dependencies:** None
**Files:** `domain/rules.py`, `domain/models.py`, `application/portfolio.py`, `tests/test_charts.py`
**Scope:** S

#### Task 14: Two years of prices
**Description:** Only one year of bars is fetched, so the 200-day average exists for about 52 of the 252 charted days. Fetch two years and chart the last twelve months, so both lines span the chart. Demo data gets the same length.
**Acceptance criteria:**
- [x] For a real ticker the 200-day average is defined on every charted day
- [x] Rule results and their tests are unchanged
- [x] Prices already cached from the one-year fetch still load
**Verification:** `uv run pytest`; one live fetch, compare the last close with Yahoo.
**Dependencies:** None (do before 15 for the best result; 15 still works without it)
**Files:** `adapters/market/yahoo.py`, `adapters/demo/__init__.py`, `tests/test_market.py`
**Scope:** XS

#### Task 15: Charts in the Portfolio tab
**Description:** Under the table: an allocation bar chart (sorted, with the maximum weight marked and bars over it highlighted) and a price chart for the selected holding (close, 50-day, 200-day, average cost).
**Acceptance criteria:**
- [x] Both charts render in every demo scenario, with no holdings, and for a holding with no price (a message instead of an error)
- [x] The weights and prices drawn are the ones shown in the table and on the cards
- [x] The README mentions the charts
**Verification:** `uv run pytest tests/test_ui_smoke.py`; look at it in a browser in demo mode (INTC below both averages, AAPL above) and live.
**Dependencies:** 13 (14 recommended)
**Files:** `app.py`, `charts.py`, `pyproject.toml`, `tests/test_chart_specs.py`, `tests/test_ui_smoke.py`, `README.md`
**Scope:** S

### Checkpoint 4: Charts
- [x] Tests pass, lint clean
- [ ] Charts match the cards on three holdings with different outcomes
- [ ] Human review

Risks: a chart that disagrees with a rule card would undermine both, hence the shared function in Task 13. Altair upgrades could change the look; the chart code is one small function.

## Schedule
Rough estimates in working days:

| Phase | Tasks | Days |
|---|---|---|
| 0 | 1, 2 | 1 |
| 1 | 2a, 2b, 3, 4, 5 | 3.5 |
| 2 | 6a, 6b, 7, 8, 8a | 4.5 |
| 3 | 9, 10, 11, 12 | 3 |
| **Total** | | **12** |

This is about 2 days over the 10 available. Cut in the order given under "Schedule slips".

## SRS Items Left Out
Beyond the "Not Doing" list in the idea summary: support and resistance levels (2.3), quarterly balance sheets (2.2), daily executive summaries and push alerts (2.5), and encryption at rest (3.3 allows local storage instead).

## Parallelization
Mostly sequential for one person. Hand-labelling headlines (Task 11) and writing scenarios can happen any time after Task 2.

## Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Unreliable tool calls | High | Task 1 first; strict mode; fall back to a fixed tool sequence |
| Free text gives advice without `submit_recommendation` | High | Prompt rule, label prose as commentary, test in Task 11 |
| Valid citation, bad reasoning | Medium | State the limit openly; review samples by hand |
| Stock splits make stored entry prices wrong | Medium | Document it; user edits the lot |
| A real move over 25% hides a stop-loss | Medium | Card warns that the stop-loss may be breached |
| Provider differences leak through the port | Medium | Contract tests and a real second adapter (8a) |
| `yfinance` breaks | Medium | Cache and demo dataset |
| Schedule slips | Medium | Cut evidence panel polish and fundamentals first, then 8a (keep the port and fake adapter); never the validation |

## Open Questions
- Does the course require a specific framework or technique?
- Are the thresholds in the rules table acceptable?
- Should the UI be in English or Spanish? This plan assumes English.
