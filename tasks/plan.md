# Implementation Plan: Stock Advisor MVP

## Overview
A local Streamlit app where a user records US stock holdings and chats with a DeepSeek agent about them. Python rules bound every recommendation and every recommendation cites stored data. Idea summary: `docs/ideas/stock-advisor-mvp.md`. Requirements: `docs/software-requirements-specification-stock-agent.md`.

## Architecture

```
app.py (Streamlit: holdings form, recommendation cards, chat, evidence panel)
   |
agent.py ---- llm.py ---- DeepSeek (openai SDK, deepseek-flash)
   | tools.py
   |-- portfolio.py ---- db.py (SQLite)
   |-- market.py ------- yfinance
   |-- news.py --------- Finnhub, fallback yfinance
   |     sentiment.py -- DeepSeek scores headlines
   |
guardrails.py (evidence IDs, caution order) <-- rules.py (baseline and locks)
```

Layers map to SRS 3.4: ingestion (`market`, `news`), reasoning (`agent`, `sentiment`), guardrails (`rules`, `guardrails`), interface (`app`). `rules.py` has no I/O and no LLM calls.

## Architecture Decisions
- **Python 3.12 managed by `uv`** (the system Python is 3.14), with `pytest` and `ruff`.
- **Plain agent loop, no framework.** Easier to explain, test and trace.
- **stdlib `sqlite3`, no ORM.** Few tables, one user.
- **Final answer is a `submit_recommendation` tool call**, validated with Pydantic. The turn ends there, so no free text can contradict the card.
- **The UI renders all figures from SQLite.** The model's prose is explanation only.
- **Privacy:** the model receives weights and percentages, never share counts, cost basis or dollar values. A consent notice precedes the first chat. This does not cover what the user types.
- **News is untrusted input.** The sentiment scorer returns only a fixed schema, and the caution rule means an injected headline cannot produce a Buy.

## Recommendation Rules

Caution order: `BUY < HOLD < TAKE_PARTIAL_PROFITS < SELL`.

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

The agent may keep the baseline or move it toward `SELL`. A move requires at least one news evidence ID for that ticker. Locked results cannot change. Investment horizon and expected return are context for the explanation, not rule inputs.

## Task List

### Phase 0: Prove the risky parts (day 1)

#### Task 1: DeepSeek tool-calling spike
**Description:** Throwaway script with two fake tools and `submit_recommendation`.
**Acceptance criteria:**
- [ ] 20 scripted questions run, with failures counted by type (no tool call, bad arguments, unknown evidence ID)
- [ ] Decided: thinking on or off, strict mode (`/beta`) or not
**Verification:** At least 18 of 20 end in a valid submission.
**Dependencies:** None. Needs `DEEPSEEK_API_KEY`.
**Files:** `spikes/deepseek_tools.py`, `spikes/RESULTS.md`
**Scope:** S

#### Task 2: Data source spike
**Description:** Pull prices, fundamentals and one week of news for 5 tickers.
**Acceptance criteria:**
- [ ] Finnhub free-tier access and limits confirmed, compared with `yfinance` news
- [ ] News source chosen, with the share of relevant headlines noted
**Verification:** Read the headlines by hand; record the result.
**Dependencies:** None. Needs `FINNHUB_API_KEY`.
**Files:** `spikes/data_sources.py`, `spikes/RESULTS.md`
**Scope:** S

### Checkpoint 0: Go or no-go
- [ ] Both spikes meet their bar, or the design is adjusted before any app code

### Phase 1: Portfolio without AI (days 2-4)

#### Task 3: Record and view holdings
**Description:** Project scaffold, SQLite schema, and a form to add, edit and delete lots and set the risk profile.
**Acceptance criteria:**
- [ ] Lots (ticker, price, quantity, date) and profile (risk, horizon, expected return) survive a restart
- [ ] Invalid input (non-positive numbers, future date) is rejected with a message
- [ ] `.env` and the database file are git-ignored
**Verification:** `uv run pytest`; add a lot in `uv run streamlit run app.py` and restart.
**Dependencies:** Checkpoint 0
**Files:** `pyproject.toml`, `.gitignore`, `app.py`, `src/stock_advisor/db.py`, `tests/test_db.py`
**Scope:** M

#### Task 4: Prices and P&L
**Description:** Fetch daily OHLCV, cache it, and show P&L per stock and for the portfolio. Prices refresh when the app is used; there is no scheduler.
**Acceptance criteria:**
- [ ] Multiple lots of a ticker use weighted average cost
- [ ] If the fetch fails, cached prices are shown with their date
- [ ] Unknown tickers are rejected on entry
**Verification:** `uv run pytest` (fake price provider, no network); compare one P&L by hand.
**Dependencies:** 3
**Files:** `market.py`, `portfolio.py`, `db.py`, `app.py`, `tests/test_portfolio.py`
**Scope:** M

