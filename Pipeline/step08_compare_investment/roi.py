"""Step 08: the roof owner's return over 25 years, for three ways of using the surplus.

    python -m step08_compare_investment.roi --host-dir data\\host\\cep9 --battery-dir data\\battery\\cep9 ^
        --match-dir data\\neighbours\\cep9 --sharing-dir data\\sharing\\cep9_fixed --agreed-dir data\\agreed\\cep9 ^
        --prices-dir data\\prices --kwp 58.32 --connection legal --out data\\roi\\cep9_legal
    no manager fee by default (costs.csv 0, 4 Dec 2026: an owner may charge members a fee; the tool doesn't assume
    one); --manager-fee-eur-per-member sets one
    wired: --sharing-dir data\\sharing\\cep9 (the battery agent) --connection wired

The owner pays for the panels and keeps them. The host uses what it can (the same in every option).
The options differ only in what happens to the SURPLUS, the solar the host doesn't use itself:

  A    sell it to the grid
  B    share it with a community of neighbours: guests pay (1 - discount) x PVPC of each hour
       (default discount 10%); what they don't take goes to the grid as in A.
       legal route: FIXED shares every hour (step 07 fixed_shares.py); only the host's unused
       share earns the owner grid compensation. wired route: the battery agent splits each hour.
  C    a battery at the host, charged only from the panels; what is left goes to the grid as in A
  B+C  both: neighbours and a battery. Wired route only: there is no B+C with fixed shares
       (team decision, 2 Dec 2026).
  REF  "CEP9 real terms", for reference only (never recommended): fixed shares agreed in advance
       (step 07 agreed_shares.py, e.g. host 0.30), the power given to the members for free. The owner
       gets only the host's own share x PVPC, plus compensation for the part of that share the host
       doesn't use. Legal-route costs apply.

All options use the same panels. Nothing is simulated here: the kWh and EUR come from the files
the earlier steps wrote.
  A    step 04 host_table.csv: self-consumed and surplus kWh per hour, priced with step 06's PVPC
  B    in --sharing-dir: step 07 fixed_share_summary.json if it is there (fixed shares), otherwise
       battery_agent_summary.json, "without_battery" (guests, no battery). The legal route accepts only
       fixed shares: sourced ("verified_fixed_coefficients") or from a stated default rule such as
       A160's host-first rule ("assumed_fixed_coefficients", an ASSUMPTION).
  C    step 06 battery_sizing.json, one row per battery size
  B+C  step 07 battery_agent_summary.json, "sizing_with_guests" (guests, one row per battery size)
  REF  step 07 agreed_shares_summary.json (in --agreed-dir): the host's share and the members;
       the host's hourly kWh are worked out from host_table.csv x that share
  guests and distances: step 07 shortlist.csv (in --match-dir)

MONEY IN, YEAR 1
  own use        = kWh the host gets from the roof x PVPC of that hour (C and B+C: includes the battery)
  guest sales    = what the guests pay (B and B+C only)
  grid income    = up to 100 kW (simplified compensation): each month,
                     min(exported kWh x grid_compensation_eur_per_kwh, EUR of grid energy the host still bought)
                   The rest is lost: no cash, and it can't be taken off taxes or grid fees.
                   Over 100 kW: exported kWh x OMIE price of each hour, no cap.

CASH FLOW, YEAR t = 1 .. analysis_years
  cash_in_t  = money in, year 1 x (1 - degradation)^(t-1) x (1 + escalation)^(t-1)
  cash_out_t = panel upkeep + the option's yearly costs + replacements due that year
  year 0     = -(panel capex + the option's capex)

METRICS
  NPV                  = sum over t of (cash_in_t - cash_out_t) / (1 + r)^t - capex
  ROI over the life    = (sum cash_in - sum cash_out - capex) / capex      (NOT discounted)
  simple payback       = capex / (year-1 cash_in - year-1 cash_out)   (not discounted; kept for old readers)
  discounted payback   = first year from which the discounted running total stays at or above 0, at the NPV's
                         discount rate (None if the NPV is 0 or below: "Doesn't pay back in 25 years")
                         discounted_payback_y = that whole year; discounted_payback_years = the same, to 0.1 year
                         (straight line inside the year it turns positive). The website shows this one (4 Dec 2026)

Every cost comes from step08_compare_investment/costs.csv (value, low, high, source, status).
The choices made in this file (all ASSUMPTIONS, also listed in the README):
  - ROUTE_FACTOR 1.3: a cable is 1.3 x the straight-line distance (streets aren't straight)
  - wired: one connection kit per guest BUILDING (30 homes in one block = 1 kit).
  - legal: the manager fee is per member (supply point): a "home" candidate with N dwellings is N
    members, any other building 1; members = host + guests.
  - REF: the members' unused shares are compensated on their own bills, not the owner's.
  - the cap compares the compensation with the host's grid kWh x the WHOLE PVPC price. The real
    rule caps it at the energy part of the bill only, so our cap is a bit generous.
  - the cap is applied to the host's bill only (with guests too).
  - the legal route uses fixed shares (step 07 fixed_shares.py), the wired route the battery
    agent's hourly split; so their kWh differ as well as their costs (since 2 Dec 2026; before,
    both used the battery agent's kWh).
  - legal route: a guest's unused share is compensated on that guest's own bill, not the owner's.
  - a battery is replaced every floor(life) years at today's price; nothing is left over at the end
    of the analysis (no residual value), and no replacement is bought in the last year.
  - upkeep and other costs don't rise with prices; only money in is escalated.

Outputs in --out: roi_summary.json, roi_cashflows.csv, roi_line.png.
"""
import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

from step04_read_host_demand.host_table import read_host_table
from step05_forecast_demand.baseline_profiles import local_hours
from step06_prices_and_battery import battery_types as bt
from step06_prices_and_battery.prices import (RETAIL_MARGIN_3_0TD, check_clock, periods_3_0td, power_term_3_0td,
                                              price_3_0td, read_solar_year_prices, tax_factor)
from step08_compare_investment.costs import COSTS_CSV, load_costs, values
from step02_pv_capacity.roof_source import roof_source_of_host

ROUTE_FACTOR = 1.3          # ASSUMPTION: cable route length / straight-line distance
OPTIONS = ("A", "B", "C", "B+C", "REF")
REFERENCE = ("REF",)        # shown next to the options, never recommended
BATTERY_PRICE_MAX = 5000.0  # EUR/kWh: the break-even search looks between 0 and this
FIXED_SUMMARY = "fixed_share_summary.json"     # step 07 fixed_shares.py; read before the battery agent's file
PARTNER_SUBSETS = "partner_subsets.json"       # step 07 fixed_shares.py --partner-subsets
SUBSET_KEYS = ("capex_eur", "npv_eur", "roi_lifetime", "simple_payback_y", "discounted_payback_y",
               "discounted_payback_years", "battery_kwh", "year1")


