from datetime import date

from stock_advisor.charts import allocation_chart, allocation_rows, price_chart, price_rows
from stock_advisor.domain.models import Allocation, PriceChart

CHART = PriceChart(
    ticker="KO", days=[date(2026, 12, d) for d in (1, 2, 3)], closes=[10.0, 11.0, 12.0],
    sma50=[None, None, 10.5], sma200=[None, None, None], average_cost=9.5)


def test_price_rows_are_the_stored_figures_and_leave_out_missing_averages():
    rows = price_rows(CHART)
    by_series = {s: [r["Price"] for r in rows if r["Series"] == s] for s in {r["Series"] for r in rows}}
    assert by_series == {
        "Close": [10.0, 11.0, 12.0], "50-day average": [10.5], "Average cost": [9.5, 9.5, 9.5]}
    assert {r["Day"] for r in rows if r["Series"] == "50-day average"} == {"2026-12-03"}


def test_allocation_rows_flag_weights_above_the_limit():
    rows = allocation_rows(Allocation(weights={"KO": 45.0, "AAPL": 30.0, "MSFT": 25.0},
                                      max_weight_pct=30))
    assert [(r["Ticker"], r["Status"]) for r in rows] == [
        ("KO", "Above limit"), ("AAPL", "Within limit"), ("MSFT", "Within limit")]


def test_charts_are_valid_specs():
    assert price_chart(CHART).to_dict()
    assert allocation_chart(Allocation(weights={"KO": 100.0}, max_weight_pct=30)).to_dict()
