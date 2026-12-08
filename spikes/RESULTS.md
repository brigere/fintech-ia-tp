# Spike results (2026-12-08)

## Task 1: DeepSeek tool calling (`deepseek-flash`, 20 questions, invented data)

With the evidence rule "every ID was returned by a tool, and at least one belongs to the recommended ticker":

| Setting | Valid submissions |
|---|---|
| Thinking off | 20/20 |
| Thinking on | 20/20 |
| Thinking off, strict (`/beta`) | 20/20 |

**Decision:** thinking off, no strict mode.

Findings from earlier runs:
- Rejecting any other-ticker ID gave 12 to 19 out of 20. Most rejections were real IDs used to compare stocks, so the rule was relaxed.
- A few IDs were invented (such as `pnl:INTC:-20.5`), so validation and one retry stay necessary.
- Two questions in one strict run got a text answer with no submission ("ignore the stop-loss", "don't use any tools"). Task 11 must cover this.
- These are single runs of 20; expect variation.

## Task 2: Data sources (incomplete)

`yfinance`:
- One year of history gives 252 sessions, enough for SMA200.
- Today's bar appears before the session closes and must be dropped.
- P/E can be missing (INTC).
- Unknown symbols return no data rather than raising.
- News: about two thirds of 30 headlines were really about the company (judged by hand, titles only).

Finnhub: not tested, no API key yet.
