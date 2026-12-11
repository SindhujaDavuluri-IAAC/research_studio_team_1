"""Step 08 roi.py: offline checks on a small made-up case (no files from earlier steps, no internet)."""
import csv
import json

import numpy as np
import pytest

from step06_prices_and_battery import battery_types as bt
from step06_prices_and_battery import dispatch
from step08_compare_investment import roi
from step08_compare_investment.costs import COSTS_CSV, STATUSES, load_costs, values

SUMMER = np.array([0, 0, 0, 0, 0, 1, 1, 1, 0, 0, 0, 0], bool)   # Jun, Jul, Aug


def _monthly(export, grid_eur):
    export = np.asarray(export, float)
    return {"export_kwh": export.tolist(), "export_spot_eur": (export * 0.05).tolist(),
            "host_grid_kwh": (np.asarray(grid_eur) / 0.15).tolist(), "host_grid_eur": list(map(float, grid_eur))}


def _case():
    """10 kWp host: lots of surplus in summer, when (like a school in August) it buys little from the grid."""
    grid_eur = np.where(SUMMER, 5.0, 80.0)
    a = {"battery_kwh": 0.0, "cycles_per_year": 0.0, "host_saving_eur": 1000.0, "guest_sales_eur": 0.0,
         "monthly": _monthly(np.where(SUMMER, 900.0, 300.0), grid_eur)}
    c_rows = [a,
              {"battery_kwh": 10.0, "cycles_per_year": 250.0, "host_saving_eur": 1150.0, "guest_sales_eur": 0.0,
               "monthly": _monthly(np.where(SUMMER, 780.0, 180.0), grid_eur * 0.8)},
              {"battery_kwh": 20.0, "cycles_per_year": 200.0, "host_saving_eur": 1250.0, "guest_sales_eur": 0.0,
               "monthly": _monthly(np.where(SUMMER, 700.0, 100.0), grid_eur * 0.7)}]
    b = {"battery_kwh": 0.0, "cycles_per_year": 0.0, "host_saving_eur": 1000.0, "guest_sales_eur": 700.0,
         "monthly": _monthly(np.where(SUMMER, 300.0, 50.0), grid_eur)}
    guests = [{"id": "office_1", "use_type": "office", "distance_m": 60.0, "count": 1},
              {"id": "homes_3", "use_type": "home", "distance_m": 0.0, "count": 3}]
    return {"kwp": 10.0, "price_year": "typical", "battery_type": "lfp", "A": a, "C_rows": c_rows, "B": b,
            "BC_rows": [], "guests": guests, "guest_discount": 0.10, "host_generation_kwh": 14000,
            "host_self_consumed_kwh": 7000, "host_surplus_kwh": 7000}


@pytest.fixture
def costs():
    return load_costs()


def test_costs_csv_every_number_has_a_source_or_is_an_assumption():
    with open(COSTS_CSV, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0]) == ["key", "value", "unit", "low", "high", "source", "status"]
    for r in rows:
        assert r["status"] in STATUSES, r["key"]
        assert float(r["value"]) == float(r["value"])                 # a number
        if r["status"] == "sourced":
            assert r["source"].strip(), f"{r['key']} says sourced but names no source"
        if r["low"] and r["high"]:
            assert float(r["low"]) <= float(r["value"]) <= float(r["high"]), r["key"]


def test_battery_price_comes_from_costs_csv(costs):
    assert bt.LFP_CAPEX_EUR_PER_KWH == costs["battery_installed_eur_per_kwh"]["value"]
    assert bt.get("lfp")["capex_eur_per_kwh"] == bt.LFP_CAPEX_EUR_PER_KWH


def test_cap_never_pays_more_than_the_months_grid_energy(costs):
    c = values(costs)
    m = _case()["A"]["monthly"]
    g = roi.grid_income(m, 10.0, c)
    assert all(p <= cap + 1e-9 for p, cap in zip(g["by_month_eur"], m["host_grid_eur"]))
    raw = np.array(m["export_kwh"]) * c["grid_compensation_eur_per_kwh"]
    assert g["income_eur"] + g["lost_to_cap_eur"] == pytest.approx(raw.sum())
    assert g["lost_to_cap_eur"] > 0                     # summer: lots of export, small bill
    big = roi.grid_income(m, 150.0, c)                  # over 100 kW: market price, no cap
    assert big["lost_to_cap_eur"] == 0 and big["income_eur"] == pytest.approx(sum(m["export_spot_eur"]))


