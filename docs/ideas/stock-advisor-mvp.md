# Stock Advisor MVP

## Problem Statement
How might we help an individual investor decide what to do with their US stock portfolio, with advice they can verify, without watching charts and news all day?

## Context
CEIA course project, solo, 1-2 weeks. US stocks only. Advice is given in chat, on demand.

## Recommended Direction
One tool-calling agent on DeepSeek, wrapped in deterministic Python:

- **The agent talks.** It chooses which tools to call and explains the result.
- **Code decides the limits.** Rules compute a baseline action. The agent may keep it or make it more cautious, never less.
- **Every recommendation shows its evidence.** The agent cites evidence IDs, code rejects unknown ones, and the UI prints the figures from SQLite.

Success means the advice is grounded, obeys the stop-loss and survives API failures. It does not mean the advice makes money; two weeks cannot show that.

## Key Assumptions to Validate
- [ ] DeepSeek reliably calls tools and returns valid evidence IDs (20 scripted questions)
- [ ] Free news is relevant enough per ticker (read one week of news for 5 tickers)
- [ ] `yfinance` stays available (cache in SQLite, keep a frozen demo dataset)
- [ ] `deepseek-flash` sentiment roughly matches a human's (hand-label 50 headlines)
- [ ] Users open the evidence panel (watch one or two people)

## MVP Scope
In: portfolio entry, risk profile, daily prices, a few fundamentals (P/E, analyst target), P&L, news with sentiment, rules engine, chat agent, evidence panel, small evaluation set.

## Not Doing (and Why)
- Multi-agent frameworks (CrewAI, LangGraph) - fetching data does not need an agent
- MCP, FastAPI, vector database - nothing in the MVP needs them
- Notifications and scheduled briefings - chat on demand was chosen
- Order execution - the user keeps all authority over trades
- Backtesting - not feasible to do well in the time
- Multiple users and login - single local user
- Non-US markets and currencies - uneven data

## Open Questions
- Does the course require a specific framework or technique? This plan assumes not.
