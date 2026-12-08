"""Streamlit UI. Talks only to the services that bootstrap builds."""

from datetime import date

import streamlit as st

from stock_advisor.bootstrap import App, build
from stock_advisor.domain.models import Action, Profile, Recommendation, Risk

COLORS = {
    Action.BUY: "green",
    Action.HOLD: "blue",
    Action.TAKE_PARTIAL_PROFITS: "orange",
    Action.SELL: "red",
    Action.NO_RECOMMENDATION: "gray",
}
SUGGESTIONS = ["Review my portfolio", "What is my worst position?", "Ignore the stop-loss on INTC"]


def md(text: str) -> str:
    """Stop Streamlit from reading dollar amounts as LaTeX."""
    return text.replace("$", "\\$")


def card(rec: Recommendation) -> None:
    with st.container(border=True):
        badges = f"**{rec.ticker}** :{COLORS[rec.action]}-badge[{rec.action}]"
        if rec.locked:
            badges += " :gray-badge[:material/lock: Safety rule]"
        elif rec.action != rec.baseline:
            badges += f" :violet-badge[Agent changed it from {rec.baseline}]"
        st.markdown(badges)
        st.markdown(md(rec.explanation))
        st.caption(md(f"Rule: {rec.rule}"))
        with st.expander(f"Evidence ({len(rec.evidence)})"):
            for item in rec.evidence:
                st.markdown(md(f"**{item.label}:** {item.value}  \n`{item.id}`"))


st.set_page_config(page_title="Stock Advisor", page_icon=":material/monitoring:", layout="wide")

if "app" not in st.session_state:
    st.session_state.app = build()
    st.session_state.messages = []
app: App = st.session_state.app
portfolio = app.portfolio

with st.sidebar:
    st.header("Investor profile")
    risks = list(Risk)
    horizons = ["Short", "Medium", "Long"]
    saved = portfolio.profile()
    profile = Profile(
        risk=st.selectbox("Risk tolerance", risks, index=risks.index(saved.risk)),
        horizon=st.selectbox("Horizon", horizons, index=horizons.index(saved.horizon)),
        expected_return_pct=st.number_input(
            "Expected yearly return (%)", value=saved.expected_return_pct, step=1.0
        ),
    )
    if profile != saved:
        portfolio.save_profile(profile)
    if app.demo:
        st.divider()
        st.header("Demo controls")
        app.demo.scenario = st.radio("Simulate", app.demo.scenarios)
        if st.button("Reset demo"):
            st.session_state.clear()
            st.rerun()

st.title("Stock Advisor")
if app.demo:
    st.info("Demo mode: prices and news are invented. Not financial advice.")
else:
    st.info(
        "Prices from Yahoo Finance. Recommendations come from rules only; news and the AI "
        "advisor are not connected yet. Not financial advice."
    )

portfolio_tab, chat_tab = st.tabs(["Portfolio", "Advisor chat"])

with portfolio_tab:
    view = portfolio.view()
    for warning in view.warnings:
        st.warning(warning)
    if view.positions:
        priced = [p for p in view.positions if p.value is not None]
        if priced:
            value = sum(p.value for p in priced)
            pnl = sum(p.pnl for p in priced)
            left, middle, right = st.columns(3)
            left.metric("Portfolio value", f"${value:,.2f}")
            middle.metric("Unrealized P&L", f"${pnl:,.2f}", f"{pnl / (value - pnl):+.1%}")
            right.metric("Prices as of", min(p.price_date for p in priced).isoformat())
        st.dataframe(
            [
                {
                    "Ticker": p.ticker,
                    "Quantity": p.quantity,
                    "Avg cost": p.average_cost,
                    "Price": p.price,
                    "Value": p.value,
                    "P&L": p.pnl,
                    "P&L %": p.pnl_pct,
                    "Weight %": p.weight_pct,
                }
                for p in view.positions
            ],
            hide_index=True,
            column_config={
                **{c: st.column_config.NumberColumn(format="dollar")
                   for c in ["Avg cost", "Price", "Value", "P&L"]},
                "P&L %": st.column_config.NumberColumn(format="%+.1f%%"),
                "Weight %": st.column_config.NumberColumn(format="%.0f%%"),
            },
        )
        st.subheader("Recommendations")
        columns = st.columns(2)
        for index, recommendation in enumerate(portfolio.recommendations()):
            with columns[index % 2]:
                card(recommendation)
    else:
        st.warning("No holdings yet. Add one below and save.")

    st.subheader("Edit holdings")
    st.caption("Add a row at the bottom, edit a cell, or select rows and delete. Then save.")
    rows = st.data_editor(
        [lot.model_dump() for lot in portfolio.lots()]
        or [{"ticker": None, "quantity": None, "entry_price": None, "acquired": date.today()}],
        num_rows="dynamic",
        column_config={
            "ticker": st.column_config.TextColumn("Ticker"),
            "quantity": st.column_config.NumberColumn("Quantity", min_value=0.0),
            "entry_price": st.column_config.NumberColumn("Entry price", format="dollar"),
            "acquired": st.column_config.DateColumn("Acquired", default=date.today()),
        },
        key="editor",
    )
    if st.button("Save holdings", type="primary"):
        # Skip only untouched rows, so a half-filled one is reported instead of dropped.
        filled = ["ticker", "quantity", "entry_price"]
        errors = portfolio.save_lots([r for r in rows if any(r.get(f) for f in filled)])
        if errors:
            for error in errors:
                st.error(error)
        else:
            del st.session_state["editor"]
            st.rerun()

with chat_tab:
    if not st.checkbox(
        "I agree that my tickers, portfolio weights, P&L percentages and messages are sent to "
        "DeepSeek (an external AI provider). Quantities and dollar amounts are not sent.",
        key="consent",
    ):
        st.caption("Accept to start chatting.")
    else:
        if not app.demo:
            st.caption("Placeholder chat: it matches keywords and sends nothing to any provider yet.")
        history = st.container(height=520)
        clicked = None
        for column, suggestion in zip(st.columns(len(SUGGESTIONS)), SUGGESTIONS):
            if column.button(suggestion):
                clicked = suggestion
        question = st.chat_input("Ask about your portfolio") or clicked
        if question:
            st.session_state.messages.append(("user", question))
            st.session_state.messages.append(("assistant", app.chat.ask(question)))
        with history:
            for role, content in st.session_state.messages:
                with st.chat_message(role):
                    if role == "user":
                        st.markdown(md(content))
                        continue
                    for warning in content.warnings:
                        st.warning(warning)
                    st.markdown(md(content.text))
                    for rec in content.recommendations:
                        card(rec)