# ---------------------------------------------------------------- inputs from earlier steps
def _monthly_from_hours(months, export_kwh, export_spot, grid_kwh, grid_pvpc):
    out = {"export_kwh": [], "export_spot_eur": [], "host_grid_kwh": [], "host_grid_eur": []}
    for m in range(1, 13):
        k = months == m
        out["export_kwh"].append(float(export_kwh[k].sum()))
        out["export_spot_eur"].append(float((export_kwh[k] * export_spot[k]).sum()))
        out["host_grid_kwh"].append(float(grid_kwh[k].sum()))
        out["host_grid_eur"].append(float((grid_kwh[k] * grid_pvpc[k]).sum()))
    return out


def _need_monthly(row, where):
    if "monthly" not in row:
        raise SystemExit(f"{where} has no monthly figures: it was written by an older version. "
                         f"Run step 06 battery_size and step 07 battery_agent again.")
    return row["monthly"]


def _money_row(r, where):
    return {"battery_kwh": float(r.get("battery_kwh", 0.0)),
            "cycles_per_year": float(r.get("cycles_per_year", r.get("battery_cycles_per_year", 0.0))),
            "host_saving_eur": float(r["owner_host_saving_eur"]),
            "guest_sales_eur": float(r.get("owner_sales_to_guests_eur", 0.0)),
            "monthly": _need_monthly(r, where)}


def read_guests(match_dir, ids):
    """Step 07's shortlist.csv -> [{id, use_type, distance_m, count}] for the buildings in ids."""
    path = Path(match_dir) / "shortlist.csv"
    rows = {}
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            rows = {r["building_id"]: r for r in csv.DictReader(f)}
    out = []
    for i in ids:
        r = rows.get(i, {})
        dwellings = r.get("dwellings") or ""
        homes = r.get("use_type") == "home" and dwellings not in ("", "None")
        given = r.get("members") or ""     # step 07: every flat of a home building (no join rate since 4 Dec 2026)
        out.append({"id": i, "use_type": r.get("use_type"),
                    "location_private": str(r.get("location_private") or "").lower() in ("yes", "true", "1"),
                    "distance_m": float(r["distance_m"]) if r.get("distance_m") not in (None, "", "None") else None,
                    "count": int(float(given)) if given not in ("", "None") else (int(float(dwellings)) if homes else 1)})
    return out


def reference_money(gen, demand, host_share, months, pvpc, spot):
    """REF: the host gets host_share x every hour's output; it uses what it needs, the rest of its share
    goes to the grid (compensated on its bill); the other members' shares are free, so no money for them."""
    alloc = host_share * gen
    used = np.minimum(alloc, demand)
    return {"battery_kwh": 0.0, "cycles_per_year": 0.0, "host_saving_eur": float((used * pvpc).sum()),
            "guest_sales_eur": 0.0, "monthly": _monthly_from_hours(months, alloc - used, spot, demand - used, pvpc)}


def host_tariff(host, pvpc, spot, tariff="pvpc", host_kind=None, taxes=False, margin=None):
    """What-if host prices (8 Dec 2026). -> (hourly EUR/kWh the host pays, info) or (pvpc, None) for the default.
    tariff 3.0td: spot + retailer margin + period toll (step06 prices.price_3_0td); taxes: x tax_factor(host_kind)
    (electricity tax, and VAT unless the building deducts it). The default (pvpc, no taxes) is unchanged."""
    if tariff == "pvpc" and not taxes:
        return pvpc, None
    kind = host_kind or "office"
    factor = tax_factor(kind) if taxes else 1.0
    margin = RETAIL_MARGIN_3_0TD["value"] if margin is None else margin
    periods = periods_3_0td(host["times"]) if tariff == "3.0td" else None
    base = price_3_0td(host["times"], spot, margin, periods) if tariff == "3.0td" else pvpc
    price = base * factor
    demand, self_used = host["host_demand_kwh"], host["self_consumed_kwh"]
    grid = demand - self_used
    power, kw = power_term_3_0td(demand, periods) if tariff == "3.0td" else (0.0, {})
    info = {"tariff": tariff, "host_kind": kind, "tax_factor": round(factor, 10), "taxes": bool(taxes),
            "retail_margin_eur_per_kwh": margin if tariff == "3.0td" else None,
            "mean_price_eur_per_kwh": round(float((demand * price).sum() / demand.sum()), 4),
            "bill_energy_without_solar_eur": round(float((demand * price).sum())),
            "bill_power_term_eur": round(power * factor), "contracted_kw_assumed": kw,
            "bill_without_solar_eur": round(float((demand * price).sum()) + power * factor),
            "own_use_ratio": float((self_used * price).sum() / (self_used * pvpc).sum()) if self_used.sum() else 1.0,
            "grid_ratio": float((grid * price).sum() / (grid * pvpc).sum()) if grid.sum() else 1.0,
            "note": "Host hours priced hour by hour. Options B, C, B+C come from step 06/07 runs priced with PVPC: their "
                    "host savings and grid bill are scaled by own_use_ratio / grid_ratio (ASSUMPTION: the same hours as "
                    "option A). Guest sales and exports are unchanged; homes stay on PVPC 2.0TD."}
    return price, info


def _reprice(row, info):
    """Scale a step 06/07 money row's host part to the what-if host price (see host_tariff)."""
    if row is None or info is None:
        return row
    m = dict(row["monthly"])
    m["host_grid_eur"] = [x * info["grid_ratio"] for x in m["host_grid_eur"]]
    return {**row, "host_saving_eur": row["host_saving_eur"] * info["own_use_ratio"], "monthly": m}


# Hour-by-hour what-if prices for options B and C (8 Dec 2026, --hourly-arrays): instead of scaling the PVPC money of
# steps 06/07 by own_use_ratio / grid_ratio, every hour of their saved flows (step08 hourly_arrays.py) is priced:
# host self-use, battery discharge and the host's grid kWh at the host's what-if price (tariff x taxes), each guest's
# received kWh at its own grid price x the guest price share. Guests over GUEST_3_0TD_MIN_KW (peak hourly kWh per
# dwelling, the same proxy as the host's contracted power, ASSUMPTION) pay 3.0TD (spot + margin + period toll), the
# others (homes) PVPC 2.0TD; guests before taxes, as the PVPC money of step 07 (brief of 8 Dec 2026).
GUEST_3_0TD_MIN_KW = 10.0


def _read_hourly(path, times):
    from step08_compare_investment.hourly_arrays import read_csv
    if not Path(path).exists():
        raise SystemExit(f"--hourly-arrays: {path} is missing; run python -m step08_compare_investment.hourly_arrays")
    cols = read_csv(path)
    if len(cols["timestamp_utc"]) != len(times) or (cols["timestamp_utc"] != np.asarray(times, "datetime64[m]")).any():
        raise SystemExit(f"--hourly-arrays: {path} is not on the host table's hours")
    return cols


