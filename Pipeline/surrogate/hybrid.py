"""EXPERIMENT, NOT USED: it failed its check on 14 Dec 2026 (see below and run_log.md); predict.py doesn't call it.

Hybrid estimate: the AI predicts the energy flows, the money comes from step 08's own rules (roi.py).

    py -m surrogate.hybrid check      # step 2: the pipeline's own flows -> NPV A / NPV B, against the pipeline

14 Dec 2026: the step 2 check failed (NPV A within 5% / EUR 1,000 in 24% of runs, NPV B in 41%; 95% needed), so the
hybrid is not used by predict.py and was never scored with the AI's flows. With each run's OWN rates the same formula
matches 99.8% of runs: the miss is the shared rates, not the formula. See run_log.md.

roi.py prices every hour. A new building has no hourly files, only yearly flows, so each yearly kWh gets the
effective price per kWh the pipeline itself paid for it in the real runs (its year-1 EUR / its yearly kWh):
  option A   own use      = self-used kWh            x rate a_self
             grid income  = surplus kWh              x rate a_grid
  option B   own use      = host's kWh in B          x rate b_self   (yearly - shared - grid: on the fixed-share
                                                                      routes the host gets only its share)
             guest sales  = shared kWh               x rate b_shared
             grid income  = kWh left to the grid     x rate b_grid    (legal routes: only the host's unused share
                                                                      earns the owner money, which the rate absorbs)
ASSUMPTION: the rates are medians over the real runs, looked up by kind, demand case, sharing route and grid rule
(over or under roi.py's simplified-compensation limit, where income switches from capped compensation to the market
price), with coarser groups when a group has fewer than MIN_RUNS runs.
Everything else is roi.py: build_option (25-year cash flows, degradation, escalation, upkeep, inverter replacement,
discount rate, NPV, payback), grid_income, connection_terms, and the costs in costs.csv.
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from step08_compare_investment import roi
from step08_compare_investment.costs import load_costs, values
from surrogate.collect_runs import DATA
from surrogate.excluded import ids as excluded_ids

OUT = DATA / "surrogate"
RATES = OUT / "models" / "hybrid_rates.json"
RATE_NAMES = ("a_self", "a_grid", "b_self", "b_shared", "b_grid")
MIN_RUNS = 6                 # ASSUMPTION: a rate group needs at least this many runs, otherwise a coarser group is used
KEY_LEVELS = (("kind", "demand_case", "route", "grid_rule"), ("kind", "route", "grid_rule"), ("route", "grid_rule"),
              ("grid_rule",))
_C = None


def costs() -> dict:
    """costs.csv values, as roi.py uses them (no overrides)."""
    global _C
    if _C is None:
        _C = values(load_costs())
    return _C


def grid_rule(kwp: float, c: dict | None = None) -> str:
    c = c or costs()
    return "market" if kwp > c["simplified_compensation_max_kw"] else "compensation"


def run_rates(run: str, row: pd.Series) -> dict:
    """The effective EUR per kWh of one real run (year-1 EUR from roi_summary.json / its yearly kWh)."""
    s = json.loads((DATA / "roi" / run / "roi_summary.json").read_text(encoding="utf-8"))
    A, B = s["options"]["A"], (s["options"].get("B") or None)
    self_a = s["host"]["self_consumed_kwh"]
    div = lambda eur, kwh: eur / kwh if kwh and kwh > 0 else np.nan
    out = {"a_self": div(A["year1"]["own_use_eur"], self_a), "a_grid": div(A["year1"]["grid_income_eur"], row.surplus_kwh),
           "cable_m": s.get("cable_m")}
    if B:
        host_b = row.yearly_kwh - row.shared_kwh - row.grid_kwh
        out.update(b_self=div(B["year1"]["own_use_eur"], host_b), b_shared=div(B["year1"]["guest_sales_eur"], row.shared_kwh),
                   b_grid=div(B["year1"]["grid_income_eur"], row.grid_kwh))
    return out


def rates_frame(runs: pd.DataFrame) -> pd.DataFrame:
    """One row per real run with its rates and the lookup keys."""
    rows = []
    for _, r in runs.iterrows():
        rows.append({"run": r.run, "building_id": r.building_id, "kind": r.kind, "demand_case": r.demand_case,
                     "route": r.route, "grid_rule": grid_rule(r.kwp), **run_rates(r.run, r)})
    return pd.DataFrame(rows)


def fit_rates(rf: pd.DataFrame) -> dict:
    """Median rate per group, at every key level -> {level: {key: {rate: value, 'runs': n}}}."""
    table = {}
    for level in KEY_LEVELS:
        lv = table[",".join(level)] = {}
        for key, g in rf.groupby(list(level)):
            key = key if isinstance(key, tuple) else (key,)
            lv["|".join(map(str, key))] = {**{n: (float(g[n].median()) if g[n].notna().any() else None) for n in RATE_NAMES},
                                          **{f"runs_{n}": int(g[n].notna().sum()) for n in RATE_NAMES}}
    return table


def lookup(table: dict, kind: str, demand_case: str, route: str, kwp: float) -> dict:
    """The rates for one case: the finest group with at least MIN_RUNS runs for each rate."""
    keys = {"kind": kind, "demand_case": demand_case, "route": route, "grid_rule": grid_rule(kwp)}
    out = {}
    for n in RATE_NAMES:
        for level in KEY_LEVELS:
            e = table.get(",".join(level), {}).get("|".join(str(keys[k]) for k in level))
            if e and e[n] is not None and e[f"runs_{n}"] >= MIN_RUNS:
                out[n] = e[n]
                break
        else:
            raise LookupError(f"no rate {n} for {keys}")
    return out


def _monthly(kwh: float, eur: float) -> dict:
    """One 'month' that makes roi.grid_income pay exactly eur: capped compensation (cap = eur) or market (eur)."""
    return {"export_kwh": [kwh], "export_spot_eur": [eur], "host_grid_eur": [eur]}


def _guests(n_guests: int, members: float | None) -> list:
    """connection_terms' guest list: n_guests buildings; members (legal fee) spread over them."""
    n = max(int(round(n_guests)), 0)
    if n == 0:
        return []
    m = max(float(members if members is not None and np.isfinite(members) else n), n)
    return [{"count": 1}] * (n - 1) + [{"count": m - (n - 1)}]