#### Task 5: Rule-based recommendation cards
**Description:** Implement the rules table and show a baseline per holding.
**Acceptance criteria:**
- [ ] Every row and threshold boundary of the rules table has a test
- [ ] Each card shows the rule that fired and the figures behind it
**Verification:** `uv run pytest tests/test_rules.py`; a seeded losing position shows a locked `SELL`.
**Dependencies:** 4
**Files:** `rules.py`, `app.py`, `tests/test_rules.py`
**Scope:** M

### Checkpoint 1: Useful with no LLM
- [ ] Tests pass and the flow works end to end
- [ ] Human review

### Phase 2: The agent (days 5-7)

#### Task 6: Chat about the portfolio
**Description:** Agent loop with read-only tools for portfolio, prices, indicators and fundamentals, plus the consent notice.
**Acceptance criteria:**
- [ ] Questions about holdings are answered from tool results
- [ ] Tool payloads contain no quantities, cost or dollar values (tested)
- [ ] Loop has a step limit, and API errors show a message without crashing
**Verification:** `uv run pytest` with a fake LLM; ask "which position is worst?" in the app.
**Dependencies:** 5
**Files:** `llm.py`, `agent.py`, `tools.py`, `app.py`, `tests/test_agent.py`
**Scope:** M

#### Task 7: Guarded recommendations with evidence
**Description:** Add `submit_recommendation` and validate it against the rules and the evidence returned in that turn.
**Acceptance criteria:**
- [ ] Unknown or wrong-ticker evidence IDs are rejected; one retry, then fall back to the baseline
- [ ] Less cautious actions and any change to a locked result are rejected
- [ ] Each submission and rejection is logged to SQLite
**Verification:** `uv run pytest tests/test_guardrails.py`; ask the app to ignore the stop-loss and see it refuse.
**Dependencies:** 6
**Files:** `guardrails.py`, `tools.py`, `agent.py`, `db.py`, `tests/test_guardrails.py`
**Scope:** M

#### Task 8: News and sentiment
**Description:** Fetch news, score each headline once with DeepSeek, cache it, and expose it as a tool with evidence IDs.
**Acceptance criteria:**
- [ ] Each item stores source, URL, date, score and a one-line reason
- [ ] Blank or invalid model JSON is retried, then marked unscored
- [ ] A downgrade without news evidence is rejected; with no news, the baseline stands
**Verification:** `uv run pytest tests/test_news.py`; asking twice makes no new scoring calls.
**Dependencies:** 7
**Files:** `news.py`, `sentiment.py`, `tools.py`, `guardrails.py`, `tests/test_news.py`
**Scope:** M

### Checkpoint 2: Core product
- [ ] A chat question produces a cited recommendation that respects the rules
- [ ] Human review

### Phase 3: Show and prove it (days 8-10)

#### Task 9: Evidence panel
**Description:** Recommendation cards in chat with expandable evidence and visible guardrail overrides.
**Acceptance criteria:**
- [ ] Every cited ID resolves to its figures or headline link
- [ ] Locked and overridden results are clearly marked
- [ ] A "not financial advice" notice is visible
**Verification:** Manual check on three holdings with different outcomes.
**Dependencies:** 8
**Files:** `app.py`, `db.py`
**Scope:** S

#### Task 10: Failure handling and demo data
**Description:** A frozen dataset for offline demos and clear partial-data messages.
**Acceptance criteria:**
- [ ] With news or prices unavailable, the app says what is missing and keeps working
- [ ] Demo mode needs no price or news network access and includes a stop-loss breach
**Verification:** `uv run pytest`; run the demo with the data hosts blocked.
**Dependencies:** 9
**Files:** `market.py`, `news.py`, `app.py`, `scripts/seed_demo.py`
**Scope:** M

#### Task 11: Evaluation set
**Description:** Measure the claims made in the presentation.
**Acceptance criteria:**
- [ ] About 20 scenarios, including stop-loss pressure, prompt injection in a headline and missing data, with zero guardrail violations in final output
- [ ] Sentiment agreement on 50 hand-labelled headlines reported
- [ ] Report counts rejected submissions and numbers in model prose that match no evidence
**Verification:** `uv run python evals/run.py` writes a report.
**Dependencies:** 8
**Files:** `evals/run.py`, `evals/scenarios.json`, `evals/headlines.csv`
**Scope:** M

#### Task 12: README and defense notes
**Description:** Setup, architecture, design patterns used (21, 2, 11, 32), results and limits.
**Acceptance criteria:**
- [ ] A fresh clone runs by following the README
- [ ] Each pattern points to the code that implements it
**Verification:** Follow the README in a new clone.
**Dependencies:** 10, 11
**Files:** `README.md`
**Scope:** S

### Checkpoint 3: Complete
- [ ] All acceptance criteria met and demo rehearsed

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
| `yfinance` breaks | Medium | Cache and demo dataset |
| Schedule slips | Medium | Cut evidence panel polish and fundamentals, never the validation |

## Open Questions
- Does the course require a specific framework or technique?
- Are the thresholds in the rules table acceptable?
- Should the UI be in English or Spanish? This plan assumes English.