def hourly_sharing_row(path, host, host_price, pvpc, spot, months, guest_price, counts, tariff, margin):
    """Option B's money row from step 07's saved hours -> (row, {guest: [tariff, peak kW per dwelling]})."""
    cols = _read_hourly(path, host["times"])
    t3 = price_3_0td(host["times"], spot, margin) if tariff == "3.0td" else None
    sales, tariffs = 0.0, {}
    for col in [c for c in cols if c.startswith("received_")]:
        gid = col[len("received_"):-len("_kwh")]
        kw = float(cols[f"demand_{gid}_kwh"].max()) / max(int(counts.get(gid) or 1), 1)
        big = t3 is not None and kw > GUEST_3_0TD_MIN_KW
        sales += guest_price * float((cols[col] * (t3 if big else pvpc)).sum())
        tariffs[gid] = ["3.0td" if big else "pvpc_2.0td", round(kw, 1)]
    self_use = cols["host_self_use_kwh"]
    grid = cols["host_demand_kwh"] - self_use
    return {"battery_kwh": 0.0, "cycles_per_year": 0.0, "host_saving_eur": float((self_use * host_price).sum()),
            "guest_sales_eur": sales,
            "monthly": _monthly_from_hours(months, cols["export_kwh"], spot, grid, host_price)}, tariffs


def hourly_battery_row(path, row, host, host_price, spot, months):
    """Option C's money row (one battery size) from step 06's replayed hours."""
    cols = _read_hourly(path, host["times"])
    got = cols["pv_to_host_kwh"] + cols["discharge_kwh"]
    grid = cols["host_demand_kwh"] - got
    return {**row, "host_saving_eur": float((got * host_price).sum()), "guest_sales_eur": 0.0,
            "monthly": _monthly_from_hours(months, cols["export_kwh"], spot, grid, host_price)}


def read_inputs(host_dir, battery_dir, sharing_dir, match_dir, prices_dir, kwp, price_year="typical",
                battery_type=bt.DEFAULT, agreed_dir=None, tariff="pvpc", host_kind=None, taxes=False, margin=None,
                hourly=False):
    """Everything roi needs, from the output folders of steps 04, 06 and 07."""
    host = read_host_table(host_dir)
    sy = read_solar_year_prices(Path(prices_dir) / "prices_hourly_solar_year.csv")
    check_clock(sy, host["times"], f"{prices_dir}/prices_hourly_solar_year.csv")
    year = int(price_year) if str(price_year).isdigit() else price_year
    pvpc, spot = sy["pvpc"][year], sy["spot"][year]
    _, _, months = local_hours(host["times"])
    self_used, surplus = host["self_consumed_kwh"], host["surplus_kwh"]
    grid = host["host_demand_kwh"] - self_used
    host_price, tariff_info = host_tariff(host, pvpc, spot, tariff, host_kind, taxes, margin)
    a = {"battery_kwh": 0.0, "cycles_per_year": 0.0, "host_saving_eur": float((self_used * host_price).sum()),
         "guest_sales_eur": 0.0, "monthly": _monthly_from_hours(months, surplus, spot, grid, host_price)}
    inputs = {"kwp": float(kwp), "price_year": str(year), "battery_type": battery_type, "A": a,
              "C_rows": [], "B": None, "BC_rows": [], "guests": [], "guest_discount": None,
              "host_generation_kwh": round(float(host["generation_kwh"].sum())),
              "host_self_consumed_kwh": round(float(self_used.sum())), "host_surplus_kwh": round(float(surplus.sum()))}
    if battery_dir:
        bs = json.loads((Path(battery_dir) / "battery_sizing.json").read_text(encoding="utf-8"))
        if str(bs.get("price_year")) != str(year):
            raise SystemExit(f"battery_sizing.json was run with price year {bs.get('price_year')}, not {year}")
        inputs["C_rows"] = [_money_row(r, "battery_sizing.json") for r in bs["rows"] if r["battery_type"] == battery_type]
    if sharing_dir:
        fixed_path = Path(sharing_dir) / FIXED_SUMMARY
        fixed = fixed_path.exists()
        name = FIXED_SUMMARY if fixed else "battery_agent_summary.json"
        sh = json.loads((Path(sharing_dir) / name).read_text(encoding="utf-8"))
        inputs["sharing_allocation_method"] = sh.get("allocation_method", "legacy_unknown_or_dynamic")
        inputs["sharing_shares_source"] = sh.get("shares_source")
        inputs["sharing_allocation_label"] = (sh.get("coefficients") or {}).get("label")
        inputs["sharing_fixed"] = fixed
        res = sh["price_years"][str(year)]
        inputs["B"] = _money_row(res["without_battery"], name)
        # 8 Dec 2026: the kWh option B was paid for, so step 09 can check it against the sharing results it shows
        wb = res["without_battery"]
        inputs["sharing_kwh"] = {"file": name, "generated_kwh": wb.get("generated_kwh"),
                                 "used_by_buildings_kwh": wb.get("used_by_buildings_kwh")}
        sizing = sh.get("sizing_with_guests") or []
        if fixed:        # fixed shares: no B+C (team decision, 2 Dec 2026)
            inputs["BC_rows"] = []
        elif sizing and str(year) == "typical":
            inputs["BC_rows"] = [_money_row(r, "battery_agent_summary.json") for r in sizing
                                 if r["battery_type"] == battery_type]
        else:    # the size was fixed with --battery-kwh, or another price year: only the chosen size is known
            inputs["BC_rows"] = [_money_row({**res["with_battery"], "battery_kwh": sh["battery_kwh"]},
                                            "battery_agent_summary.json")]
        inputs["guests"] = read_guests(match_dir or sharing_dir, sh["buildings"][1:])
        inputs["guest_discount"] = sh["guest_discount"]
        sub_path = Path(sharing_dir) / PARTNER_SUBSETS
        if fixed and sub_path.exists():     # step 07 --partner-subsets: the website's "remove a partner" results
            ps = json.loads(sub_path.read_text(encoding="utf-8"))
            inputs["partner_subsets"] = {k: {"members": v["members"],
                                             "B": _money_row(v["price_years"][str(year)], PARTNER_SUBSETS)}
                                         for k, v in ps["subsets"].items()}
            # 11 Dec 2026: the published community can be smaller than the top partners, so a subset's guests come from
            # both: the top partners, and the published guests who stay in every subset (the fixed route's others)
            published = sh["buildings"][1:]
            inputs["subset_guests"] = read_guests(match_dir or sharing_dir,
                                                  published + [i for i in ps["top"] if i not in published])
    if agreed_dir:
        ag = json.loads((Path(agreed_dir) / "agreed_shares_summary.json").read_text(encoding="utf-8"))
        per = ag["per_building"]
        share = float(per["host"]["share"])
        inputs["REF"] = reference_money(host["generation_kwh"], host["host_demand_kwh"], share, months, host_price, spot)
        inputs["REF_terms"] = {"host_share": share, "shares": {k: v["share"] for k, v in per.items()},
                               "guest_price_share_of_grid": ag.get("guest_price_share_of_grid", 0.0),
                               "members": [{"id": k, "count": int(v.get("dwellings") or 1)} for k, v in per.items()
                                           if k != "host"]}
    if tariff_info and hourly:     # what-if, hour by hour from the saved step 06/07 hours (8 Dec 2026)
        inputs["tariff"] = tariff_info
        m = RETAIL_MARGIN_3_0TD["value"] if margin is None else margin
        tariff_info["hourly"] = True
        tariff_info["note"] = ("Every hour priced: options A, B and C from the host table and the saved step 06/07 "
                               "hours (step08 hourly_arrays.py). Guests over 10 kW pay 3.0TD, homes PVPC 2.0TD, both "
                               "before taxes. Exports unchanged. Battery: the size option C chose under PVPC, its "
                               "dispatch planned on PVPC (ASSUMPTION).")
        if inputs["B"] is not None:
            counts = {g["id"]: g.get("count") for g in inputs["guests"]}
            inputs["B"], tariff_info["guest_tariffs"] = hourly_sharing_row(
                Path(sharing_dir) / "hourly_flows.csv", host, host_price, pvpc, spot, months,
                float(sh["guest_price_share_of_grid"]), counts, tariff, m)
        if inputs["C_rows"]:
            from step08_compare_investment.hourly_arrays import battery_path
            have = [r for r in inputs["C_rows"] if r["battery_kwh"] > 0
                    and battery_path(battery_dir, battery_type, r["battery_kwh"]).exists()]
            if not have:
                raise SystemExit(f"--hourly-arrays: no replayed battery hours in {battery_dir}")
            inputs["C_rows"] = [hourly_battery_row(battery_path(battery_dir, battery_type, r["battery_kwh"]), r, host,
                                                   host_price, spot, months) for r in have]
        if inputs["BC_rows"]:
            raise SystemExit("--hourly-arrays: no saved hours for B+C")
        for v in (inputs.get("partner_subsets") or {}).values():     # the website's "remove a partner" rows
            v["B"] = _reprice(v["B"], tariff_info)
    elif tariff_info:     # what-if host tariff / taxes (8 Dec 2026)
        inputs["tariff"] = tariff_info
        inputs["C_rows"] = [_reprice(r, tariff_info) for r in inputs["C_rows"]]
        inputs["BC_rows"] = [_reprice(r, tariff_info) for r in inputs["BC_rows"]]
        inputs["B"] = _reprice(inputs["B"], tariff_info)
        for v in (inputs.get("partner_subsets") or {}).values():
            v["B"] = _reprice(v["B"], tariff_info)
    return inputs