def test_npv_with_no_discounting_is_the_plain_sum(costs):
    c = {**values(costs), "discount_rate": 0.0}
    o = roi.build_option("A", _case()["A"], 10.0, c)
    assert o["npv_eur"] == pytest.approx(sum(o["cash_in"]) - sum(o["cash_out"]) - o["capex_eur"])
    assert o["roi_lifetime"] == pytest.approx(o["npv_eur"] / o["capex_eur"])
    assert len(o["cumulative_cash"]) == int(c["analysis_years"]) + 1


def test_option_a_has_no_extra_capex(costs):
    c = values(costs)
    o = roi.evaluate(_case(), c, "legal", 0.0)
    assert o["A"]["capex_parts"]["option_eur"] == 0
    assert o["A"]["capex_eur"] == pytest.approx(10.0 * c["panel_capex_eur_per_kwp"])
    assert o["B"]["capex_eur"] > o["A"]["capex_eur"] and o["C"]["capex_eur"] > o["A"]["capex_eur"]


def test_inverter_and_battery_replacements(costs):
    c = values(costs)
    b = roi.battery_terms(10.0, 250.0, 590.0, c)          # 2,400 cycles / 250 a year = 9.6 years -> every 9 years
    assert b["life_years"] == pytest.approx(9.6)
    assert [y for y, _ in b["replacements"]] == [9, 18]
    o = roi.build_option("A", _case()["A"], 10.0, c)
    inv_year = int(c["inverter_replacement_year"])
    assert o["cash_out"][inv_year - 1] - o["cash_out"][0] == pytest.approx(10.0 * c["inverter_replacement_eur_per_kwp"])


def test_battery_break_even_price_makes_c_equal_a(costs):
    c = values(costs)
    case = _case()
    be = roi.battery_break_even(case, c)
    assert be is not None and 0 < be < roi.BATTERY_PRICE_MAX
    at = roi.evaluate(case, {**c, "battery_installed_eur_per_kwh": be}, "legal", 0.0)
    assert at["C"]["npv_eur"] == pytest.approx(at["A"]["npv_eur"], abs=0.5)


def test_max_cable_times_cost_per_metre_is_the_npv_gap(costs):
    c = values(costs)
    case = _case()
    m = roi.max_cable_m(case, c)
    o = roi.evaluate(case, c, "wired", 0.0)
    per_m = c["cable_buried_eur_per_m"] + c["trench_and_repave_eur_per_m"]
    assert m * per_m == pytest.approx(o["B"]["npv_eur"] - o["A"]["npv_eur"])
    at_limit = roi.evaluate(case, c, "wired", m)          # with exactly that much cable, B ties with A
    assert at_limit["B"]["npv_eur"] == pytest.approx(o["A"]["npv_eur"])


def test_wired_kits_per_building_legal_fee_per_member(costs):
    c = values(costs)
    guests = _case()["guests"]                            # 1 office building + 1 block of 3 homes
    w = roi.connection_terms("wired", guests, c, 100.0)
    # one kit per guest BUILDING: the block of homes is one building, one kit
    assert w["parts"]["guest_buildings"] == 2
    assert w["capex_eur"] == pytest.approx(100 * (c["cable_buried_eur_per_m"] + c["trench_and_repave_eur_per_m"])
                                           + 2 * c["guest_connection_kit_eur"])
    homes_30 = [{"id": "homes_30", "use_type": "home", "distance_m": 0.0, "count": 30}]
    assert roi.connection_terms("wired", homes_30, c, 0.0)["capex_eur"] == pytest.approx(c["guest_connection_kit_eur"])
    # the legal manager fee stays per member (supply point): host + 1 office + 3 homes = 5
    lg = roi.connection_terms("legal", guests, c, 100.0)
    assert lg["capex_eur"] == c["legal_net_meter_eur"]
    assert lg["yearly_eur"] == pytest.approx(5 * c["legal_manager_eur_per_member_yr"])
    assert roi.connection_terms("legal", homes_30, c, 0.0)["parts"]["members"] == 31


