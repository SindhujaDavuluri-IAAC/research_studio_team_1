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
                            the legal route; the website says "shares set by the host-first rule"; a rule, not an assumption, 13 Dec 2026).
  --shares-from <summary>   reuse the shares of another run's fixed_share_summary.json (same
                            members), with its method and source: real shares are agreed BEFORE
                            the demand is known, so A160's low and high scenarios reuse the
                            shares frozen on the base scenario.

  --rule host_first_hourly  HOURLY coefficients set in advance (team decision, Breno, 4 Dec 2026): the host-first
                            rule above worked out separately for each day type (open / closed, from the host's
                            schedule, step05 owner_schedule.py, --host-kind) and each hour of the day: 2 x 24
                            columns of coefficients, each adding up to 1, frozen on the base scenario and repeated on
                            every day of that type. Night hours (no solar) give the host 1. Allowed by RD 244/2019
                            Anexo I as amended by Orden TED/1247/2021 (BOE-A-2021-18706, read 4 Dec 2026): the
                            coefficient beta_h,i "podra ser distinto para cada hora del periodo de facturacion",
                            adding up to 1 in every hour, agreed in advance, changeable at most every four months.
                            allocation_method "hourly_coefficients"; this is our proposed table, not a signed
                            agreement. Writes hourly_coefficients.csv (day_type, hour, one column per member) next to
                            the summary. The distributor's file is a .txt (CAU_year.txt; CUPS;hour 1-8760;coefficient)
                            that we do not write: we have no CUPS.