LEGAL_ALLOCATIONS = ('verified_fixed_coefficients',   # sourced fixed shares (CEP9's agreed split)
                     'assumed_fixed_coefficients',    # rule-based fixed shares, an ASSUMPTION (A160: host first)
                     # hourly coefficients set in advance, per day type and hour (4 Dec 2026): allowed by RD 244/2019
                     # Anexo I as amended by Orden TED/1247/2021; our proposed table, not a signed agreement
                     'hourly_coefficients')


def validate_allocation_compatibility(connection, inputs):
    """Flexible wired dispatch cannot establish a fixed-coefficient legal ROI. Fixed shares can: sourced
    (verified) or set by a stated default rule (assumed, 2 Dec 2026). Unsourced given shares are refused."""
    if connection == 'legal' and inputs.get('B') is not None and inputs.get('sharing_allocation_method') not in LEGAL_ALLOCATIONS:
        raise SystemExit('Legal sharing ROI is blocked: battery-agent flows use dynamic wired dispatch, not verified fixed-coefficient allocation. Review a consistent allocation model before comparing options. For fixed shares, run step07_share_energy.fixed_shares with --shares-source and pass its folder as --sharing-dir.')


# ---------------------------------------------------------------- the money
def grid_income(monthly, kwp, c):
    """Money for the exported kWh in year 1. Up to simplified_compensation_max_kw: compensation with the
    monthly cap; above it: the OMIE price of each hour, no cap."""
    exported = np.asarray(monthly["export_kwh"], float)
    if kwp > c["simplified_compensation_max_kw"]:
        paid = np.asarray(monthly["export_spot_eur"], float)
        return {"rule": "market (OMIE), no cap", "income_eur": float(paid.sum()), "uncapped_eur": float(paid.sum()),
                "lost_to_cap_eur": 0.0, "by_month_eur": paid.round(2).tolist(),
                "exported_kwh": float(exported.sum())}
    raw = exported * c["grid_compensation_eur_per_kwh"]
    cap = np.asarray(monthly["host_grid_eur"], float)
    paid = np.minimum(raw, cap)
    return {"rule": "simplified compensation, monthly cap", "income_eur": float(paid.sum()),
            "uncapped_eur": float(raw.sum()), "lost_to_cap_eur": float((raw - paid).sum()),
            "by_month_eur": paid.round(2).tolist(), "lost_by_month_eur": (raw - paid).round(2).tolist(),
            "exported_kwh": float(exported.sum())}


def growth(t, c):
    """Money-in factor for year t (1 = year 1): panel degradation and price escalation."""
    return (1 - c["panel_degradation_per_yr"]) ** (t - 1) * (1 + c["price_escalation_per_yr"]) ** (t - 1)


def cash_flows(year1_in, capex, yearly_out, replacements, c):
    """-> rows for years 0..N: year, cash_in, cash_out, net, cumulative_discounted.
    replacements = [(year, EUR), ...]; only years 1..N count."""
    n, r = int(c["analysis_years"]), c["discount_rate"]
    rows = [{"year": 0, "cash_in": 0.0, "cash_out": capex, "replacements": 0.0, "net": -capex,
             "cumulative_discounted": -capex}]
    cum = -capex
    for t in range(1, n + 1):
        rep = sum(eur for y, eur in replacements if y == t)
        cin = year1_in * growth(t, c)
        cout = yearly_out + rep
        cum += (cin - cout) / (1 + r) ** t
        rows.append({"year": t, "cash_in": cin, "cash_out": cout, "replacements": rep, "net": cin - cout,
                     "cumulative_discounted": cum})
    return rows


def metrics(rows, capex):
    years = rows[1:]
    npv = rows[-1]["cumulative_discounted"]
    total_in = sum(r["cash_in"] for r in years)
    total_out = sum(r["cash_out"] for r in years)
    net1 = years[0]["net"]
    disc = disc_years = None
    if npv > 0:                    # NPV 0 or below: it doesn't pay back within the analysis years (4 Dec 2026)
        cum = [r["cumulative_discounted"] for r in rows]
        below = [k for k, v in enumerate(cum) if v < 0]
        disc = (below[-1] + 1) if below else 0
        disc_years = round(disc - 1 + -cum[disc - 1] / (cum[disc] - cum[disc - 1]), 1) if disc else 0.0
    return {"npv_eur": npv, "roi_lifetime": (total_in - total_out - capex) / capex if capex else None,
            "simple_payback_y": capex / net1 if net1 > 0 else None, "discounted_payback_y": disc,
            "discounted_payback_years": disc_years,
            "lifetime_cash_in_eur": total_in, "lifetime_cash_out_eur": total_out}


