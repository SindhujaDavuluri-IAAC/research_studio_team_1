"""investment.py (legacy step 08) takes its export price from costs.csv, not its own number (4 Dec 2026)."""
from step08_compare_investment.costs import load_costs
from step08_compare_investment.investment import CASES


def test_export_price_comes_from_costs_csv():
    r = load_costs()["grid_compensation_eur_per_kwh"]
    assert CASES["central"]["export_price"] == r["value"]
    assert CASES["low"]["export_price"] == r["low"]
    assert CASES["high"]["export_price"] == r["high"]
