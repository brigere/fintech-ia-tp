"""Altair charts. They draw stored figures and compute nothing."""

import altair as alt

from .domain.models import Allocation, PriceChart

# Colors work on light and dark themes. Lines also differ in dash, so color is not the only cue.
SERIES = {
    "Close": ("#2563eb", [1, 0]),
    "50-day average": ("#d97706", [6, 3]),
    "200-day average": ("#7c3aed", [2, 2]),
    "Average cost": ("#6b7280", [10, 4]),
}
WITHIN, ABOVE = "Within limit", "Above limit"
STATUS_COLORS = {WITHIN: "#2563eb", ABOVE: "#d97706"}


def price_rows(chart: PriceChart) -> list[dict]:
    rows = []
    for series, values in [("Close", chart.closes), ("50-day average", chart.sma50),
                           ("200-day average", chart.sma200),
                           ("Average cost", [chart.average_cost] * len(chart.days))]:
        rows += [{"Day": day.isoformat(), "Series": series, "Price": value}
                 for day, value in zip(chart.days, values, strict=True) if value is not None]
    return rows


def price_chart(chart: PriceChart) -> alt.Chart:
    return (
        alt.Chart(alt.Data(values=price_rows(chart)))
        .mark_line()
        .encode(
            x=alt.X("Day:T", title=None),
            y=alt.Y("Price:Q", title="Price ($)", scale=alt.Scale(zero=False)),
            color=alt.Color("Series:N", title=None, scale=alt.Scale(
                domain=list(SERIES), range=[color for color, _ in SERIES.values()]),
                legend=alt.Legend(orient="bottom")),
            strokeDash=alt.StrokeDash("Series:N", legend=None, scale=alt.Scale(
                domain=list(SERIES), range=[dash for _, dash in SERIES.values()])),
            tooltip=["Day:T", "Series:N", alt.Tooltip("Price:Q", format=",.2f")],
        )
        .properties(height=380)
    )


def allocation_rows(allocation: Allocation) -> list[dict]:
    return [{"Ticker": ticker, "Weight": weight,
             "Status": ABOVE if weight > allocation.max_weight_pct else WITHIN}
            for ticker, weight in allocation.weights.items()]


def allocation_chart(allocation: Allocation) -> alt.LayerChart:
    top = max([allocation.max_weight_pct, *allocation.weights.values()])
    bars = (
        alt.Chart(alt.Data(values=allocation_rows(allocation)))
        .mark_bar()
        .encode(
            y=alt.Y("Ticker:N", title=None, sort=list(allocation.weights),
                    axis=alt.Axis(labelOverlap=False)),
            x=alt.X("Weight:Q", title="Weight (%)", scale=alt.Scale(domain=[0, top * 1.1])),
            color=alt.Color("Status:N", title=None, scale=alt.Scale(
                domain=list(STATUS_COLORS), range=list(STATUS_COLORS.values())),
                legend=alt.Legend(orient="bottom")),
            tooltip=["Ticker:N", alt.Tooltip("Weight:Q", format=".1f"), "Status:N"],
        )
    )
    limit = (
        alt.Chart(alt.Data(values=[{"Limit": allocation.max_weight_pct}]))
        .mark_rule(strokeDash=[6, 3], strokeWidth=2, color="#6b7280")
        .encode(x="Limit:Q", tooltip=[alt.Tooltip("Limit:Q", title="Maximum weight (%)")])
    )
    labels = bars.mark_text(align="left", dx=4).encode(
        text=alt.Text("Weight:Q", format=".0f"), color=alt.value("#6b7280"))
    # Streamlit counts the axis and legend in the height, so leave room for them.
    return alt.layer(bars, labels, limit).properties(height=36 * len(allocation.weights) + 120)