def battery_terms(kwh, cycles, price, c, battery_type=bt.DEFAULT):
    """Capex, yearly upkeep, replacements and life of a battery of kwh at an installed price per kWh."""
    if kwh <= 0:
        return {"capex_eur": 0.0, "yearly_eur": 0.0, "replacements": [], "life_years": None}
    b = {**bt.get(battery_type), "kwh": kwh}
    capex = kwh * price
    life = bt.life_years(b, cycles)
    every = max(1, math.floor(life))
    n = int(c["analysis_years"])
    return {"capex_eur": capex, "yearly_eur": c["battery_om_share_of_capex_yr"] * capex,
            "replacements": [(t, capex) for t in range(every, n, every)], "life_years": life}


def connection_terms(connection, guests, c, cable_m):
    """Extra capex and yearly cost of linking the guests: a cable (wired) or the legal route (no cable)."""
    if connection == "wired":
        # one connection kit per guest BUILDING (a block of 30 homes is one building, one kit)
        buildings = len(guests)
        per_m = c["cable_buried_eur_per_m"] + c["trench_and_repave_eur_per_m"]
        return {"capex_eur": cable_m * per_m + buildings * c["guest_connection_kit_eur"], "yearly_eur": 0.0,
                "parts": {"cable_m": cable_m, "cable_eur": cable_m * per_m,
                          "kits_eur": buildings * c["guest_connection_kit_eur"], "guest_buildings": buildings}}
    # legal route: the manager fee is per member (supply point): each home signs the sharing agreement
    members = 1 + sum(g["count"] for g in guests)
    return {"capex_eur": c["legal_net_meter_eur"], "yearly_eur": members * c["legal_manager_eur_per_member_yr"],
            "parts": {"net_meter_eur": c["legal_net_meter_eur"], "members": members,
                      "manager_eur_per_year": members * c["legal_manager_eur_per_member_yr"]}}


def build_option(name, money, kwp, c, extra_capex=0.0, extra_yearly=0.0, extra_replacements=(), details=None):
    inc = grid_income(money["monthly"], kwp, c)
    own, sales = money["host_saving_eur"], money["guest_sales_eur"]
    year1_in = own + sales + inc["income_eur"]
    panel_capex = kwp * c["panel_capex_eur_per_kwp"]
    capex = panel_capex + extra_capex
    panel_om = kwp * c["panel_om_eur_per_kwp_yr"]
    reps = [(int(c["inverter_replacement_year"]), kwp * c["inverter_replacement_eur_per_kwp"])] + list(extra_replacements)
    rows = cash_flows(year1_in, capex, panel_om + extra_yearly, reps, c)
    m = metrics(rows, capex)
    g = sum(growth(t, c) for t in range(1, int(c["analysis_years"]) + 1))
    n = int(c["analysis_years"])
    replacements_total = sum(r["replacements"] for r in rows[1:])
    return {"option": name, **(details or {}), **m,
            "capex_eur": capex, "capex_parts": {"panels_eur": panel_capex, "option_eur": extra_capex},
            "year1": {"own_use_eur": own, "guest_sales_eur": sales, "grid_income_eur": inc["income_eur"],
                      "upkeep_eur": panel_om + extra_yearly},
            "grid": inc,
            "money_breakdown": {"own_use_eur": own * g, "guest_sales_eur": sales * g, "grid_income_eur": inc["income_eur"] * g,
                                "upkeep_eur": -(panel_om + extra_yearly) * n, "replacements_eur": -replacements_total,
                                "capex_eur": -capex},
            "cash_in": [r["cash_in"] for r in rows[1:]], "cash_out": [r["cash_out"] for r in rows[1:]],
            "cumulative_cash": [r["cumulative_discounted"] for r in rows], "rows": rows}


def best_battery(name, rows, kwp, c, price, battery_type, extra_capex=0.0, extra_yearly=0.0, details=None):
    """The battery size (> 0 kWh) with the highest NPV, among the sizes step 06 / 07 ran."""
    best = None
    for r in rows:
        if r["battery_kwh"] <= 0:
            continue
        b = battery_terms(r["battery_kwh"], r["cycles_per_year"], price, c, battery_type)
        o = build_option(name, r, kwp, c, extra_capex + b["capex_eur"], extra_yearly + b["yearly_eur"], b["replacements"],
                         {**(details or {}), "battery_kwh": r["battery_kwh"], "battery_capex_eur": b["capex_eur"],
                          "battery_life_years": b["life_years"], "battery_cycles_per_year": r["cycles_per_year"]})
        if best is None or o["npv_eur"] > best["npv_eur"]:
            best = o
    return best


def evaluate(inputs, c, connection="legal", cable_m=0.0):
    """All options for one set of cost values c ({key: value}). -> {option: result} (B, C, B+C may be missing)."""
    kwp, price, bt_type = inputs["kwp"], c["battery_installed_eur_per_kwh"], inputs["battery_type"]
    out = {"A": build_option("A", inputs["A"], kwp, c)}
    if inputs["C_rows"] and not no_surplus(inputs):    # nothing to store: C is "not useful", not a loss
        out["C"] = best_battery("C", inputs["C_rows"], kwp, c, price, bt_type)
    if inputs["B"] is not None and inputs["guests"]:
        conn = connection_terms(connection, inputs["guests"], c, cable_m)
        det = {"connection": connection, "connection_parts": conn["parts"], "guests": len(inputs["guests"])}
        out["B"] = build_option("B", inputs["B"], kwp, c, conn["capex_eur"], conn["yearly_eur"], details=det)
        if inputs["BC_rows"]:
            out["B+C"] = best_battery("B+C", inputs["BC_rows"], kwp, c, price, bt_type, conn["capex_eur"],
                                      conn["yearly_eur"], det)
    if inputs.get("REF"):            # CEP9's real terms: legal route, fixed shares, power given free
        terms = inputs["REF_terms"]
        conn = connection_terms("legal", terms["members"], c, 0.0)
        out["REF"] = build_option("REF", inputs["REF"], kwp, c, conn["capex_eur"], conn["yearly_eur"],
                                  details={"connection": "legal", "connection_parts": conn["parts"],
                                           "reference": True, "label": "CEP9 real terms", **terms})
    return {k: out[k] for k in OPTIONS if out.get(k) is not None}


NO_SURPLUS_NOTE = "not useful: no surplus to store"


def no_surplus(inputs):
    """The host uses every kWh it makes (step 04): a battery has nothing to store (3 Dec 2026)."""
    return inputs.get("host_surplus_kwh") is not None and inputs["host_surplus_kwh"] <= 0


def recommended(options):
    """The option with the highest NPV; reference rows (REF) are never recommended."""
    return max((k for k in options if k not in REFERENCE), key=lambda k: options[k]["npv_eur"])


def battery_break_even(inputs, c):
    """Installed EUR/kWh at which the best battery (C) has the same NPV as A. None: never (even free)."""
    if not inputs["C_rows"] or no_surplus(inputs):
        return None
    npv_a = build_option("A", inputs["A"], inputs["kwp"], c)["npv_eur"]

    def gap(price):
        return best_battery("C", inputs["C_rows"], inputs["kwp"], c, price, inputs["battery_type"])["npv_eur"] - npv_a

    if gap(0.0) < 0:
        return None
    if gap(BATTERY_PRICE_MAX) > 0:
        return BATTERY_PRICE_MAX
    lo, hi = 0.0, BATTERY_PRICE_MAX
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if gap(mid) > 0 else (lo, mid)
    return (lo + hi) / 2