def money(flows: dict, kwp: float, kind: str, demand_case: str, route: str, rates: dict,
          n_guests: int, members: float | None = None, cable_m: float | None = None, c: dict | None = None) -> dict:
    """flows: yearly_kwh, self_use_share, surplus_kwh, shared_kwh, grid_kwh -> NPV A / B, payback A / B, option.
    The route's connection costs come from roi.connection_terms: wired needs cable_m (the guests' distances x
    roi.ROUTE_FACTOR, as roi.run does), the legal routes a net meter and the manager fee per member."""
    c = c or costs()
    y = float(flows["yearly_kwh"])
    self_a = min(max(float(flows["self_use_share"]), 0.0), 1.0) * y
    surplus = max(float(flows["surplus_kwh"]), 0.0)
    a = roi.build_option("A", {"monthly": _monthly(surplus, surplus * rates["a_grid"]),
                               "host_saving_eur": self_a * rates["a_self"], "guest_sales_eur": 0.0}, kwp, c)
    out = {"npv_a": a["npv_eur"], "payback_a": a["simple_payback_y"]}
    guests = _guests(n_guests, members)
    if guests:
        shared, grid = max(float(flows["shared_kwh"]), 0.0), max(float(flows["grid_kwh"]), 0.0)
        host_b = max(y - shared - grid, 0.0)
        connection = "wired" if route == "wired" else "legal"
        conn = roi.connection_terms(connection, guests, c, float(cable_m or 0.0))
        b = roi.build_option("B", {"monthly": _monthly(grid, grid * rates["b_grid"]),
                                   "host_saving_eur": host_b * rates["b_self"],
                                   "guest_sales_eur": shared * rates["b_shared"]}, kwp, c, conn["capex_eur"], conn["yearly_eur"])
        out.update(npv_b=b["npv_eur"], payback_b=b["simple_payback_y"])
    else:
        out.update(npv_b=None, payback_b=None)
    out["option"] = "A" if out["npv_b"] is None or out["npv_a"] >= out["npv_b"] else "B"
    return out


# ---------- checks ----------
def real_runs() -> pd.DataFrame:
    d = pd.read_csv(OUT / "real_runs.csv")
    return d[~d.building_id.isin(excluded_ids())].reset_index(drop=True)


def _close(got, want, pct=0.05, eur=1000.0) -> bool:
    return got is not None and want is not None and np.isfinite(want) and (abs(got - want) <= eur or abs(got - want) <= pct * abs(want))


def check(write: bool = True) -> dict:
    """Step 2: the pipeline's own flows (and its own cable length and members) through money(), rates from all runs."""
    d = real_runs()
    rf = rates_frame(d)
    table = fit_rates(rf)
    res = []
    for (_, r), (_, q) in zip(d.iterrows(), rf.iterrows()):
        m = money(r, r.kwp, r.kind, r.demand_case, r.route, lookup(table, r.kind, r.demand_case, r.route, r.kwp),
                  r.n_guests if np.isfinite(r.npv_b) else 0, r.guest_members, q.cable_m)
        res.append({"run": r.run, "building_id": r.building_id, "route": r.route, "demand_case": r.demand_case,
                    "grid_rule": q.grid_rule, "npv_a": r.npv_a, "npv_a_hybrid": m["npv_a"], "npv_b": r.npv_b,
                    "npv_b_hybrid": m["npv_b"], "ok_a": _close(m["npv_a"], r.npv_a),
                    "ok_b": _close(m["npv_b"], r.npv_b) if np.isfinite(r.npv_b) else None})
    e = pd.DataFrame(res)
    summary = {"runs": len(e), "runs_with_b": int(e.ok_b.notna().sum()),
               "npv_a_within_pct": round(100 * e.ok_a.mean(), 1),
               "npv_b_within_pct": round(100 * e.ok_b.dropna().astype(bool).mean(), 1)}
    summary["passes"] = bool(summary["npv_a_within_pct"] >= 95 and summary["npv_b_within_pct"] >= 95)
    if write:
        e.to_csv(OUT / "hybrid_check.csv", index=False)
    return {"summary": summary, "frame": e, "table": table}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["check"])
    a = ap.parse_args(argv)
    t0 = time.time()
    if a.what == "check":
        r = check()
        print(json.dumps(r["summary"], indent=1), f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