NO MEMBER CAP on the legal route (4 Dec 2026): the law sets none (CEP9 has 34 members). With
  --grow-until 0.05 and --rule host_first, guests are added in the order of --neighbours-dir's list (step 07
  --shortlist 0 --rank fit: best fit first) until the solar sent to the grid (every member's unused share) is
  under 5% of the generation, or the guests run out. The 5% is an ASSUMPTION (SOURCES.md). With --shares-from,
  only the frozen run's members are read from --neighbours-dir.

Writes fixed_share_summary.json in --out.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from step04_read_host_demand.host_table import read_host_table
from step05_forecast_demand.baseline_profiles import local_hours
from step06_prices_and_battery.prices import check_clock, read_solar_year_prices
from step07_share_energy.agreed_shares import TAX_FACTOR, parse_shares
from step07_share_energy.allocation import account, check
from step07_share_energy.battery_agent import GUEST_DISCOUNT, PRICE_YEARS
from step07_share_energy.candidates import MAX_DISTANCE_M, read_demand
from step02_pv_capacity.roof_source import roof_source_of_host

VERIFIED = "verified_fixed_coefficients"
ASSUMED = "assumed_fixed_coefficients"
HOURLY = "hourly_coefficients"
HOURLY_LABEL = ("Hourly coefficients set in advance (allowed by RD 244/2019 + Orden TED/1247/2021; "
                "our proposed table, not a signed agreement)")
HOURLY_NOTE = ("ASSUMPTION (team decision, 4 Dec 2026): host-first rule worked out for each day type (open / closed "
               "day of the host's schedule) and hour; coefficients frozen in advance, each hour adding up to 1.")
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
    host = min(sunny[0] / total, 1.0)      # rounding can push it a hair above 1 when the host uses it all
    guests = sunny[1:]
    out = np.zeros(len(demands))
    if guests.sum() > 0:
        out[0] = host
        out[1:] = (1.0 - host) * guests / guests.sum()
    else:
        out[0] = 1.0
    return out


def host_first_hourly(gen, demands, day_type, hour):
    """Hourly coefficients: host_first() on the hours of each (day type, hour of day) slot.
    -> (table {day type: array [24, members]}, beta [members, hours]). Each hour adds up to 1."""
    gen = np.asarray(gen, dtype=float)
    demands = np.atleast_2d(np.asarray(demands, dtype=float))
    day_type, hour = np.asarray(day_type), np.asarray(hour)
    table = {}
    for t in sorted(set(day_type.tolist())):
        rows = np.zeros((24, len(demands)))
        for h in range(24):
            k = (day_type == t) & (hour == h)
            if gen[k].sum() > 0:
                rows[h] = host_first(gen[k], demands[:, k])
            else:
                rows[h, 0] = 1.0             # no solar in this slot: the host keeps the (zero) output
        table[t] = rows
    return table, expand(table, day_type, hour)


def expand(table, day_type, hour):
    """{day type: [24, members]} -> beta [members, hours] for these hours."""
    day_type, hour = np.asarray(day_type), np.asarray(hour)
    missing = set(day_type.tolist()) - set(table)
    if missing:
        raise ValueError(f"no coefficients for day types {sorted(missing)}")
    n = len(next(iter(table.values()))[0])
    beta = np.zeros((n, len(hour)))
    for t, rows in table.items():
        k = day_type == t
        beta[:, k] = np.asarray(rows, dtype=float)[hour[k]].T
    return beta


def grow_members(gen, demands, target, slots=None):
    """Legal route, no member cap: add guests in the given order (best fit first) until what goes to the grid
    (host's and guests' unused shares) is under target x generation, or the guests run out. Shares by the
    host-first rule each time (slots = (day_type, hour): the hourly version). demands[0] is the host.
    -> (number of guests kept, shares or beta, grid share)."""
    gen = np.asarray(gen, dtype=float)
    demands = np.atleast_2d(np.asarray(demands, dtype=float))
    total = gen.sum()
    for k in range(len(demands)):
        shares = host_first(gen, demands[:k + 1]) if slots is None else host_first_hourly(gen, demands[:k + 1], *slots)[1]
        _, _, excess = flows(gen, demands[:k + 1], shares)
        left = float(excess.sum()) / total
        if left < target:
            break
    return k, shares, left


TOP_N = 5                # ASSUMPTION (team decision, Breno, 4 Dec 2026): at most 5 partners chosen and shown
MIN_GAIN_KWH = 250.0     # ASSUMPTION (team decision, Breno, 4 Dec 2026): stop when the best next partner adds < 250 kWh a year


def _community(gen, demands, slots, idx):
    """Hourly host-first coefficients worked out for the members idx (0 = host) -> (used, excess), each [members, hours]."""
    _, beta = host_first_hourly(gen, demands[idx], *slots)
    _, used, excess = flows(gen, demands[idx], beta)
    return used, excess


def greedy_partners(gen, demands, slots, distances, top=TOP_N, min_gain=MIN_GAIN_KWH, fill=False):
    """Hourly route partner search (4 Dec 2026): start from the host alone and repeatedly add the neighbour that
    raises the solar used (host + guests, kWh a year, hourly coefficients worked out again each time) the most,
    until `top` are chosen or the best one adds less than `min_gain` kWh. Ties (same whole kWh) go to the closer one.
    fill (7 Dec 2026, the website's choice list): never stop at min_gain, keep adding the next best until `top` are
    chosen or the candidates run out (a partner adding 0 kWh is still listed); see default_size() for the default.
    demands[0] is the host; distances[i] is guest i's (demands row i + 1).
    -> (chosen guest indices 0.. in the order added, kWh each one added, kWh every guest absorbs alone with the host)."""
    gen = np.asarray(gen, dtype=float)
    demands = np.atleast_2d(np.asarray(demands, dtype=float))
    used_now = float(np.minimum(demands[0], gen).sum())     # host alone takes all the solar it can use
    chosen, added, solo = [], [], None
    while len(chosen) < top:
        gains = {}
        for i in range(len(demands) - 1):
            if i not in chosen:
                used, _ = _community(gen, demands, slots, [0] + [c + 1 for c in chosen] + [i + 1])
                gains[i] = float(used.sum()) - used_now
        if solo is None:
            solo = [gains[i] for i in range(len(demands) - 1)]
        if not gains:
            break
        best = min(gains, key=lambda i: (-round(gains[i]), distances[i]))
        if gains[best] < min_gain and not fill:
            break
        chosen.append(best)
        added.append(gains[best])
        used_now += gains[best]
    return chosen, added, solo or []


def default_size(added, min_gain=MIN_GAIN_KWH):
    """The default community (7 Dec 2026): where the greedy search would stop with the min_gain rule, i.e. the number
    of partners before the first one that adds under min_gain kWh a year (ASSUMPTION, unchanged)."""
    return next((n for n, a in enumerate(added) if a < min_gain), len(added))


def subsets(gen, demands, slots, chosen, pvpc=None, guest_price=1.0):
    """Every non-empty subset of the chosen partners (31 for 5; no local search), each with its own hourly
    coefficients. -> [{members (guest indices), n, shared_kwh, host_used_kwh, to_grid_kwh, owner_sales_eur,
    guests_saving_eur}] (money at the pvpc prices given)."""
    from itertools import combinations
    demands = np.atleast_2d(np.asarray(demands, dtype=float))
    out = []
    for n in range(1, len(chosen) + 1):
        for sub in combinations(chosen, n):
            used, excess = _community(gen, demands, slots, [0] + [c + 1 for c in sub])
            row = {"members": list(sub), "n": n, "shared_kwh": round(float(used[1:].sum())),
                   "host_used_kwh": round(float(used[0].sum())), "to_grid_kwh": round(float(excess.sum()))}
            if pvpc is not None:
                value = float((used[1:] * np.asarray(pvpc)).sum())
                row["owner_sales_eur"] = round(guest_price * value)
                row["guests_saving_eur"] = round((1.0 - guest_price) * value)
                row["guests_saving_with_taxes_eur"] = round((1.0 - guest_price) * value * TAX_FACTOR)   # 8 Dec 2026
            out.append(row)
    return out


PARTNER_SUBSETS = "partner_subsets.json"
SUBSET_NOTE = ("Removed partners are not replaced; the search only ranks the top 5 (ASSUMPTION). Each subset's coefficients "
               "follow this route's own rule, worked out on the base scenario and frozen for low and high.")


def subset_key(members):
    """The website's key of a set of partners: the sorted building ids joined with '|' ('' = nobody)."""
    return "|".join(sorted(members))


def partner_subsets(gen, demands, ids, top, slots, sy, months, guest_price, dwellings=None, frozen=None):
    """The owner removes some of the top partners on the website (7 Dec 2026): for every subset of `top` (2^len(top),
    the empty one included) this run's members minus the top partners left out, with coefficients by this route's own
    rule (slots None: host_first fixed shares; else host_first_hourly), or frozen[key] from the base scenario's run.
    Members outside `top` (the fixed route's grown members) always stay. Nobody replaces a removed partner.
    -> ({key: entry}, {key: coefficients to freeze}). entry: members (guest ids), n, the kWh and EUR the Sharing tab
    shows (typical-year prices), per_building as in the summary, and price_years (money rows for step 08)."""
    from itertools import combinations
    demands = np.atleast_2d(np.asarray(demands, dtype=float))
    if len(ids) != len(demands):
        raise ValueError(f"{len(ids)} member ids for {len(demands)} demand rows")
    out, coefs = {}, {}
    for n in range(len(top) + 1):
        for sub in combinations(top, n):
            key = subset_key(sub)
            keep = [0] + [k for k, i in enumerate(ids) if k and (i not in top or i in sub)]
            mids, dem = [ids[k] for k in keep], demands[keep]
            fz = (frozen or {}).get(key)
            if fz is not None and slots is not None:
                shares = expand(table_from_json(fz, mids), *slots)
            elif fz is not None:
                shares = np.array([fz[i] for i in mids], dtype=float)
            elif slots is not None:
                table, shares = host_first_hourly(gen, dem, *slots)
                fz = table_json(table, mids)
            else:
                shares = host_first(gen, dem) if len(mids) > 1 else np.array([1.0])
                fz = {i: float(s) for i, s in zip(mids, shares)}
            coefs[key] = fz
            years = {str(y): money(gen, dem, shares, sy["pvpc"][y], sy["spot"][y], months, guest_price, mids, dwellings)
                     for y in PRICE_YEARS}
            typ = years["typical"]
            per = typ["per_building"]
            if slots is not None:
                _, used, _ = flows(gen, dem, shares)
                for k, i in enumerate(mids):
                    per[i]["used_kwh_by_day_type"] = {t: round(float(used[k][slots[0] == t].sum())) for t in ("open", "closed")}
                    per[i]["own_use_covered_share"] = round(per[i]["used_kwh"] / per[i]["use_kwh"], 4) if per[i]["use_kwh"] else None
            guests = [i for i in mids if i != "host"]
            out[key] = {"members": guests, "removed": [i for i in top if i not in sub], "n": len(guests),
                        "shared_kwh": sum(per[i]["used_kwh"] for i in guests), "host_used_kwh": per["host"]["used_kwh"],
                        "to_grid_kwh": typ["generated_kwh"] - typ["used_by_buildings_kwh"],
                        "used_share": typ["used_share"],
                        "owner_sales_eur": round(typ["owner_sales_to_guests_eur"]),
                        "guests_saving_eur": sum(per[i]["saving_eur"] for i in guests),
                        "guests_saving_with_taxes_eur": sum(per[i]["saving_with_taxes_eur"] for i in guests),   # 8 Dec 2026
                        "per_building": per,
                        "price_years": {y: {k: v for k, v in r.items() if k != "per_building"} for y, r in years.items()}}
    return out, coefs


def top_partners(summary):
    """The partners the owner can click on the website (7 Dec 2026): the whole choice list, community.ranking (up to
    the top 5, past the default community too). [] if none or from the earlier ranking rule."""
    c = (summary or {}).get("community") or {}
    if c.get("min_gain_kwh") is None:       # the earlier ranking rule: not the top-5 search
        return []
    return [r["building_id"] for r in (c.get("ranking") or [])]


def flows(gen, demands, shares):
    """Fixed shares (one per member) or hourly coefficients ([members, hours]) -> (allocated, used, excess),
    each [members, hours]. Raises on bad shares."""
    gen = np.asarray(gen, dtype=float)
    demands = np.asarray(demands, dtype=float)
    shares = np.asarray(shares, dtype=float)
    if shares.ndim == 2:
        if shares.shape != demands.shape or demands.shape[1] != len(gen):
            raise ValueError("hourly coefficients: one row per member and one column per hour")
        if not np.isfinite(shares).all() or (shares < 0).any() or not np.allclose(shares.sum(0), 1.0, atol=1e-9):
            raise ValueError("hourly coefficients must be at least 0 and add up to 1 in every hour")
        beta = shares
    elif shares.ndim != 1 or demands.shape != (len(shares), len(gen)):
        raise ValueError("one share per member, and one demand row per member over the same hours")
    elif not np.isfinite(shares).all() or (shares < 0).any() or not np.isclose(shares.sum(), 1.0, atol=1e-9):
        raise ValueError(f"shares must be at least 0 and add up to 1 (they add up to {shares.sum():.6f})")
    else:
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
        # hourly coefficients: "share" = the member's part of the year's solar (allocated / generated)
        share = float(shares[k]) if np.ndim(shares) == 1 else float(allocated[k].sum() / total) if total else 0.0
        row = {"share": round(share, 4), "use_kwh": round(float(np.sum(demands[k]))),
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
    if method not in (VERIFIED, ASSUMED, UNSOURCED, HOURLY) or (method == VERIFIED and not source):
        raise ValueError(f"allocation method {method!r} needs a source for verified shares")
    return {"allocation_method": method, "shares_source": source, "share_rule": rule,
            "shares_frozen_from": frozen_from,
            "shares": {i: float(s) for i, s in zip(ids, shares)} if np.ndim(shares) == 1 else
                      {i: years["typical"]["without_battery"]["per_building"][i]["share"] for i in ids},
            "buildings": list(ids),
            "guest_price_share_of_grid": guest_price, "guest_discount": round(1.0 - guest_price, 6),
            "battery_kwh": 0.0, "sizing_with_guests": [], "price_years": years,
            "note": ("Fixed shares every hour" if np.ndim(shares) == 1 else
                     "Hourly coefficients set in advance (one table per day type, frozen)") +
                    "; no battery (no B+C on the legal route). "
                    "A guest's unused share is credited on its own bill, not the owner's (ASSUMPTION)."}


def _distances(neighbours_dir, ids):
    """{building_id: (distance_m, use_type)} from step 07 candidates' shortlist.csv."""
    out = {}
    with open(Path(neighbours_dir) / "shortlist.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["building_id"]] = (float(r.get("distance_m") or 0), r.get("use_type") or "")
    return {i: out.get(i, (0.0, "")) for i in ids}


def search_partners(gen, demands, slots, ids, neighbours_dir, pvpc, guest_price, max_distance_m=MAX_DISTANCE_M):
    """The hourly route's partner search -> the summary's "community" block (and its printout): every neighbour within
    the distance limit counted; the choice list = the top TOP_N picked greedily without the min_gain stop (7 Dec 2026);
    the default community (default_n) = where the search stops with the min_gain rule; the 31 subsets of the list.
    Kept fields the website reads: ranking (building_id, use_type, distance_m, absorbed_alone_kwh), communities (the
    top 1 .. N, n-th at index n - 1), default_n, candidates."""
    dist = _distances(neighbours_dir, ids[1:])
    chosen, added, solo = greedy_partners(gen, demands, slots, [dist[i][0] for i in ids[1:]], fill=True)
    n0 = default_size(added)
    subs = subsets(gen, demands, slots, chosen, pvpc, guest_price)
    named = [dict(s, members=[ids[m + 1] for m in s["members"]]) for s in subs]
    comms = [next(dict(s) for s in named if s["members"] == [ids[c + 1] for c in chosen[:n]])
             for n in range(1, len(chosen) + 1)]
    used = _community(gen, demands, slots, [0] + [c + 1 for c in chosen])[0] if chosen else None
    ranking = []
    for r, c in enumerate(chosen):
        value = float((used[r + 1] * np.asarray(pvpc)).sum())
        # 8 Dec 2026: demand_kwh = the building's yearly electricity use (the website's "uses X kWh of electricity a
        # year"; used_kwh is the solar it uses with all listed partners in); joined_used_kwh = the solar it uses in the
        # community it joined (the top r + 1), for the website's "(lower: ...)" note
        joined = _community(gen, demands, slots, [0] + [cc + 1 for cc in chosen[:r + 1]])[0][r + 1]
        ranking.append({"rank": r + 1, "building_id": ids[c + 1], "use_type": dist[ids[c + 1]][1],
                        "distance_m": dist[ids[c + 1]][0], "absorbed_alone_kwh": round(solo[c]),
                        "added_kwh": round(added[r]), "used_kwh": round(float(used[r + 1].sum())),
                        "demand_kwh": round(float(demands[c + 1].sum())), "joined_used_kwh": round(float(joined.sum())),
                        "owner_sales_eur": round(guest_price * value), "guest_saving_eur": round((1.0 - guest_price) * value)})
    found = len(ids) - 1
    headline = f"{found} found within {max_distance_m:.0f} m · top {len(chosen)} listed · {n0} in the default community"
    print(headline)
    for x in ranking:
        print(f"  {x['rank']}. {x['building_id']} ({x['use_type'] or 'building'}), {x['distance_m']:.0f} m: "
              f"{x['used_kwh']:,} kWh used, owner sells EUR {x['owner_sales_eur']:,}, guest saves EUR {x['guest_saving_eur']:,} a year")
    return {"ranking": ranking, "communities": comms, "subsets": named, "default_n": n0,
            "candidates": found, "found": found, "max_distance_m": max_distance_m, "headline": headline,
            "top_n": TOP_N, "min_gain_kwh": MIN_GAIN_KWH,
            "rule": f"every neighbour within {max_distance_m:.0f} m counted; partners added greedily, each time the one "
                    f"that raises the solar used (host + guests, hourly coefficients) the most, until {TOP_N} are listed "
                    f"or the candidates run out (closer first on ties); the default community stops where the next adds "
                    f"under {MIN_GAIN_KWH:.0f} kWh a year (ASSUMPTION); all subsets of the list worked out (no local "
                    f"search). Money at typical-year PVPC."}


def table_json(table, ids):
    """{day type: [24, members]} -> {day type: {member: [24 coefficients]}} for the summary file."""
    return {t: {i: [round(float(x), 6) for x in np.asarray(rows)[:, k]] for k, i in enumerate(ids)}
            for t, rows in table.items()}


def table_from_json(tj, ids):
    """The frozen table back (stored to 6 decimals): each hour renormalised so it adds up to exactly 1."""
    out = {}
    for t, cols in tj.items():
        rows = np.array([cols[i] for i in ids], dtype=float).T
        out[t] = rows / rows.sum(1, keepdims=True)
    return out


def write_table_csv(path, table, ids):
    """hourly_coefficients.csv: day_type, hour (0-23, Barcelona time), one column per member; rows add up to 1."""
    lines = [",".join(["day_type", "hour"] + list(ids))]
    for t, rows in table.items():
        for h, r in enumerate(np.asarray(rows)):
            lines.append(",".join([t, str(h)] + [f"{x:.6f}" for x in r]))
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Step 07c: option B with fixed shares (legal route), for step 08")
    ap.add_argument("--host-dir", required=True, help="step 04's output folder")
    ap.add_argument("--neighbours-dir", required=True, help="step 07 candidates' output folder")
    ap.add_argument("--prices-dir", default="data/prices")
    how = ap.add_mutually_exclusive_group(required=True)
    how.add_argument("--shares", help="building_id=share pairs; members not listed split the rest")
    how.add_argument("--rule", choices=["host_first", "host_first_hourly"],
                     help="default rule where no agreement exists (ASSUMPTION); _hourly: coefficients per day type and hour")
    ap.add_argument("--host-kind", default="office", help="host schedule for the hourly day types (step05 owner_schedule)")
    how.add_argument("--shares-from", help="another run's fixed_share_summary.json: reuse its (frozen) shares")
    ap.add_argument("--shares-source", default="", help="where --shares come from (needed for the legal ROI)")
    ap.add_argument("--communities", action="store_true",
                    help="with --rule host_first_hourly: count every neighbour within the distance limit, pick up to 5 "
                         "partners greedily (each time the one that adds the most solar used; stop under 250 kWh a year; "
                         "closer first on ties), work out all 31 subsets of them and keep the 5 (ASSUMPTION)")
    ap.add_argument("--max-distance-m", type=float, default=MAX_DISTANCE_M,
                    help="the neighbours dir's search distance, for the 'found within' line (default 100)")
    ap.add_argument("--grow-until", type=float,
                    help="with --rule host_first: add guests (best fit first) until the solar sent to the grid is under "
                         "this share of the generation, e.g. 0.05 (ASSUMPTION); default: every listed guest")
    ap.add_argument("--guest-price", type=float, default=1.0 - GUEST_DISCOUNT,
                    help="share of the grid price guests pay (default 0.9; 0 = free, as CEP9 really does)")
    ap.add_argument("--partner-subsets",
                    help="for the website's 'remove a partner' clicks: 'self' (with --communities: this run's chosen "
                         "partners) or the hourly route's base fixed_share_summary.json (its chosen partners). Works out "
                         "every subset of them (this run's members minus the partners left out) and writes "
                         f"{PARTNER_SUBSETS}; with --shares-from, the base run's subset coefficients are reused (frozen)")
    ap.add_argument("--out", default="data/sharing/fixed")
    args = ap.parse_args()
    host = read_host_table(args.host_dir)
    others = read_demand(Path(args.neighbours_dir) / "demand_hourly.csv")
    every = dict(others)      # every neighbour: the choice list's partners past the default community, for the subsets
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
    hours, _, months = local_hours(host["times"])
    hourly = args.rule == "host_first_hourly" or bool(base and base.get("allocation_method") == HOURLY)
    slots = None
    if hourly:
        from step05_forecast_demand.owner_schedule import day_types, schedule_for
        slots = (day_types(host["times"], schedule_for(args.host_kind)), hours)
    table = None
    source, method, rule, frozen = args.shares_source, None, None, None
    grown = None
    if args.grow_until is not None and not args.rule:
        ap.error("--grow-until works with --rule host_first")
    ranking = None
    if args.communities and args.rule != "host_first_hourly":
        ap.error("--communities works with --rule host_first_hourly")
    if args.shares:
        shares = parse_shares(args.shares, ids)
    elif args.communities:
        ranking = search_partners(host["generation_kwh"], demands, slots, ids, args.neighbours_dir,
                                  sy["pvpc"]["typical"], args.guest_price, args.max_distance_m)
        keep = [0] + [ids.index(r["building_id"]) for r in ranking["ranking"][:ranking["default_n"]]]   # the default
        ids, demands = [ids[k] for k in keep], demands[keep]
        table, shares = host_first_hourly(host["generation_kwh"], demands, *slots)
        method, rule, source = HOURLY, "host_first_hourly", args.shares_source or HOURLY_NOTE
    elif args.rule and args.grow_until is not None:
        k, shares, left = grow_members(host["generation_kwh"], demands, args.grow_until, slots)
        grown = {"target_grid_share": args.grow_until, "candidates": len(ids) - 1, "kept": k,
                 "grid_share": round(left, 4), "order": "best fit first (step 07 --rank fit)",
                 "note": f"guests added until under {args.grow_until:.0%} of the solar goes to the grid, "
                         "or the candidates run out (ASSUMPTION; the law has no member cap)"}
        ids, demands = ids[:k + 1], demands[:k + 1]
        method, rule, source = ASSUMED, "host_first", source or HOST_FIRST_NOTE
        if hourly:
            table, shares = host_first_hourly(host["generation_kwh"], demands, *slots)
            method, rule, source = HOURLY, "host_first_hourly", args.shares_source or HOURLY_NOTE
    elif args.rule == "host_first_hourly":
        table, shares = host_first_hourly(host["generation_kwh"], demands, *slots)
        method, rule, source = HOURLY, "host_first_hourly", source or HOURLY_NOTE
    elif args.rule:
        shares, method, rule = host_first(host["generation_kwh"], demands), ASSUMED, "host_first"
        source = source or HOST_FIRST_NOTE
    else:
        if list(base["shares"]) != ids:
            raise SystemExit(f"--shares-from has members {list(base['shares'])}, this run has {ids}")
        if hourly:          # the frozen table, repeated on this run's days
            table = table_from_json(base["coefficients"]["table"], ids)
            shares = expand(table, *slots)
        else:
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
    res["community"] = ranking or (base or {}).get("community")
    if res["community"] is None and args.partner_subsets and args.partner_subsets != "self":
        # the fixed route gets the hourly route's choice list too (7 Dec 2026), so its partners can be clicked
        res["community"] = json.loads(Path(args.partner_subsets).read_text(encoding="utf-8")).get("community")
    if slots is not None:       # per member: kWh absorbed on open and closed days, share of its own use covered
        _, used, _ = flows(host["generation_kwh"], demands, shares)
        for y in res["price_years"].values():
            for k, i in enumerate(ids):
                row = y["without_battery"]["per_building"][i]
                row["used_kwh_by_day_type"] = {t: round(float(used[k][slots[0] == t].sum())) for t in ("open", "closed")}
                row["own_use_covered_share"] = round(row["used_kwh"] / row["use_kwh"], 4) if row["use_kwh"] else None
    if table is not None:
        res["coefficients"] = {"label": HOURLY_LABEL, "day_types": list(table), "host_kind": args.host_kind,
                               "hour_clock": "Barcelona local time, 0-23", "table": table_json(table, ids),
                               "legal_basis": "RD 244/2019 Anexo I as amended by Orden TED/1247/2021 (BOE-A-2021-18706)",
                               "txt_format_note": "The distributor's .txt (CAU_year.txt: CUPS;hour 1-8760;coefficient) is "
                                                  "not written: no CUPS. The CSV is our proposed table."}
        write_table_csv(out / "hourly_coefficients.csv", table, ids)
    if grown:
        print(f"Kept {grown['kept']} of {grown['candidates']} guests; {grown['grid_share']:.1%} of the solar goes to the grid")
    if args.partner_subsets:
        src = res if args.partner_subsets == "self" else json.loads(Path(args.partner_subsets).read_text(encoding="utf-8"))
        top = top_partners(src)
        frozen = None
        if base is not None:
            fp = Path(args.shares_from).parent / PARTNER_SUBSETS
            if not fp.exists():
                raise SystemExit(f"--partner-subsets with --shares-from needs {fp} (run the base scenario with it first)")
            fj = json.loads(fp.read_text(encoding="utf-8"))
            if fj["top"] != top:
                raise SystemExit(f"{fp} has top partners {fj['top']}, this run {top}")
            frozen = fj["coefficients"]
        sids, sdem = ids, demands
        extra = [i for i in top if i not in ids and i in every] if res["allocation_method"] == HOURLY else []
        if extra:     # hourly route: the choice list's partners outside the default community join their subsets
            sids, sdem = ids + extra, np.vstack([demands] + [every[i] for i in extra])
        subs, coefs = partner_subsets(host["generation_kwh"], sdem, sids, top, slots, sy, months, args.guest_price,
                                      dwellings, frozen)
        (out / PARTNER_SUBSETS).write_text(json.dumps({"top": top, "coefficients": coefs, "subsets": subs}),
                                           encoding="utf-8")
        res["partner_subsets"] = {"top": top, "note": SUBSET_NOTE, "frozen_from": str(args.shares_from) if frozen else None,
                                  "subsets": {k: {kk: vv for kk, vv in v.items() if kk != "price_years"}
                                              for k, v in subs.items()}}
        print(f"Partner subsets: {len(subs)} of top {len(top)} -> {out / PARTNER_SUBSETS}")
    (out / "fixed_share_summary.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    t = res["price_years"]["typical"]["without_battery"]
    print(f"Fixed shares ({res['allocation_method']}): {t['used_share']:.0%} of the solar used; "
          f"host excess {t['host_excess_kwh']:,} kWh, guests' excess {t['guests_excess_kwh']:,} kWh")
    print(f"  owner, typical-year prices: own use EUR {t['owner_host_saving_eur']:,.0f}, "
          f"guest sales EUR {t['owner_sales_to_guests_eur']:,.0f}")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