def max_cable_m(inputs, c):
    """Most metres of cable (in total) for which B, wired, still beats A. <= 0: wired never beats A.
    None with fixed shares: a cable lets the hourly split change, so fixed-share kWh can't price it
    (see the wired run instead)."""
    if inputs["B"] is None or not inputs["guests"] or inputs.get("sharing_fixed"):
        return None
    npv_a = build_option("A", inputs["A"], inputs["kwp"], c)["npv_eur"]
    b0 = evaluate({**inputs, "C_rows": [], "BC_rows": []}, c, "wired", 0.0)["B"]["npv_eur"]
    return (b0 - npv_a) / (c["cable_buried_eur_per_m"] + c["trench_and_repave_eur_per_m"])


def describe(name, o, inputs):
    n_b = len(inputs["guests"])
    n_g = sum(g["count"] for g in inputs["guests"])
    # 8 Dec 2026: singular for one ("share with 1 neighbour", "1 neighbouring building (N guests)")
    plural = lambda n, word: f"{n} {word}" + ("" if n == 1 else "s")
    who = plural(n_b, "neighbour") if n_g == n_b else f"{plural(n_b, 'neighbouring building')} ({plural(n_g, 'guest')})"
    route = "through the legal route" if o.get("connection") == "legal" else "with a cable to each"
    text = {"A": "sell the surplus to the grid",
            "B": f"share with {who} {route}",
            "C": f"add a {o.get('battery_kwh', 0):g} kWh battery and sell the rest to the grid",
            "B+C": f"share with {who} {route} and add a {o.get('battery_kwh', 0):g} kWh battery"}
    return text[name]


def sentence(options, rec, inputs, c, break_even, cable):
    o = options[rec]
    n = int(c["analysis_years"])
    pay = (f"discounted payback {o['discounted_payback_years']:.1f} years" if o.get("discounted_payback_years") is not None
           else f"it doesn't pay back in {n} years")
    head = "Recommended" if o["npv_eur"] >= 0 else "Least bad (no option pays back)"
    s = (f"{head}: {describe(rec, o, inputs)}. {pay[0].upper() + pay[1:]}, NPV EUR {o['npv_eur']:,.0f}, "
         f"ROI {o['roi_lifetime']:.0%} over {n} years.")
    if inputs["C_rows"] and no_surplus(inputs):
        s += " A battery is not useful: there is no surplus to store."
    elif inputs["C_rows"]:
        s += (" A battery doesn't pay even if it were free." if break_even is None else
              f" A battery pays only below EUR {break_even:,.0f}/kWh installed.")
    if cable is not None:
        s += (" Wires never beat selling to the grid." if cable <= 0 else
              f" Wires pay only if the guests are within {cable:,.0f} m of cable in total.")
    return s


def sensitivity(inputs, costs, connection, cable_m, base_rec):
    """Re-run every option with the low and the high value of each cost that has them.
    margin = NPV of the base recommendation - the best NPV of the others (below 0: the recommendation flips)."""
    base = values(costs)
    rows = []
    for key, row in costs.items():
        if row["low"] is None or row["high"] is None:
            continue
        r = {"key": key, "low": row["low"], "high": row["high"], "status": row["status"]}
        for side in ("low", "high"):
            opts = evaluate(inputs, {**base, key: row[side]}, connection, cable_m)
            others = [v["npv_eur"] for k, v in opts.items() if k != base_rec and k not in REFERENCE]
            r[f"npv_{side}"] = {k: round(v["npv_eur"]) for k, v in opts.items()}
            r[f"recommended_{side}"] = recommended(opts)
            r[f"margin_{side}"] = round(opts[base_rec]["npv_eur"] - max(others)) if others else None
        r["swing_eur"] = abs((r["margin_high"] or 0) - (r["margin_low"] or 0))
        r["flips"] = base_rec not in (r["recommended_low"], r["recommended_high"]) or \
            r["recommended_low"] != r["recommended_high"]
        rows.append(r)
    rows.sort(key=lambda r: (-int(r["flips"]), -r["swing_eur"]))
    return rows


def run(inputs, costs, connection="legal", cable_m=None):
    """The whole analysis -> summary dict (what roi_summary.json holds)."""
    c = values(costs)
    warnings = []
    dist = [g["distance_m"] for g in inputs["guests"]]
    cable_notes = []
    if cable_m is None:
        cable_m = ROUTE_FACTOR * sum(d or 0.0 for d in dist)
        cable_source = f"sum of the guests' straight-line distances x {ROUTE_FACTOR} (ASSUMPTION)"
        # 8 Dec 2026: guests whose location is private (CEP9's 30 homes) get ONE shared cable, counted once, as long
        # as the longest cable to another guest (ASSUMPTION: the homes are neighbours of each other; location private)
        longest = max((d for d in dist if d), default=0.0)
        for g in inputs["guests"]:
            if g.get("location_private") and not g["distance_m"] and longest:
                cable_m += ROUTE_FACTOR * longest
                who = f"{g['count']} homes" if g.get("count", 1) > 1 else g["id"]
                cable_notes.append(f"{who}: one cable, length = longest other partner (ASSUMPTION)")
        if cable_notes:
            cable_source += "; " + "; ".join(cable_notes)
        at_host = [g["id"] for g in inputs["guests"]
                   if not g["distance_m"] and not (g.get("location_private") and longest)]
        if at_host and connection == "wired":
            warnings.append(f"{len(at_host)} of {len(inputs['guests'])} guests ({', '.join(at_host)}) have no known "
                            f"distance and count as 0 m, so their cable costs nothing here. Give --cable-m with a real "
                            f"length; max_cable_m shows how much cable the wired option can afford.")
    else:
        cable_source = "--cable-m"
    if inputs["kwp"] <= c["simplified_compensation_max_kw"]:
        warnings.append(f"{inputs['kwp']:g} kWp is at most {c['simplified_compensation_max_kw']:g} kW: exports earn "
                        f"compensation, capped each month at the host's grid energy bill.")
    if inputs.get("tariff", {}).get("tariff") == "3.0td":
        warnings.append("What-if: the host pays the 3.0TD tariff (spot + margin + 2026 period tolls); see 'tariff'.")
    else:
        warnings.append("Prices are PVPC for every building; supplies over 15 kW really pay the 3.0TD tariff (step 06).")
    options = evaluate(inputs, c, connection, cable_m)
    rec = recommended(options)
    be = battery_break_even(inputs, c)
    cable = max_cable_m(inputs, c)
    sens = sensitivity(inputs, costs, connection, cable_m, rec)
    subsets = partner_subset_options(inputs, c, connection, cable_m, be)
    return {
        "connection": connection, "kwp": inputs["kwp"], "price_year": inputs["price_year"],
        "sharing_allocation_method": inputs.get("sharing_allocation_method"),
        "sharing_shares_source": inputs.get("sharing_shares_source"),
        **({"sharing_kwh": inputs["sharing_kwh"]} if inputs.get("sharing_kwh") else {}),
        **({"sharing_allocation_label": inputs["sharing_allocation_label"]} if inputs.get("sharing_allocation_label") else {}),
        "guest_discount": inputs["guest_discount"], "guests": inputs["guests"],
        "cable_m": cable_m, "cable_m_source": cable_source,
        **({"tariff": inputs["tariff"]} if inputs.get("tariff") else {}),
        **({"cable_notes": cable_notes} if cable_notes else {}),
        "host": {"generation_kwh": inputs["host_generation_kwh"], "self_consumed_kwh": inputs["host_self_consumed_kwh"],
                 "surplus_kwh": inputs["host_surplus_kwh"]},
        "options": {k: {kk: vv for kk, vv in v.items() if kk != "rows"} for k, v in options.items()},
        "recommended": rec, "recommendation": sentence(options, rec, inputs, c, be, cable),
        "not_useful": {"C": NO_SURPLUS_NOTE} if inputs["C_rows"] and no_surplus(inputs) else {},
        "break_even": {"battery_eur_per_kwh": be, "battery_note": "installed price at which NPV(C) = NPV(A); "
                       "None = never, even free", "max_cable_m": cable,
                       "cable_note": "(NPV(B, wired, 0 m of cable) - NPV(A)) / (cable + trench EUR per m); "
                                     "<= 0 = wires never beat selling to the grid"},
        "sensitivity": sens, "most_sensitive": [r["key"] for r in sens[:3]],
        "roi_note": "ROI over the life is NOT discounted; NPV and the discounted payback are.",
        "costs_used": costs, "warnings": warnings,
        "_rows": {k: v["rows"] for k, v in options.items()},
        **({"subsets": subsets} if subsets is not None else {}),
    }


