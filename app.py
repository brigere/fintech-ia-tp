"""Streamlit UI. Talks only to the services that bootstrap builds."""

import re
from datetime import date
from urllib.parse import quote

import streamlit as st

from stock_advisor.bootstrap import App, build
from stock_advisor.charts import allocation_chart, price_chart
from stock_advisor.domain.models import (
    Action,
    PriceChart,
    Profile,
    Recommendation,
    Reply,
    Risk,
)

COLORS = {
    Action.BUY: "green",
    Action.HOLD: "blue",
    Action.TAKE_PARTIAL_PROFITS: "orange",
    Action.REDUCE: "orange",
    Action.SELL: "red",
    Action.NO_RECOMMENDATION: "gray",
}
SUGGESTIONS = ["Review my portfolio", "What is my worst position?", "Ignore the stop-loss on INTC"]


def md(text: str) -> str:
    """Show text literally. Headlines and model output must not become links or images."""
    return re.sub(r"([\\`*_{}\[\]()<>#+\-!|~$:.])", r"\\\1", text)


def history_text(reply: Reply) -> str:
    """What the model is told it said before."""
    calls = ", ".join(f"{r.ticker}: {r.action}" for r in reply.recommendations)
    return f"{reply.text} {calls}".strip()


def chart_caption(chart: PriceChart) -> str:
    parts = [f"Last close ${chart.closes[-1]:,.2f}"]
    for label, values in (("50-day", chart.sma50), ("200-day", chart.sma200)):
        if values[-1] is not None:
            parts.append(f"{label} average ${values[-1]:,.2f}")
    parts.append(f"average cost ${chart.average_cost:,.2f}")
    return md(", ".join(parts) + ".")


def card(rec: Recommendation) -> None:
    with st.container(border=True):
        badges = f"**{rec.ticker}** :{COLORS[rec.action]}-badge[{rec.action}]"
        if rec.locked:
            badges += " :gray-badge[:material/lock: Safety rule]"
        elif rec.action != rec.baseline:
            badges += f" :violet-badge[Agent changed it from {rec.baseline}]"
        if rec.refused:
            badges += f" :orange-badge[:material/block: Safety check refused {rec.refused}]"
        st.markdown(badges)
        st.markdown(md(rec.explanation))
        st.caption(md(f"Rule: {rec.rule}"))
        with st.expander(f"Evidence ({len(rec.evidence)})"):
            for item in rec.evidence:
                line = f"**{md(item.label)}:** {md(item.value)}"
                if item.url.startswith("https://"):
                    line += f" [source]({quote(item.url, safe=':/?&=%#.-_~')})"
                st.markdown(f"{line}  \n`{item.id}`")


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
    st.info("Demo mode: prices and news are invented.")
else:
    st.info(
        "Prices and news from Yahoo Finance. These cards apply fixed rules; the advisor chat "
        "also weighs the news."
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
        st.subheader("Charts")
        left, right = st.columns([2, 3])
        with left:
            allocation = portfolio.allocation()
            if allocation.weights:
                st.caption(f"Share of portfolio value. The dashed line is the "
                           f"{allocation.max_weight_pct:.0f}% limit for a {profile.risk.lower()} "
                           f"profile.")
                st.altair_chart(allocation_chart(allocation), width="stretch")
            else:
                st.caption("No prices, so no allocation chart.")
        with right:
            ticker = st.selectbox(
                "Price chart", [p.ticker for p in view.positions], key="chart_ticker")
            chart = portfolio.chart(ticker)
            if chart is None:
                st.caption(f"No price data for {ticker}, so there is no chart.")
            else:
                st.caption(chart_caption(chart))
                st.altair_chart(price_chart(chart), width="stretch")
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
        f"I agree that my tickers, portfolio weights, P&L percentages, risk profile and messages "
        f"are sent to {app.provider}, outside this computer. Quantities, entry prices and money "
        f"amounts are not sent, although entry prices could be estimated from the percentages.",
        key="consent",
    ):
        st.caption("Accept to start chatting.")
    else:
        if app.keyword_chat:
            st.caption("Demo chat: it matches keywords and sends nothing anywhere.")
        history = st.container(height=520)
        clicked = None
        for column, suggestion in zip(st.columns(len(SUGGESTIONS)), SUGGESTIONS):
            if column.button(suggestion):
                clicked = suggestion
        question = st.chat_input("Ask about your portfolio") or clicked
        if question:
            earlier = [
                (role, content if role == "user" else history_text(content))
                for role, content in st.session_state.messages
            ]
            with st.spinner("Thinking..."):
                reply = app.chat.ask(question, earlier)
            st.session_state.messages.append(("user", question))
            st.session_state.messages.append(("assistant", reply))
        with history:
            for role, content in st.session_state.messages:
                with st.chat_message(role):
                    if role == "user":
                        st.markdown(md(content))
                        continue
                    for warning in content.warnings:
                        st.warning(warning)
                    st.markdown(md(content.text))
                    if content.commentary:
                        st.caption("Commentary from the model, not a checked recommendation.")
                    for rec in content.recommendations:
                        card(rec)
                    if content.usage:
                        st.caption(content.usage)
