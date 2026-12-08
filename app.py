"""Streamlit UI. Talks only to the backend object, so the mock can be swapped out."""

from datetime import date

import streamlit as st

from stock_advisor.mock_backend import SCENARIOS, MockBackend
from stock_advisor.models import Action, Profile, Recommendation, Risk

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

if "backend" not in st.session_state:
    st.session_state.backend = MockBackend()
    st.session_state.messages = []
backend: MockBackend = st.session_state.backend

with st.sidebar:
    st.header("Investor profile")
    risks = list(Risk)
    horizons = ["Short", "Medium", "Long"]
    backend.profile = Profile(
        risk=st.selectbox("Risk tolerance", risks, index=risks.index(backend.profile.risk)),
        horizon=st.selectbox("Horizon", horizons, index=horizons.index(backend.profile.horizon)),
        expected_return_pct=st.number_input(
            "Expected yearly return (%)", value=backend.profile.expected_return_pct, step=1.0
        ),
    )
    st.divider()
    st.header("Prototype controls")
    backend.scenario = st.radio("Simulate", SCENARIOS)
    if st.button("Reset demo"):
        st.session_state.clear()
        st.rerun()

st.title("Stock Advisor")
st.info("Prototype with a mocked back end: prices and news are invented. Not financial advice.")

portfolio_tab, chat_tab = st.tabs(["Portfolio", "Advisor chat"])

with portfolio_tab:
    positions = backend.positions()
    if positions:
        value = sum(p.value for p in positions)
        pnl = sum(p.pnl for p in positions)
        left, middle, right = st.columns(3)
        left.metric("Portfolio value", f"${value:,.2f}")
        middle.metric("Unrealized P&L", f"${pnl:,.2f}", f"{pnl / (value - pnl):+.1%}")
        right.metric("Prices as of", positions[0].price_date.isoformat())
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
                for p in positions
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
        for index, position in enumerate(positions):
            with columns[index % 2]:
                card(backend.recommendation(position))
    else:
        st.warning("No holdings yet. Add one below and save.")

    st.subheader("Edit holdings")
    st.caption("Add a row at the bottom, edit a cell, or select rows and delete. Then save.")
    rows = st.data_editor(
        [lot.model_dump() for lot in backend.lots]
        or [{"ticker": None, "quantity": None, "entry_price": None, "acquired": date.today()}],
        num_rows="dynamic",
        column_config={
            "ticker": st.column_config.TextColumn("Ticker"),
            "quantity": st.column_config.NumberColumn("Quantity", min_value=0.0),
            "entry_price": st.column_config.NumberColumn("Entry price", format="dollar"),
            "acquired": st.column_config.DateColumn("Acquired"),
        },
        key="editor",
    )
    if st.button("Save holdings", type="primary"):
        errors = backend.save_lots([r for r in rows if r.get("ticker")])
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
        history = st.container(height=520)
        clicked = None
        for column, suggestion in zip(st.columns(len(SUGGESTIONS)), SUGGESTIONS):
            if column.button(suggestion):
                clicked = suggestion
        question = st.chat_input("Ask about your portfolio") or clicked
        if question:
            st.session_state.messages.append(("user", question))
            st.session_state.messages.append(("assistant", backend.ask(question)))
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