def partner_subset_options(inputs, c, connection, cable_m, break_even):
    """Every subset of the top partners step 07 worked out (partner_subsets.json): the options again with that
    subset's B (its money row, its guests; nobody left: no B) and A and C unchanged. Same evaluate() as the main
    result; the cable length is not recomputed (legal route: no cable). Each subset's guests come from
    inputs["subset_guests"] (the published guests and the top partners), not from the published ones alone: a subset
    without any published guest would otherwise lose its B (11 Dec 2026). -> {key: {options, recommended,
    recommendation, guests}} or None without subsets."""
    subs = inputs.get("partner_subsets")
    if not subs:
        return None
    known = inputs.get("subset_guests") or inputs["guests"]
    out = {}
    for key, s in subs.items():
        keep = set(s["members"])
        sub = {**inputs, "B": s["B"] if keep else None, "guests": [g for g in known if g["id"] in keep]}
        opts = evaluate(sub, c, connection, cable_m)
        rec = recommended(opts)
        out[key] = {"guests": len(sub["guests"]), "recommended": rec,
                    "recommendation": sentence(opts, rec, sub, c, break_even, max_cable_m(sub, c)),
                    "options": {k: {kk: o[kk] for kk in SUBSET_KEYS if kk in o} for k, o in opts.items()}}
    return out


# ---------------------------------------------------------------- outputs
COLOURS = {"A": (90, 90, 90), "B": (31, 119, 180), "C": (214, 120, 20), "B+C": (44, 150, 70), "REF": (148, 103, 189)}


def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)
    except TypeError:          # Pillow before 10.1
        return ImageFont.load_default()


def _wrap(draw, text, font, width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) > width and line:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line]


def draw_line(summary, path):
    """Cumulative discounted cash of each option, year 0..N, zero line, payback markers; title = the sentence."""
    from PIL import Image, ImageDraw
    W, H, left, right, bottom = 1250, 700, 90, 320, 60
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    f_title, f = _font(17), _font(14)
    title = _wrap(d, summary["recommendation"], f_title, W - 40)
    top = 20 + 22 * len(title) + 20
    for k, line in enumerate(title):
        d.text((20, 15 + 22 * k), line, fill=(20, 20, 20), font=f_title)
    opts = summary["options"]
    n = len(next(iter(opts.values()))["cumulative_cash"]) - 1
    lo = min(min(o["cumulative_cash"]) for o in opts.values())
    hi = max(max(o["cumulative_cash"]) for o in opts.values())
    lo, hi = min(lo, 0.0), max(hi, 0.0)
    pad = 0.05 * (hi - lo or 1.0)
    lo, hi = lo - pad, hi + pad
    x = lambda t: left + (W - left - right) * t / n
    y = lambda v: top + (H - top - bottom) * (hi - v) / (hi - lo)
    step = 10 ** math.floor(math.log10(max(hi - lo, 1.0) / 4))
    step *= next(m for m in (1, 2, 5, 10) if (hi - lo) / (step * m) <= 8)
    v = math.ceil(lo / step) * step
    while v <= hi:
        d.line([(left, y(v)), (W - right, y(v))], fill=(232, 232, 232))
        d.text((8, y(v) - 8), f"{v / 1000:,.0f}k", fill=(90, 90, 90), font=f)
        v += step
    for t in range(0, n + 1, 5):
        d.line([(x(t), top), (x(t), H - bottom)], fill=(240, 240, 240))
        d.text((x(t) - 6, H - bottom + 8), str(t), fill=(90, 90, 90), font=f)
    d.line([(left, y(0)), (W - right, y(0))], fill=(0, 0, 0), width=2)
    d.text((left, H - bottom + 30), "year", fill=(60, 60, 60), font=f)
    d.text((8, top - 18), "EUR, discounted, running total", fill=(60, 60, 60), font=f)
    for k, (name, o) in enumerate(opts.items()):
        col = COLOURS.get(name, (0, 0, 0))
        pts = [(x(t), y(v)) for t, v in enumerate(o["cumulative_cash"])]
        d.line(pts, fill=col, width=4 if name == summary["recommended"] else 2)
        p = o["discounted_payback_y"]
        if p is not None:
            cx, cy = x(p), y(o["cumulative_cash"][p])
            d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], outline=col, width=3)
        short = {"A": "grid", "B": "neighbours", "C": "battery", "B+C": "both", "REF": "CEP9 real terms"}[name]
        if o.get("battery_kwh"):
            short += f" {o['battery_kwh']:g} kWh"
        label = f"{name} {short}: NPV {o['npv_eur'] / 1000:,.1f}k" + (f", pays in {p} y" if p is not None else ", never pays")
        d.line([(W - right + 10, top + 10 + 24 * k), (W - right + 30, top + 10 + 24 * k)], fill=col, width=4)
        d.text((W - right + 35, top + 2 + 24 * k), label, fill=(30, 30, 30), font=_font(12))
    d.text((W - right + 10, top + 10 + 24 * len(opts)), "o = discounted payback", fill=(90, 90, 90), font=_font(12))
    img.save(path)


