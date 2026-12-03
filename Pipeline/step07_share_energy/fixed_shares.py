"""Step 07c: option B on the legal route, with FIXED shares, for step 08's ROI.

    python -m step07_share_energy.fixed_shares --host-dir data\\host\\cep9 ^
        --neighbours-dir data\\neighbours\\cep9 --prices-dir data\\prices ^
        --shares host=0.30,maria_espinalt=0.13,can_felipa=0.13,bombers_llevant=0.14,homes_30=0.30 ^
        --shares-source "CEP9, email from Cesar Ochoa, 27 Nov 2026" --out data\\sharing\\cep9_fixed

Why this exists. On the legal route (RD 244/2019 collective self-consumption) every member gets
a FIXED share of each hour's output. The battery agent (battery_agent.py) instead decides every
hour who gets the solar, as if the buildings were wired together. Step 08's roi.py therefore
refuses a legal-route ROI built on the battery agent's file. This step writes the same kind of
file from fixed shares, so options A, B, C and "CEP9 real terms" all rest on one energy rule:

  A    host share 1.0, no battery            (step 04 host_table.csv)
  C    host share 1.0, battery at the host   (step 06 battery_sizing.json)
  B    the agreed shares, guests pay --guest-price x PVPC       (this file)
  REF  the agreed shares, guests pay nothing                    (step 07 agreed_shares.py)

There is no B+C on the legal route (team decision, 2 Dec 2026: the research showed it does not
work well). On the wired route roi.py keeps the battery agent's B and B+C.

THE RULE, every hour h and member i (the host is member 0):
    allocated[i,h] = share[i] x G[h]
    used[i,h]      = min(allocated[i,h], D[i,h])
    excess[i,h]    = allocated[i,h] - used[i,h]           goes to the grid
Checks: shares >= 0 and add up to 1; used + excess = G in every hour.

THE OWNER'S MONEY (the owner is the host):
  own use       = host used kWh x PVPC of that hour
  guest sales   = --guest-price x guest used kWh x PVPC  (default 0.9: guests pay PVPC - 10%,
                  the same team choice as the battery agent)
  grid income   = only the HOST's excess, under step 08's monthly cap on the host's bill.
                  ASSUMPTION: a guest's excess is compensated on that guest's own bill, not the
                  owner's (as REF and research_fixed_comparison.py already assume).

WHERE THE SHARES COME FROM (exactly one of):
  --shares host=0.30,...    given shares, e.g. CEP9's agreed split. With --shares-source naming
                            where they come from: allocation_method "verified_fixed_coefficients";
                            without: "fixed_coefficients_unsourced", which roi.py refuses on the
                            legal route. "Verified" = sourced and fixed every hour; the energy is
                            still modelled.
  --rule host_first         no agreement exists (A160): the default rule, an ASSUMPTION
                            (team decision, 2 Dec 2026). The host's share is the part of the
                            solar it can use itself, sum_h min(D_host, G) / sum_h G; the rest is
                            split among the guests in proportion to their use in sunny hours,
                            sum_h min(D_guest, G) (night use can't take solar).
                            allocation_method "assumed_fixed_coefficients" (accepted by roi.py on
                            the legal route; the website says "assumed shares (host-first rule)").
  --shares-from <summary>   reuse the shares of another run's fixed_share_summary.json (same
                            members), with its method and source: real shares are agreed BEFORE
                            the demand is known, so A160's low and high scenarios reuse the
                            shares frozen on the base scenario.

NO MEMBER CAP on the legal route (4 Dec 2026): the law sets none (CEP9 has 34 members). With
  --grow-until 0.05 and --rule host_first, guests are added in the order of --neighbours-dir's list (step 07
  --shortlist 0 --rank fit: best fit first) until the solar sent to the grid (every member's unused share) is
  under 5% of the generation, or the guests run out. The 5% is an ASSUMPTION (SOURCES.md). With --shares-from,
  only the frozen run's members are read from --neighbours-dir.

Writes fixed_share_summary.json in --out.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from step04_read_host_demand.host_table import read_host_table
from step05_forecast_demand.baseline_profiles import local_hours
from step06_prices_and_battery.prices import check_clock, read_solar_year_prices
from step07_share_energy.agreed_shares import TAX_FACTOR, parse_shares
from step07_share_energy.allocation import account, check
from step07_share_energy.battery_agent import GUEST_DISCOUNT, PRICE_YEARS
from step07_share_energy.candidates import read_demand
from step02_pv_capacity.roof_source import roof_source_of_host

VERIFIED = "verified_fixed_coefficients"
ASSUMED = "assumed_fixed_coefficients"
UNSOURCED = "fixed_coefficients_unsourced"
HOST_FIRST_NOTE = ("ASSUMPTION (team decision, 2 Dec 2026): host-first rule. Host share = the part of the solar "
                   "the host can use itself; the rest split among the guests in proportion to their use in sunny hours.")


def host_first(gen, demands):
    """The host-first default shares: host = sum min(D_host, G) / sum G; guests split the rest in proportion
    to sum min(D_guest, G). If no guest uses any solar, the host keeps everything."""
    gen = np.asarray(gen, dtype=float)
    demands = np.atleast_2d(np.asarray(demands, dtype=float))
    total = gen.sum()
    if total <= 0:
        raise ValueError("no solar: shares can't be worked out")
    sunny = np.minimum(demands, gen[None, :]).sum(1)
    host = sunny[0] / total
    guests = sunny[1:]
    out = np.zeros(len(demands))
    if guests.sum() > 0:
        out[0] = host
        out[1:] = (1.0 - host) * guests / guests.sum()
    else:
        out[0] = 1.0
    return out


def grow_members(gen, demands, target):
    """Legal route, no member cap: add guests in the given order (best fit first) until what goes to the grid
    (host's and guests' unused shares) is under target x generation, or the guests run out. Shares by the
    host-first rule each time. demands[0] is the host. -> (number of guests kept, shares, grid share)."""
    gen = np.asarray(gen, dtype=float)
    demands = np.atleast_2d(np.asarray(demands, dtype=float))
    total = gen.sum()
    for k in range(len(demands)):
        shares = host_first(gen, demands[:k + 1])
        _, _, excess = flows(gen, demands[:k + 1], shares)
        left = float(excess.sum()) / total
        if left < target:
            break
    return k, shares, left


def flows(gen, demands, shares):
    """Fixed shares -> (allocated, used, excess), each [members, hours]. Raises on bad shares."""
    gen = np.asarray(gen, dtype=float)
    demands = np.asarray(demands, dtype=float)
    shares = np.asarray(shares, dtype=float)
    if shares.ndim != 1 or demands.shape != (len(shares), len(gen)):
        raise ValueError("one share per member, and one demand row per member over the same hours")
    if not np.isfinite(shares).all() or (shares < 0).any() or not np.isclose(shares.sum(), 1.0, atol=1e-9):
        raise ValueError(f"shares must be at least 0 and add up to 1 (they add up to {shares.sum():.6f})")
    beta = np.repeat(shares[:, None], len(gen), axis=1)
    check(beta, gen)
    allocated, used, excess = account(beta, gen, demands)
    if not np.allclose(used.sum(0) + excess.sum(0), gen, atol=1e-6, rtol=0):
        raise AssertionError("hourly generation not conserved")
    return allocated, used, excess


def money(gen, demands, shares, pvpc, spot, months, guest_price, ids, dwellings=None):
    """One price year -> a row in the same layout as the battery agent's "without_battery"
    (what roi.py reads), plus the kWh of each member and what it saves: the host every used kWh at
    PVPC, a guest (1 - guest_price) of it; "with taxes" x TAX_FACTOR (step 07 agreed_shares)."""
    pvpc, spot = np.asarray(pvpc, dtype=float), np.asarray(spot, dtype=float)
    months = np.asarray(months)
    allocated, used, excess = flows(gen, demands, shares)
    host_grid = np.asarray(demands, dtype=float)[0] - used[0]
    monthly = {"export_kwh": [], "export_spot_eur": [], "host_grid_kwh": [], "host_grid_eur": []}
    for m in range(1, 13):
        k = months == m
        monthly["export_kwh"].append(round(float(excess[0][k].sum()), 3))
        monthly["export_spot_eur"].append(round(float((excess[0][k] * spot[k]).sum()), 3))
        monthly["host_grid_kwh"].append(round(float(host_grid[k].sum()), 3))
        monthly["host_grid_eur"].append(round(float((host_grid[k] * pvpc[k]).sum()), 3))
    host_saving = float((used[0] * pvpc).sum())
    sales = float(guest_price * (used[1:] * pvpc).sum())
    total = float(np.sum(gen))
    per = {}
    for k, i in enumerate(ids):
        value = float((used[k] * pvpc).sum())
        saving = value if k == 0 else (1.0 - guest_price) * value
        row = {"share": round(float(shares[k]), 4), "use_kwh": round(float(np.sum(demands[k]))),
               "allocated_kwh": round(float(allocated[k].sum())), "used_kwh": round(float(used[k].sum())),
               "excess_kwh": round(float(excess[k].sum())), "saving_eur": round(saving),
               "saving_with_taxes_eur": round(saving * TAX_FACTOR)}
        n = (dwellings or {}).get(i)
        if n:
            row.update({"dwellings": n, "per_dwelling_used_kwh": round(row["used_kwh"] / n),
                        "per_dwelling_saving_eur": round(saving / n),
                        "per_dwelling_saving_with_taxes_eur": round(saving * TAX_FACTOR / n)})
        per[i] = row
    return {"monthly": monthly, "battery_kwh": 0.0, "cycles_per_year": 0.0,
            "generated_kwh": round(total), "used_by_buildings_kwh": round(float(used.sum())),
            "used_share": round(float(used.sum()) / total, 3) if total else 0.0,
            "host_excess_kwh": round(float(excess[0].sum())),
            "guests_excess_kwh": round(float(excess[1:].sum())),
            "owner_host_saving_eur": round(host_saving, 2), "owner_sales_to_guests_eur": round(sales, 2),
            "per_building": per}


def run(gen, ids, demands, shares, sy, months, guest_price, shares_source="", method=None, rule=None,
        frozen_from=None, dwellings=None):
    """-> the fixed_share_summary.json dict, for every price year step 06 saved.
    method: None = verified if shares_source else unsourced; or ASSUMED (rule-based shares)."""
    if not 0 <= guest_price <= 1:
        raise ValueError("guest price must be between 0 (free) and 1 (full grid price)")
    years = {}
    for y in PRICE_YEARS:
        row = money(gen, demands, shares, sy["pvpc"][y], sy["spot"][y], months, guest_price, ids, dwellings)
        years[str(y)] = {"without_battery": row}
    source = (shares_source or "").strip()
    if method is None:
        method = VERIFIED if source else UNSOURCED
    if method not in (VERIFIED, ASSUMED, UNSOURCED) or (method == VERIFIED and not source):
        raise ValueError(f"allocation method {method!r} needs a source for verified shares")
    return {"allocation_method": method, "shares_source": source, "share_rule": rule,
            "shares_frozen_from": frozen_from,
            "shares": {i: float(s) for i, s in zip(ids, shares)}, "buildings": list(ids),
            "guest_price_share_of_grid": guest_price, "guest_discount": round(1.0 - guest_price, 6),
            "battery_kwh": 0.0, "sizing_with_guests": [], "price_years": years,
            "note": "Fixed shares every hour; no battery (no B+C on the legal route). "
                    "A guest's unused share is credited on its own bill, not the owner's (ASSUMPTION)."}


def main():
    ap = argparse.ArgumentParser(description="Step 07c: option B with fixed shares (legal route), for step 08")
    ap.add_argument("--host-dir", required=True, help="step 04's output folder")
    ap.add_argument("--neighbours-dir", required=True, help="step 07 candidates' output folder")
    ap.add_argument("--prices-dir", default="data/prices")
    how = ap.add_mutually_exclusive_group(required=True)
    how.add_argument("--shares", help="building_id=share pairs; members not listed split the rest")
    how.add_argument("--rule", choices=["host_first"], help="default rule where no agreement exists (ASSUMPTION)")
    how.add_argument("--shares-from", help="another run's fixed_share_summary.json: reuse its (frozen) shares")
    ap.add_argument("--shares-source", default="", help="where --shares come from (needed for the legal ROI)")
    ap.add_argument("--grow-until", type=float,
                    help="with --rule host_first: add guests (best fit first) until the solar sent to the grid is under "
                         "this share of the generation, e.g. 0.05 (ASSUMPTION); default: every listed guest")
    ap.add_argument("--guest-price", type=float, default=1.0 - GUEST_DISCOUNT,
                    help="share of the grid price guests pay (default 0.9; 0 = free, as CEP9 really does)")
    ap.add_argument("--out", default="data/sharing/fixed")
    args = ap.parse_args()
    host = read_host_table(args.host_dir)
    others = read_demand(Path(args.neighbours_dir) / "demand_hourly.csv")
    base = json.loads(Path(args.shares_from).read_text(encoding="utf-8")) if args.shares_from else None
    if base is not None:      # the frozen run's members only (the legal list may hold more candidates)
        missing = [i for i in base["shares"] if i != "host" and i not in others]
        if missing:
            raise SystemExit(f"--shares-from members {missing} are not in {args.neighbours_dir}")
        others = {i: others[i] for i in base["shares"] if i != "host"}
    ids = ["host"] + list(others)
    demands = np.vstack([host["host_demand_kwh"]] + [others[i] for i in others])
    sy = read_solar_year_prices(Path(args.prices_dir) / "prices_hourly_solar_year.csv")
    check_clock(sy, host["times"], f"{args.prices_dir}/prices_hourly_solar_year.csv")
    _, _, months = local_hours(host["times"])
    source, method, rule, frozen = args.shares_source, None, None, None
    grown = None
    if args.grow_until is not None and not args.rule:
        ap.error("--grow-until works with --rule host_first")
    if args.shares:
        shares = parse_shares(args.shares, ids)
    elif args.rule and args.grow_until is not None:
        k, shares, left = grow_members(host["generation_kwh"], demands, args.grow_until)
        grown = {"target_grid_share": args.grow_until, "candidates": len(ids) - 1, "kept": k,
                 "grid_share": round(left, 4), "order": "best fit first (step 07 --rank fit)",
                 "note": f"guests added until under {args.grow_until:.0%} of the solar goes to the grid, "
                         "or the candidates run out (ASSUMPTION; the law has no member cap)"}
        ids, demands = ids[:k + 1], demands[:k + 1]
        method, rule, source = ASSUMED, "host_first", source or HOST_FIRST_NOTE
    elif args.rule:
        shares, method, rule = host_first(host["generation_kwh"], demands), ASSUMED, "host_first"
        source = source or HOST_FIRST_NOTE
    else:
        if list(base["shares"]) != ids:
            raise SystemExit(f"--shares-from has members {list(base['shares'])}, this run has {ids}")
        shares = np.array([base["shares"][i] for i in ids])
        method, rule, source = base["allocation_method"], base.get("share_rule"), base.get("shares_source", "")
        frozen = str(args.shares_from)
    geo = Path(args.neighbours_dir) / "candidate_buildings.geojson"
    dwellings = {}
    if geo.exists():
        for f in json.loads(geo.read_text(encoding="utf-8"))["features"]:
            v = f["properties"].get("dwellings")
            if v not in (None, "", 0, "0", "None"):
                dwellings[f["properties"]["building_id"]] = int(float(v))
    res = run(host["generation_kwh"], ids, demands, shares, sy, months, args.guest_price, source, method, rule,
              frozen, dwellings)
    print("Shares: " + ", ".join(f"{i} {s:.4f}" for i, s in res["shares"].items()))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    res["roof_source"] = roof_source_of_host(args.host_dir)
    res["members_grown"] = grown or (base or {}).get("members_grown")
    if grown:
        print(f"Kept {grown['kept']} of {grown['candidates']} guests; {grown['grid_share']:.1%} of the solar goes to the grid")
    (out / "fixed_share_summary.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    t = res["price_years"]["typical"]["without_battery"]
    print(f"Fixed shares ({res['allocation_method']}): {t['used_share']:.0%} of the solar used; "
          f"host excess {t['host_excess_kwh']:,} kWh, guests' excess {t['guests_excess_kwh']:,} kWh")
    print(f"  owner, typical-year prices: own use EUR {t['owner_host_saving_eur']:,.0f}, "
          f"guest sales EUR {t['owner_sales_to_guests_eur']:,.0f}")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