def test_reference_row_cep9_terms_is_never_recommended(costs):
    c = values(costs)
    gen = np.r_[np.zeros(6), np.full(6, 20.0), np.zeros(12)]
    demand = np.full(24, 3.0)
    months = np.full(24, 6)
    pvpc, spot = np.full(24, 0.15), np.full(24, 0.05)
    money = roi.reference_money(gen, demand, 0.30, months, pvpc, spot)
    # host gets 0.30 x 20 = 6 kWh in each sunny hour, uses 3, sends 3 to the grid
    assert money["host_saving_eur"] == pytest.approx(6 * 3 * 0.15)
    assert sum(money["monthly"]["export_kwh"]) == pytest.approx(6 * 3)
    assert money["guest_sales_eur"] == 0
    case = {**_case(), "REF": {**_case()["A"], "host_saving_eur": 99999.0},       # make REF the best on purpose
            "REF_terms": {"host_share": 0.3, "shares": {}, "guest_price_share_of_grid": 0.0,
                          "members": [{"id": "homes_3", "count": 3}]}}
    opts = roi.evaluate(case, c, "wired", 0.0)
    assert "REF" in opts and opts["REF"]["npv_eur"] > max(v["npv_eur"] for k, v in opts.items() if k != "REF")
    assert roi.recommended(opts) != "REF"
    assert opts["REF"]["connection"] == "legal"                                   # CEP9 terms use the legal route
    assert opts["REF"]["capex_parts"]["option_eur"] == c["legal_net_meter_eur"]


def test_discounted_payback_is_none_when_npv_is_negative(costs):
    c = {**values(costs), "panel_capex_eur_per_kwp": 10000.0}
    o = roi.build_option("A", _case()["A"], 10.0, c)
    assert o["npv_eur"] < 0 and o["discounted_payback_y"] is None
    ok = roi.build_option("A", _case()["A"], 10.0, values(costs))
    assert ok["npv_eur"] > 0 and ok["discounted_payback_y"] is not None
    assert ok["cumulative_cash"][ok["discounted_payback_y"]] >= 0
    assert ok["cumulative_cash"][ok["discounted_payback_y"] - 1] < 0
    assert ok["discounted_payback_y"] - 1 < ok["discounted_payback_years"] <= ok["discounted_payback_y"]


def test_npv_zero_or_below_does_not_pay_back(costs):
    """4 Dec 2026: NPV <= 0 -> no discounted payback (website: "Doesn't pay back in 25 years")."""
    rows = [{"year": 0, "cash_in": 0, "cash_out": 100, "net": -100, "cumulative_discounted": -100.0},
            {"year": 1, "cash_in": 60, "cash_out": 0, "net": 60, "cumulative_discounted": -50.0},
            {"year": 2, "cash_in": 55, "cash_out": 0, "net": 55, "cumulative_discounted": 0.0}]
    m = roi.metrics(rows, 100.0)
    assert m["npv_eur"] == 0 and m["discounted_payback_y"] is None and m["discounted_payback_years"] is None
    loss = roi.build_option("A", _case()["A"], 10.0, {**values(costs), "panel_capex_eur_per_kwp": 10000.0})
    assert loss["npv_eur"] < 0 and loss["discounted_payback_years"] is None
    rows[2]["cumulative_discounted"] = 50.0
    assert roi.metrics(rows, 100.0)["discounted_payback_years"] == 1.5      # half way through year 2