def write_outputs(summary, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = summary.pop("_rows")
    with open(out / "roi_cashflows.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["option", "year", "cash_in", "cash_out", "net", "cumulative_discounted"])
        for name, rr in rows.items():
            for r in rr:
                w.writerow([name, r["year"], round(r["cash_in"], 2), round(r["cash_out"], 2), round(r["net"], 2),
                            round(r["cumulative_discounted"], 2)])
    (out / "roi_summary.json").write_text(json.dumps(_rounded(summary), indent=2, ensure_ascii=False), encoding="utf-8")
    draw_line(summary, out / "roi_line.png")


def _rounded(x):
    if isinstance(x, float):
        return round(x, 4) if abs(x) < 10 else round(x, 2)
    if isinstance(x, dict):
        return {k: _rounded(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_rounded(v) for v in x]
    return x


def print_table(s):
    print(f"Connection: {s['connection']}, {s['kwp']:g} kWp, prices: {s['price_year']} year, cable {s['cable_m']:,.0f} m")
    print(f"  {'option':6} {'capex':>9} {'own use':>9} {'guests':>8} {'grid':>8} {'lost cap':>9} {'NPV':>10} "
          f"{'ROI*':>6} {'payback':>8} {'disc.pb':>8}  battery")
    for k, o in s["options"].items():
        y1 = o["year1"]
        pb = f"{o['simple_payback_y']:.1f}" if o["simple_payback_y"] else "-"
        dpb = "-" if o["discounted_payback_y"] is None else str(o["discounted_payback_y"])
        bat = f"{o['battery_kwh']:g} kWh" if o.get("battery_kwh") else ""
        print(f"  {k:6} {o['capex_eur']:>9,.0f} {y1['own_use_eur']:>9,.0f} {y1['guest_sales_eur']:>8,.0f} "
              f"{y1['grid_income_eur']:>8,.0f} {o['grid']['lost_to_cap_eur']:>9,.0f} {o['npv_eur']:>10,.0f} "
              f"{o['roi_lifetime']:>6.0%} {pb:>8} {dpb:>8}  {bat}")
    print("  EUR; own use, guests, grid and lost cap are year 1. *ROI over the life, NOT discounted.")
    print("  " + s["recommendation"])
    moves = []
    for r in s["sensitivity"][:3]:
        moves.append(f"{r['key']} (" + ("FLIPS it" if r["flips"] else f"margin swings EUR {r['swing_eur']:,.0f}") + ")")
    print("  Moves the answer most: " + ", ".join(moves))
    for w in s["warnings"]:
        print("  NOTE: " + w)


def main():
    ap = argparse.ArgumentParser(description="Step 08: owner's 25-year return for grid, neighbours and battery")
    ap.add_argument("--host-dir", required=True, help="step 04's output folder (host_table.csv)")
    ap.add_argument("--battery-dir", help="step 06's output folder (battery_sizing.json): option C")
    ap.add_argument("--match-dir", help="step 07 optimise's output folder (shortlist.csv: guests and distances)")
    ap.add_argument("--sharing-dir", help="step 07 battery_agent's output folder: options B and B+C")
    ap.add_argument("--prices-dir", default="data/prices", help="step 06's prices folder")
    ap.add_argument("--price-year", default="typical", help="typical, 2023, 2024 or 2025")
    ap.add_argument("--kwp", type=float, required=True, help="installed kWp (step 03's yield file)")
    ap.add_argument("--connection", choices=("legal", "wired"), default="legal",
                    help="how guests are linked: legal = no cable, a net meter and a yearly manager fee; "
                         "wired = a cable and a connection kit per guest")
    ap.add_argument("--cable-m", type=float, help="total cable length in metres (wired); default: the guests' "
                                                  f"straight-line distances x {ROUTE_FACTOR}")
    ap.add_argument("--manager-fee-eur-per-member", type=float,
                    help="legal route: yearly manager fee per member, replacing costs.csv's "
                         "legal_manager_eur_per_member_yr (CEP9 pays 0: the Barcelona Energy Agency prepares "
                         "the coefficient file)")
    ap.add_argument("--agreed-dir", help="step 07 agreed_shares output folder: adds the reference row "
                                         "'CEP9 real terms' (fixed shares, power given free)")
    ap.add_argument("--battery-type", default=bt.DEFAULT, choices=list(bt.TYPES))
    ap.add_argument("--costs", default=str(COSTS_CSV), help="the costs file (default: step08's costs.csv)")
    ap.add_argument("--tariff", choices=["pvpc", "3.0td"], default="pvpc",
                    help="the host's tariff (8 Dec 2026): pvpc (default) or the 3.0TD what-if (step06 prices.price_3_0td)")
    ap.add_argument("--host-kind", help="office, school, fire_station, social_services or home: VAT deductible or not "
                                        "(with --taxes; step06 prices.VAT_DEDUCTIBLE_KINDS)")
    ap.add_argument("--taxes", action="store_true",
                    help="price the host's kWh with electricity tax (and VAT unless it deducts it); default: before taxes")
    ap.add_argument("--retail-margin", type=float, help="3.0TD retailer margin EUR/kWh over spot (default 0.010, ASSUMPTION)")
    ap.add_argument("--hourly-arrays", action="store_true",
                    help="with --tariff/--taxes: price options B and C hour by hour from the saved step 06/07 hours "
                         "(step08 hourly_arrays.py) instead of scaling their PVPC money (8 Dec 2026)")
    ap.add_argument("--out", default="data/roi")
    args = ap.parse_args()
    inputs = read_inputs(args.host_dir, args.battery_dir, args.sharing_dir, args.match_dir, args.prices_dir, args.kwp,
                         args.price_year, args.battery_type, args.agreed_dir, tariff=args.tariff,
                         host_kind=args.host_kind, taxes=args.taxes, margin=args.retail_margin,
                         hourly=args.hourly_arrays)
    validate_allocation_compatibility(args.connection, inputs)
    costs = load_costs(args.costs)
    overrides = {}
    if args.manager_fee_eur_per_member is not None:
        costs["legal_manager_eur_per_member_yr"] = {**costs["legal_manager_eur_per_member_yr"],
                                                    "value": args.manager_fee_eur_per_member,
                                                    "source": "--manager-fee-eur-per-member (this run)",
                                                    "status": costs["legal_manager_eur_per_member_yr"]["status"]}
        overrides["legal_manager_eur_per_member_yr"] = args.manager_fee_eur_per_member
    summary = run(inputs, costs, args.connection, args.cable_m)
    summary["overrides"] = overrides
    summary["roof_source"] = roof_source_of_host(args.host_dir)   # lidar / pvgis_only, for the website asterisk
    summary["inputs"] = {"host_dir": args.host_dir, "battery_dir": args.battery_dir, "match_dir": args.match_dir,
                         "agreed_dir": args.agreed_dir,
                         "sharing_dir": args.sharing_dir, "prices_dir": args.prices_dir, "costs": args.costs}
    write_outputs(summary, args.out)
    print_table(summary)
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()
