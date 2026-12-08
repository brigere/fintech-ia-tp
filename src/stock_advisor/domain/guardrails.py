"""Checks on what the model proposes. Pure code, so no prompt can talk its way past it."""

from .models import Action

# Higher is more cautious. The two ways of selling part of a position rank the same.
CAUTION = {Action.BUY: 0, Action.HOLD: 1, Action.TAKE_PARTIAL_PROFITS: 2, Action.REDUCE: 2,
           Action.SELL: 3}


def news_step(baseline: Action, gaining: bool) -> Action | None:
    """The one change bad news allows. It never reaches Sell: only the stop-loss does."""
    if baseline == Action.BUY:
        return Action.HOLD
    if baseline == Action.HOLD:
        return Action.TAKE_PARTIAL_PROFITS if gaining else Action.REDUCE
    return None


def violations(
    ticker: str,
    action: Action,
    evidence_ids: list[str],
    baseline: Action,
    locked: bool,
    known: dict[str, str],  # evidence id -> ticker it is about
    negative_news: set[str],
    *,
    gaining: bool = False,
) -> list[str]:
    """Why a proposal must be rejected. An empty list means it passes."""
    problems = []
    unknown = [i for i in evidence_ids if i not in known]
    if unknown:
        problems.append(f"unknown evidence IDs: {', '.join(unknown)}")
    own = {i for i in evidence_ids if known.get(i) == ticker}
    # With unusable data there may be nothing to cite, and the result is locked anyway.
    if not own and baseline != Action.NO_RECOMMENDATION:
        problems.append(f"no evidence about {ticker}")
    if action == baseline:
        return problems
    step = news_step(baseline, gaining)
    if locked:
        problems.append(f"the result is locked at '{baseline}'")
    elif action not in CAUTION or CAUTION[action] < CAUTION[baseline]:
        problems.append(f"'{action}' is less cautious than the rule result '{baseline}'")
    elif action != step:
        allowed = f"can only become '{step}'" if step else "cannot change"
        problems.append(f"'{action}' is not allowed: '{baseline}' {allowed}")
    elif not own & negative_news:
        problems.append(f"changing '{baseline}' needs a negative headline about {ticker}")
    return problems