def test_run_writes_summary_cashflows_and_chart(costs, tmp_path):
    s = roi.run(_case(), costs, "legal")
    assert s["recommended"] in s["options"] and s["recommendation"].startswith(("Recommended", "Least bad"))
    assert len(s["most_sensitive"]) == 3
    assert all(r["low"] is not None and r["high"] is not None for r in s["sensitivity"])
    roi.write_outputs(s, tmp_path)
    saved = json.loads((tmp_path / "roi_summary.json").read_text(encoding="utf-8"))
    assert set(saved["options"]) == {"A", "B", "C"}
    with open(tmp_path / "roi_cashflows.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 3 * (int(values(costs)["analysis_years"]) + 1)
    assert (tmp_path / "roi_line.png").stat().st_size > 0

    from step09_publish_report.export_site_data import roi_block
    block = roi_block(saved)
    a = block["options"]["A"]
    assert len(a["cash_in"]) == len(a["cash_out"]) == int(values(costs)["analysis_years"])
    assert block["costs"]["battery_installed_eur_per_kwh"]["status"] == "sourced"


def test_dispatch_monthly_figures_add_up():
    gen = np.tile(np.r_[np.zeros(8), np.full(8, 50.0), np.zeros(8)], 2)
    demand = np.vstack([np.full(48, 10.0), np.full(48, 5.0)])
    price, spot = np.full(48, 0.15), np.full(48, 0.05)
    months = np.r_[np.full(24, 6), np.full(24, 7)]
    b = {**bt.get("lfp"), "kwh": 10.0}
    f = dispatch.simulate_year(gen, demand, price, spot, b)
    a = dispatch.account(f, gen, demand, price, spot, 0.10, ["host", "g"], b, months)
    m = a["monthly"]
    assert sum(m["export_kwh"]) == pytest.approx(a["exported_kwh"], abs=1)
    host_bought = a["per_building"]["host"]["use_kwh"] - a["per_building"]["host"]["from_roof_kwh"]
    assert sum(m["host_grid_kwh"]) == pytest.approx(host_bought, abs=1)
    assert m["export_kwh"][0] == 0 and m["host_grid_eur"][5] > 0


def test_battery_with_no_surplus_is_not_useful_not_a_loss(costs):
    """A host that uses every kWh: option C is left out and marked 'not useful: no surplus to store' (3 Dec 2026)."""
    case = {**_case(), "host_surplus_kwh": 0, "B": None, "guests": []}
    s = roi.run(case, costs, "legal")
    assert "C" not in s["options"] and s["not_useful"] == {"C": "not useful: no surplus to store"}
    assert s["break_even"]["battery_eur_per_kwh"] is None and "no surplus to store" in s["recommendation"]
    from step09_publish_report.export_site_data import roi_block
    assert roi_block(s)["not_useful"]["C"].startswith("not useful")
    assert roi.run(_case(), costs, "legal")["not_useful"] == {}      # with surplus, C is still worked out

def test_sell_to_grid_price_is_0_05_with_0_03_to_0_07_and_the_caps_unchanged():
    """4 Dec 2026 (Breno): retailer surplus prices 2026, sourced; monthly cap and 100 kW market rule unchanged."""
    r = load_costs()["grid_compensation_eur_per_kwh"]
    assert (r["value"], r["low"], r["high"], r["status"]) == (0.05, 0.03, 0.07, "sourced")
    assert "alianzaenergetica.com" in r["source"] and "Pexapark" in r["source"]
    assert values(load_costs())["simplified_compensation_max_kw"] == 100


@pytest.mark.parametrize("guests, legal, text", [
    ([{"id": "office_1", "count": 1}], "legal", "share with 1 neighbour through the legal route"),
    ([{"id": "office_1", "count": 1}, {"id": "office_2", "count": 1}], "legal", "share with 2 neighbours through the legal route"),
    ([{"id": "homes_12", "count": 12}], "wired", "share with 1 neighbouring building (12 guests) with a cable to each"),
    ([{"id": "office_1", "count": 1}, {"id": "homes_3", "count": 3}], "legal",
     "share with 2 neighbouring buildings (4 guests) through the legal route"),
])
def test_describe_says_neighbour_for_one_and_neighbours_for_two(guests, legal, text):
    """8 Dec 2026: "1 neighbour" / "2 neighbours" and "1 neighbouring building (N guests)", not "1 neighbours"."""
    assert roi.describe("B", {"connection": legal}, {"guests": guests}) == text
    assert roi.describe("B+C", {"connection": legal, "battery_kwh": 10}, {"guests": guests}).startswith(text)


def test_partner_subset_without_the_published_guests_still_shares(costs):
    """11 Dec 2026, the website's "share not worked out": the published community is the office only, so switching the
    office off and another top partner on used to leave no guest, and with it no option B."""
    other = {"id": "school_2", "use_type": "education", "distance_m": 40.0, "count": 1}
    case = _case()
    office = case["guests"][0]
    inputs = {**case, "guests": [office], "subset_guests": [office, other], "partner_subsets": {
        "": {"members": [], "B": case["B"]}, "school_2": {"members": ["school_2"], "B": case["B"]},
        "office_1": {"members": ["office_1"], "B": case["B"]},
        "office_1|school_2": {"members": ["office_1", "school_2"], "B": case["B"]}}}
    subs = roi.run(inputs, costs, "legal")["subsets"]
    assert "B" in subs["school_2"]["options"] and "B" in subs["office_1|school_2"]["options"]
    assert {k: v["guests"] for k, v in subs.items()} == {"": 0, "school_2": 1, "office_1": 1, "office_1|school_2": 2}
    assert "B" not in subs[""]["options"]                          # nobody left: host only
    # the published result is the same with or without the other partner's row
    plain = roi.run({k: v for k, v in inputs.items() if k != "subset_guests"}, costs, "legal")
    assert "B" not in plain["subsets"]["school_2"]["options"]      # the old result
    full = roi.run(inputs, costs, "legal")
    assert full["options"] == plain["options"] and full["guests"] == plain["guests"] == [office]
