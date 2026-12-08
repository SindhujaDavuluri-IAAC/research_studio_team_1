"""Step 09: hourly production, demand and spare solar for the worked examples' Sharing-tab charts (6 Dec 2026).

    py -m step09_publish_report.export_hourly            # every building with "showcase": true
    py -m step09_publish_report.export_hourly --only p180

For each building with "showcase": true in examples/properties.json (read here, never a fixed list) this writes
UI/data/hourly/<id>.json, read by the website only when the Sharing tab is opened, and adds one NEW field to the
building's entry in UI/data/buildings.json ("hourly": "hourly/<id>.json", or null with "hourly_missing": the reason).
No field is renamed or removed (the website is edited in parallel).

Nothing is simulated here. The numbers are the step 04 host tables (data/host/<tag>_<scenario>/host_table.csv),
which hold step 03's hourly solar and step 05's hourly host demand on one UTC calendar:
  production_kwh       generation_kwh, 8,760 hours (the same in every demand scenario)
  demand_kwh[s]        host_demand_kwh for the low, base and high demand scenarios: the host's whole hourly demand
                       from step 05 (night hours included), drawn as "Host consumption"; each representative day is
                       checked against the mean of step 05's demand_hourly.csv over the same dates
  spare_kwh[s]         max(production - demand[s], 0)
  hourly_host_used_kwh[s]  solar the host uses itself under its step 7 sharing result (default route)
  hourly_shared_kwh[s]     solar its sharing partners use, summed over them (default route, default partners)
Values are rounded to 0.1 kWh; spare is worked out before rounding, then rounded. The two sharing series are
rounded so that every hour keeps used by host <= production and shared <= production - used by host.

Sharing (7 Dec 2026): step 7 writes no hourly flows, only its summary (members, frozen coefficients) and the
inputs it read, so the hours are worked out again here with step 7's own functions (fixed_shares.flows / expand)
on the same inputs, and kept only if they give step 7's yearly kWh for every member (within 1 kWh):
  worked examples  data/sharing/<tag>_<s>_hourly/fixed_share_summary.json, the default route (legal, hourly
                   coefficients, closed at weekends) with its default partners (all the chosen ones), guest
                   demand from data/neighbours/<tag>_base_legal, as run_all_properties.py runs step 7.
  CEP9             its real fixed split (shares as published in UI/data/site_data.json "agreed", from
                   step07 agreed_shares.py), guest demand from data/neighbours/cep9.
A step 7 result from before the 4 Dec 2026 changes is not exported (the chart says "Sharing not rerun yet"):
no hourly coefficients, no top-5 partner rule in its partner search, or a money step whose export price is not
costs.csv's grid_compensation_eur_per_kwh (0.05 since 4 Dec).

Which run: the building's main layout (data/run_all/status.json main_layout; the other 3 are under layouts[k], see
below) and its default schedule (UI/data/<id>_case.json default_schedule: "closed_weekends" -> the "__closed" tags).
CEP9 is the actual case study (real published case, never rerun): its existing step 04 run data/host/cep9, the
installed array, school proxy demand, base scenario only, on the 2023 calendar its typical solar year was laid on.

Partners' hourly demand (7 Dec 2026), for the Sharing tab's purple line "Sharing partners' consumption": step 7's
guest demand file data/neighbours/<tag>_base_legal/demand_hourly.csv (the one sharing_hours reads; the same in every
host demand scenario), for every partner the website can show (UI/data/<id>_case.json, default schedule and main
layout: the members of each route and each community size of the N slider):
  days[k].partner_demand_kwh[id]   one 24-hour series per partner and representative day, so the browser re-sums
                                   them when the N slider or the route changes (a full year per partner would be
                                   up to 48 x 8,760 values, about 2 MB, for a chart that shows one day)
  partners_default[s]              the default route's default partners
  partners_demand_kwh[s]           their summed demand, 8,760 hours (UTC, as the other series)
  days[k].partners_demand_kwh[s]   the same sum on the day's 24 Barcelona clock hours
CEP9 (7 Dec 2026, was its site_data.json summer/winter days): the same fields from its step 7 guest demand file
data/neighbours/cep9/demand_hourly.csv (2023 calendar, the file sharing_hours reads), for its real members
(site_data.json agreed.per_building), base scenario only, so its day charts use the same three days as the others.

CEP9's other layouts (7 Dec 2026), for the Energy to spare tab: layouts[k] for 540_neat, 540_max, 420_neat, 420_max =
step 03's hourly solar of that layout on CEP9's roof (data/pv/cep9_institut_blocks_hourly_<k>.csv, the run whose yearly
kWh are the layout figures in UI/data/site_data.json roof.variants; checked to 1 kWh) with the same host demand as
"As installed" (school proxy profile, base): production_kwh, totals, spare_kwh and the days. The top level stays
"As installed". Low and high demand are not added: step 05's CEP9 size cases are GoiEner profiles on the 2025
calendar, not the school proxy profile on the 2023 calendar the solar is laid on, so they would not pair hour by hour.

The worked examples' other layouts (7 Dec 2026), for the Energy to spare tab: layouts[k] for each of 540_neat,
540_max, 420_neat, 420_max that is not the main layout = step 03's hourly solar of that layout
(<pv>_hourly_<k>.csv, pv = properties.json "pv" or data/pv/<id>_blocks) put on the host table's UTC hours by step 04's
replay rule (step04 research_solar_replay: the 2023 value at the same UTC month, day, hour and minute), with the
same low / base / high host demand as the main layout. Checked: the rule gives the host table's own solar back for the
main layout (to 0.01 kWh an hour), and each layout's year is its kWh in the Roof table (UI/data/<map> layouts, 1 kWh).
Where steps 04-08 were also run per layout (data/host/<id>__<k>__closed_<s>) they hold the same hours (tests).

Day charts (days[k], 8 Dec 2026, were single dates): each of the three days is the hourly AVERAGE over every matching
local date (days_of: May Monday-Friday except 1 May, May Saturday-Sunday, August Monday-Friday except 15 August), so a
passing cloud of one date of the PVGIS typical year no longer shows as a dip. Fields: label, day ("Average of 21 open
weekdays, May 2025"), date (the first date, kept for older readers), dates (all of them, ISO) and n_days.

A building whose host tables are missing gets no file and is listed as "Not run yet" (no data is invented).
"""
import argparse
import csv
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from step09_publish_report.site_views import COLOUR_KWH, MADRID, local_parts

HERE = Path(__file__).resolve().parents[1]
CONFIG = HERE / "examples" / "properties.json"
WEB = HERE.parent / "UI" / "data"
SCENARIOS = ("low", "base", "high")
LAYOUTS = ("540_neat", "540_max", "420_neat", "420_max")      # as run_all_properties.LAYOUTS
# Panel orientation South (7 Dec 2026, worked examples only): step 03 --south-tilts, <pv>_south_hourly_<k>.csv, listed
# under layouts["<k>_south"] when the owner file (step09 add_south) has that layout; layout_order_south lists them
SOUTH = "_south"
SOUTH_LAYOUTS = tuple(k + SOUTH for k in LAYOUTS)


def pv_path(stem, k):
    """Step 03's hourly solar of layout k (East-West: <stem>_hourly_<k>.csv; South: <stem>_south_hourly_<k>.csv)."""
    return Path(f"{stem}_south_hourly_{k[:-len(SOUTH)]}.csv") if k.endswith(SOUTH) else Path(f"{stem}_hourly_{k}.csv")


def owner_layouts(pid, web):
    """{layout: owner-view layout} from UI/data/<id>_owner.json (the Roof tab's numbers)."""
    entry = next((b for b in json.loads((web / "buildings.json").read_text(encoding="utf-8"))["buildings"]
                  if b["id"] == pid), None) if (web / "buildings.json").exists() else None
    path = web / (entry.get("map") or f"{pid}_owner.json") if entry else web / f"{pid}_owner.json"
    return json.loads(path.read_text(encoding="utf-8")).get("layouts", {}) if path.exists() else {}
SCHEDULE_SUFFIX = {"typical": "", "closed_weekends": "__closed"}
SCHEDULE_TEXT = {"typical": "typical schedule", "closed_weekends": "closed at weekends"}
# Representative days (ASSUMPTION, display choice; averages since 8 Dec 2026, were single dates from 6 Dec 2026):
# each day chart is the hourly AVERAGE of every matching local date, because one date of the PVGIS typical year is
# one real day of weather and carries its passing clouds (e.g. 21 May at 10:00: G(h) = 100 W/m2 between 286 and 742).
#   open_weekday    every Monday-Friday of May except the public holiday
#   closed_weekend  every Saturday and Sunday of May
#   august          every Monday-Friday of August except the public holiday (summer, schools shut)
# ASSUMPTION: the holidays left out are Spain's national holidays in those months, 1 May and 15 August.
DAYS = (("open_weekday", "Open weekday", 5, "open_weekday"), ("closed_weekend", "Closed weekend day", 5, "closed_weekend"),
        ("august", "August weekday", 8, "august"))
HOLIDAYS = ((5, 1), (8, 15))
DAY_TEXT = {"open_weekday": "open weekdays", "closed_weekend": "weekend days", "august": "weekdays"}
SYNTHETIC = "modelled from synthetic demand"
ACTUAL = "installed panels; demand modelled (school proxy profile), not metered"


def read_table(path):
    """host_table.csv -> (UTC times as datetime64[m], generation, host demand)."""
    t, g, d = [], [], []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t.append(r["timestamp_utc"].rstrip("Z")); g.append(float(r["generation_kwh"])); d.append(float(r["host_demand_kwh"]))
    return np.array(t, dtype="datetime64[m]"), np.array(g), np.array(d)


def spare(production, demand):
    return np.maximum(np.asarray(production, float) - np.asarray(demand, float), 0.0)


def r1(a):
    return [round(float(v), 1) for v in a]


def dst_change(day):
    """True when Barcelona's clock changes on this local date (its two midnights have different UTC offsets)."""
    off = lambda d: datetime(d.year, d.month, d.day, tzinfo=MADRID).utcoffset()
    return off(day) != off(day + timedelta(days=1))


def days_of(year, month, kind):
    """The local dates averaged for one day chart (see DAYS): kind open_weekday / august = Monday-Friday except the
    holidays in HOLIDAYS, closed_weekend = Saturday and Sunday."""
    d, out = date(year, month, 1), []
    while d.month == month:
        weekend = d.weekday() >= 5
        if (weekend if kind == "closed_weekend" else not weekend and (d.month, d.day) not in HOLIDAYS):
            out.append(d)
        d += timedelta(days=1)
    assert not any(dst_change(x) for x in out), f"{kind} {year}-{month:02d}: a chosen date is a clock-change day"
    return out


def day_fields(year, month, kind, label):
    """The day's text fields: label, date (the first date), dates, n_days and day ("Average of 21 open weekdays, ...")."""
    ds = days_of(year, month, kind)
    return ds, {"label": label, "date": ds[0].isoformat(), "dates": [x.isoformat() for x in ds], "n_days": len(ds),
                "day": f"Average of {len(ds)} {DAY_TEXT[kind]}, {ds[0]:%B} {year}"}


def local_day(times, dates, hours, series, day):
    """The 24 local clock hours of one local date (0 where a clock hour has no UTC hour)."""
    out = [0.0] * 24
    for i, (d, h) in enumerate(zip(dates, hours)):
        if d == day:
            out[h] += float(series[i])
    return out


def local_avg(times, dates, hours, series, day_list):
    """The 24 local clock hours averaged over the local dates in day_list (element-wise mean of local_day)."""
    days = list(day_list)
    return list(np.mean([local_day(times, dates, hours, series, d) for d in days], axis=0))


def step05_day_kwh(host_dir, day):
    """Host demand of one local date (or the mean over a list of dates) summed straight from step 05's file
    (demand_hourly.csv, consumed_kwh), the file step 04 copied into its run folder, to check the plotted day against."""
    from step09_publish_report.site_views import local_parts as parts
    t, v = [], []
    with open(Path(host_dir) / "demand_hourly.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t.append(r["timestamp_utc"].rstrip("Z")); v.append(float(r["consumed_kwh"]))
    dates, _, _, _ = parts(np.array(t, dtype="datetime64[m]"))
    want = list(day) if isinstance(day, (list, tuple)) else [day]
    return float(np.mean([sum(x for d, x in zip(dates, v) if d == w) for w in want]))


def utc_offsets(times):
    """Run-length list [[first hour index, UTC offset in hours], ...] so the browser can place each UTC hour on
    the Barcelona clock (Europe/Madrid, with summer time) without a time-zone library."""
    out = []
    for i, t in enumerate(times):
        off = datetime.fromisoformat(str(t)).replace(tzinfo=timezone.utc).astimezone(MADRID).utcoffset()
        h = int(off.total_seconds() // 3600)
        if not out or out[-1][1] != h:
            out.append([i, h])
    return out


def colour_steps(peak):
    """4 round kWh steps for the spare heatmap, up to about 3/4 of the building's largest spare hour (display choice:
    the CEP9 chart's fixed 0/10/20/30 would show bigger roofs as one colour)."""
    if peak <= 0:
        return [0, 1, 2, 3]
    raw = peak * 0.75 / 3
    p = 10 ** np.floor(np.log10(raw))
    step = next(s * p for s in (1, 2, 2.5, 5, 10) if s * p >= raw)
    step = int(step) if step >= 1 else float(step)
    return [0, step, 2 * step, 3 * step]


def tenths(production, host_used, shared):
    """Round to 0.1 kWh keeping, every hour, host_used <= production and shared <= production - host_used."""
    hu, sh = np.asarray(host_used, float), np.asarray(shared, float)
    P = np.round(np.asarray(production, float) * 10)
    T = np.minimum(np.round((hu + sh) * 10), P)          # the total first, so the year's sums are not biased
    # split each hour's total by largest remainder: floor both, the 0-2 tenths left go to the larger remainders
    h10, s10 = np.maximum(hu * 10, 0), np.maximum(sh * 10, 0)
    H, S = np.floor(h10), np.floor(s10)
    left = T - H - S
    give_h = (left >= 2) | ((left == 1) & (h10 - H >= s10 - S))
    H = H + give_h
    S = np.maximum(T - H, 0)
    H = T - S
    return [float(v) / 10 for v in H], [float(v) / 10 for v in S]


def export_price():
    from step08_compare_investment.costs import load_costs
    v = load_costs()["grid_compensation_eur_per_kwh"]
    return float(v["value"] if isinstance(v, dict) else v)


def stale_reason(summary, roi):
    """Why a worked example's step 7 result predates the 4 Dec 2026 changes, or None."""
    if summary.get("allocation_method") != "hourly_coefficients" or "coefficients" not in summary:
        return "no hourly coefficients"
    c = summary.get("community") or {}
    if c.get("top_n") is None or c.get("min_gain_kwh") is None:
        return "partners not picked by the top-5 rule"
    if not roi.exists():
        return f"no money step ({roi.relative_to(HERE).as_posix()})"
    g = json.loads(roi.read_text(encoding="utf-8"))
    price = None
    stack = [g]
    while stack and price is None:             # the first grid_compensation_eur_per_kwh value in the ROI summary
        o = stack.pop()
        if isinstance(o, dict):
            v = o.get("grid_compensation_eur_per_kwh")
            if v is not None:
                price = v["value"] if isinstance(v, dict) else v
            stack.extend(o.values())
        elif isinstance(o, list):
            stack.extend(o)
    if price is None or abs(float(price) - export_price()) > 1e-9:
        return f"money step at an export price of EUR {price}/kWh, not {export_price()}"
    return None


def sharing_hours(pid, actual, schedule, s, web=WEB):
    """-> (host used, shared) hourly arrays from the building's step 7 result for scenario s, or (None, reason)."""
    got, why = sharing_flows(pid, actual, schedule, s, web)
    if got is None:
        return None, why
    used = got["used"]
    return (used[0], used[1:].sum(0), len(got["ids"]) - 1), None


def sharing_flows(pid, actual, schedule, s, web=WEB):
    """Step 7's hourly flows worked out again (see the module docstring) -> ({ids, used, excess, host, summary_path},
    None) with used / excess [members, hours], member 0 = host, or (None, reason). 8 Dec 2026: split out of
    sharing_hours so step08 hourly_arrays can save them per member."""
    from step04_read_host_demand.host_table import read_host_table
    from step05_forecast_demand.baseline_profiles import local_hours
    from step07_share_energy.candidates import read_demand
    from step07_share_energy.fixed_shares import expand, flows, table_from_json
    if actual:
        site = web / "site_data.json"
        agreed = json.loads(site.read_text(encoding="utf-8")).get("agreed") if site.exists() else None
        if not agreed or s != "base":
            return None, "no fixed-split result for this scenario"
        host = read_host_table(HERE / "data" / "host" / pid)
        others = read_demand(HERE / "data" / "neighbours" / pid / "demand_hourly.csv")
        ids = list(agreed["per_building"])
        shares = np.array([agreed["per_building"][i]["share"] for i in ids])
        expected = {i: agreed["per_building"][i]["used_kwh"] for i in ids}
        sp = HERE / "data" / "sharing" / f"{pid}_fixed" / "fixed_share_summary.json"
    else:
        tag = pid + SCHEDULE_SUFFIX[schedule]
        sp = HERE / "data" / "sharing" / f"{tag}_{s}_hourly" / "fixed_share_summary.json"
        if not sp.exists():
            return None, f"no step 7 result ({sp.relative_to(HERE).as_posix()})"
        summary = json.loads(sp.read_text(encoding="utf-8"))
        why = stale_reason(summary, HERE / "data" / "roi" / f"{tag}_{s}_legal_hourly" / "roi_summary.json")
        if why:
            return None, why
        host = read_host_table(HERE / "data" / "host" / f"{tag}_{s}")
        others = read_demand(HERE / "data" / "neighbours" / f"{tag}_base_legal" / "demand_hourly.csv")
        ids = list(summary["shares"])
        from step05_forecast_demand.owner_schedule import day_types, schedule_for
        hours, _, _ = local_hours(host["times"])
        slots = (day_types(host["times"], schedule_for(summary["coefficients"]["host_kind"])), hours)
        shares = expand(table_from_json(summary["coefficients"]["table"], ids), *slots)
        pb = summary["price_years"]["typical"]["without_battery"]["per_building"]
        expected = {i: pb[i]["used_kwh"] for i in ids}
    missing = [i for i in ids[1:] if i not in others]
    if ids[0] != "host" or missing:
        return None, f"step 7 members not in the neighbour demand file: {missing}"
    demands = np.vstack([host["host_demand_kwh"]] + [others[i] for i in ids[1:]])
    _, used, excess = flows(host["generation_kwh"], demands, shares)
    off = {i: round(float(used[k].sum())) - expected[i] for k, i in enumerate(ids)
           if abs(float(used[k].sum()) - expected[i]) > 1}
    if off:
        return None, f"worked-out hours do not give step 7's yearly kWh ({off})"
    return {"ids": ids, "used": used, "excess": excess, "host": host, "demands": demands, "summary_path": sp}, None


def partner_ids(case):
    """-> (every partner id the website can show, {scenario: the default route's default partners}) from the
    building's UI case file (top level = default schedule, main layout)."""
    ids, default = [], {}
    conn = case.get("default_conn", "legal")
    for s, V in (case.get("scenarios") or {}).items():
        for key in ("agreed", "agreed_hourly"):
            A = V.get(key) or {}
            members = [i for i in (A.get("per_building") or {}) if i != "host"]
            ids += members
            comm = A.get("community") or {}
            for c in comm.get("communities") or []:
                ids += c.get("members", [])
            if key == ("agreed_hourly" if conn == "legal_hourly" else "agreed") and A:
                n = comm.get("default_n")
                default[s] = (comm["communities"][n - 1]["members"] if n else []) if comm.get("communities") else members
    return list(dict.fromkeys(ids)), default


def actual_partner_demand(pid, times, web=WEB):
    """CEP9: -> ({member id: hourly kWh}, {"base": member ids}, source path) or (None, None, reason)."""
    from step07_share_energy.candidates import read_demand
    site = web / "site_data.json"
    agreed = json.loads(site.read_text(encoding="utf-8")).get("agreed") if site.exists() else None
    if not agreed:
        return None, None, "no fixed-split members in site_data.json"
    ids = [i for i in agreed["per_building"] if i != "host"]
    src = HERE / "data" / "neighbours" / pid / "demand_hourly.csv"
    if not src.exists():
        return None, None, f"no guest demand file ({src.relative_to(HERE).as_posix()})"
    others = read_demand(src)
    missing = [i for i in ids if i not in others or len(others[i]) != len(times)]
    if missing:
        return None, None, f"members missing from {src.relative_to(HERE).as_posix()}: {missing}"
    return {i: others[i] for i in ids}, {"base": ids}, src.relative_to(HERE).as_posix()


def partner_demand(pid, schedule, times, web=WEB):
    """-> ({partner id: hourly kWh}, {scenario: default partner ids}, source path) or (None, None, reason)."""
    from step07_share_energy.candidates import read_demand
    case = web / f"{pid}_case.json"
    if not case.exists():
        return None, None, f"no case file ({case.name})"
    ids, default = partner_ids(json.loads(case.read_text(encoding="utf-8")))
    if not ids:
        return None, None, "no sharing partners in the case file"
    src = HERE / "data" / "neighbours" / f"{pid}{SCHEDULE_SUFFIX[schedule]}_base_legal" / "demand_hourly.csv"
    if not src.exists():
        return None, None, f"no guest demand file ({src.relative_to(HERE).as_posix()})"
    others = read_demand(src)
    missing = [i for i in ids if i not in others or len(others[i]) != len(times)]
    if missing:
        return None, None, f"partners missing from {src.relative_to(HERE).as_posix()}: {missing}"
    return {i: others[i] for i in ids}, default, src.relative_to(HERE).as_posix()


ACTUAL_LAYOUT_PV = {"cep9": "data/pv/cep9_institut_blocks_hourly_{layout}.csv"}
ACTUAL_SOUTH_STEM = {"cep9": "data/pv/cep9_institut_blocks_south"}   # CEP9's South what-if (7 Dec 2026)
ACTUAL_SCEN_NOTE = ("Low and high demand: step 05's size cases for this school exist only as synthetic GoiEner profiles on "
                    "the 2025 calendar, not as its school proxy profile on the 2023 calendar the solar is laid on.")


def layout_block(path, g, times, demand, base_days, year, dates, hours):
    """One layout's block (layouts[k]): its hourly solar g on the host calendar with the building's own demand."""
    total = float(g.sum())
    days = {}
    for key, label, month, kind in DAYS:
        ds = days_of(year, month, kind)
        days[key] = {**{x: base_days[key][x] for x in ("label", "date", "dates", "n_days", "day", "demand_kwh")},
                     "production_kwh": r1(local_avg(times, dates, hours, g, ds))}
    return {"source": path.relative_to(HERE).as_posix(), "production_kwh_year": round(total),
            "scenarios": [s for s in SCENARIOS if s in demand],
            "totals": {s: {"demand_kwh": round(float(d.sum())), "spare_kwh": round(float(spare(g, d).sum())),
                           "share_of_solar": round(float(spare(g, d).sum() / total), 4)} for s, d in demand.items()},
            "production_kwh": r1(g), "spare_kwh": {s: r1(spare(g, d)) for s, d in demand.items()}, "days": days}


def read_pv(path):
    t, g = [], []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t.append(r["time_utc"].rstrip("Z")); g.append(float(r["kwh"]))
    return np.array(t, dtype="datetime64[m]"), np.array(g)


def actual_layouts(pid, times, demand, base_days, year, dates, hours, web=WEB):
    """-> ({layout: block}, {layout: reason}) for the real case's other layouts (see the module note)."""
    pattern = ACTUAL_LAYOUT_PV.get(pid)
    site = web / "site_data.json"
    if not pattern or not site.exists():
        return {}, {k: "no layout runs for this case" for k in LAYOUTS}
    variants = {f"{v.get('panel_wp')}_{v.get('option')}": v.get("yearly_kwh")
                for v in json.loads(site.read_text(encoding="utf-8")).get("roof", {}).get("variants", [])}
    out, missing = {}, {}
    for k in LAYOUTS:
        path = HERE / pattern.format(layout=k)
        if not path.exists():
            missing[k] = f"no step 03 run ({path.relative_to(HERE).as_posix()})"
            continue
        t, g = read_pv(path)
        if len(t) != len(times) or (t != times).any():
            missing[k] = "step 03 run on another calendar than the host table"
            continue
        if variants.get(k) is None or abs(g.sum() - variants[k]) > 1:
            missing[k] = f"step 03 run gives {g.sum():,.0f} kWh, not the layout's {variants.get(k)} kWh"
            continue
        out[k] = layout_block(path, g, times, demand, base_days, year, dates, hours)
    # the South what-if (7 Dec 2026): checked against the owner file's South layouts (step09 add_south)
    stem, own = ACTUAL_SOUTH_STEM.get(pid), owner_layouts(pid, web)
    for k in SOUTH_LAYOUTS if stem else ():
        if k not in own:
            continue
        path = pv_path(HERE / stem, k)
        if not path.exists():
            missing[k] = f"no step 03 run ({path.relative_to(HERE).as_posix()})"
            continue
        t, g = read_pv(path)
        if len(t) != len(times) or (t != times).any():
            missing[k] = "step 03 run on another calendar than the host table"
            continue
        if own[k].get("yearly_kwh") is None or abs(g.sum() - own[k]["yearly_kwh"]) > 1:
            missing[k] = f"step 03 run gives {g.sum():,.0f} kWh, not the layout's {own[k].get('yearly_kwh')} kWh"
            continue
        out[k] = layout_block(path, g, times, demand, base_days, year, dates, hours)
    return out, missing


def replay(path, times):
    """Step 03's hourly solar (2023 typical year) on the host table's UTC hours by step 04's replay rule
    (research_solar_replay: the value at the same UTC month, day, hour and minute; no averaging)."""
    t, g = read_pv(path)
    by_key = {str(x)[5:]: v for x, v in zip(t, g)}
    keys = [str(x)[5:] for x in times]
    if len(by_key) != len(t) or any(k not in by_key for k in keys):
        return None
    return np.array([by_key[k] for k in keys])


def example_layouts(prop, main, times, production, demand, base_days, year, dates, hours, web=WEB):
    """-> ({layout: block}, {layout: reason}) for a worked example's layouts other than the main one (see the module
    note): step 03's hourly solar of each layout, replayed onto the host calendar as step 04 does, with the same demand."""
    pid = prop["id"]
    stem = HERE / (prop.get("pv") or f"data/pv/{pid}_blocks")
    yearly = {k: v.get("yearly_kwh") for k, v in owner_layouts(pid, web).items()}
    # the rule must give the host table's own solar back for the main layout, or nothing is added
    main_path = Path(f"{stem}_hourly_{main}.csv")
    g0 = replay(main_path, times) if main_path.exists() else None
    if g0 is None or not np.allclose(g0, production, atol=0.01):
        return {}, {k: f"step 04's replay rule does not give the host table's solar back from {main_path.name}"
                    for k in LAYOUTS if k != main}
    out, missing = {}, {}
    for k in (*LAYOUTS, *(x for x in SOUTH_LAYOUTS if x in yearly)):
        if k == main:
            continue
        path = pv_path(stem, k)
        g = replay(path, times) if path.exists() else None
        if g is None:
            missing[k] = f"no step 03 hourly run on a full year ({path.relative_to(HERE).as_posix()})"
            continue
        if yearly.get(k) is None or abs(g.sum() - yearly[k]) > 1:
            missing[k] = f"step 03 run gives {g.sum():,.0f} kWh, not the Roof table's {yearly.get(k)} kWh"
            continue
        out[k] = layout_block(path, g, times, demand, base_days, year, dates, hours)
    return out, missing


def runs_for(pid, case_kind, schedule):
    """-> {scenario: host_table.csv path} for the runs that exist."""
    if case_kind == "actual":
        return {"base": HERE / "data" / "host" / pid / "host_table.csv"}
    tag = pid + SCHEDULE_SUFFIX[schedule]
    return {s: HERE / "data" / "host" / f"{tag}_{s}" / "host_table.csv" for s in SCENARIOS}


def build(prop, web=WEB):
    """-> (the hourly JSON for one building, or None, reason)."""
    pid = prop["id"]
    actual = bool(prop.get("real_case"))
    case = web / f"{pid}_case.json"
    schedule = "typical" if actual else (json.loads(case.read_text(encoding="utf-8")).get("default_schedule", "typical")
                                         if case.exists() else "typical")
    status = HERE / "data" / "run_all" / "status.json"
    main = None if actual else (json.loads(status.read_text(encoding="utf-8")).get(pid, {}).get("main_layout")
                                if status.exists() else None)
    paths = runs_for(pid, "actual" if actual else "example", schedule)
    have = {s: p for s, p in paths.items() if p.exists()}
    if "base" not in have:
        return None, f"no step 04 host table for the base scenario ({paths['base'].relative_to(HERE).as_posix()})"
    times, production, _ = read_table(have["base"])
    demand = {}
    for s, p in have.items():
        t, g, d = read_table(p)
        if len(t) != len(times) or (t != times).any() or not np.allclose(g, production):
            return None, f"{p.relative_to(HERE).as_posix()} is on another calendar or solar run than the base scenario"
        demand[s] = d
    year = int(times[0].astype("datetime64[Y]").astype(int) + 1970) + (1 if str(times[0])[5:10] == "12-31" else 0)
    dates, hours, _, _ = local_parts(times)
    days = {}
    for key, label, month, kind in DAYS:
        ds, fields = day_fields(year, month, kind, label)
        days[key] = {**fields,
                     "production_kwh": r1(local_avg(times, dates, hours, production, ds)),
                     "demand_kwh": {s: r1(local_avg(times, dates, hours, d, ds)) for s, d in demand.items()}}
        # the plotted host consumption must give step 05's mean demand over those days (24 values rounded to 0.1 kWh)
        for s, p in have.items():
            want, got = step05_day_kwh(p.parent, ds), sum(days[key]["demand_kwh"][s])
            if abs(want - got) > 24 * 0.05 + 1e-6:
                return None, f"{key} {s}: plotted demand {got:.1f} kWh is not step 05's {want:.1f} kWh"
    # sharing, default route and partners (7 Dec 2026)
    host_used, shared, sharing_note, partners = {}, {}, {}, {}
    for s in demand:
        got, why = sharing_hours(pid, actual, schedule, s, web)
        if got is None:
            sharing_note[s] = f"Sharing not rerun yet: {why}."
            continue
        hu, sh, partners[s] = got
        if len(hu) != len(times):
            sharing_note[s] = "Sharing not rerun yet: step 7 ran on another calendar"
            continue
        host_used[s], shared[s] = tenths(r1(production), hu, sh)
        for key, label, month, kind in DAYS:
            ds = days_of(year, month, kind)
            days[key].setdefault("host_used_kwh", {})[s], days[key].setdefault("shared_kwh", {})[s] = tenths(
                days[key]["production_kwh"], local_avg(times, dates, hours, hu, ds), local_avg(times, dates, hours, sh, ds))
    # partners' hourly demand (7 Dec 2026): the Sharing tab's purple line
    partners_demand, partners_default, partner_note, partner_src = {}, {}, None, None
    pdem, pdefault, why = actual_partner_demand(pid, times, web) if actual else partner_demand(pid, schedule, times, web)
    if pdem is None:
        partner_note = f"Partners' hourly use not exported yet: {why}."
    else:
        partner_src = why
        for key, label, month, kind in DAYS:
            ds = days_of(year, month, kind)
            days[key]["partner_demand_kwh"] = {i: r1(local_avg(times, dates, hours, v, ds)) for i, v in pdem.items()}
        for s in demand:
            ids = pdefault.get(s, [])
            total = sum((pdem[i] for i in ids), np.zeros(len(times)))
            partners_default[s], partners_demand[s] = ids, r1(total)
            for key, label, month, kind in DAYS:
                days[key].setdefault("partners_demand_kwh", {})[s] = r1(local_avg(times, dates, hours, total,
                                                                                  days_of(year, month, kind)))
    layouts, layouts_missing = actual_layouts(pid, times, demand, days, year, dates, hours, web) if actual else \
        example_layouts(prop, main or "540_neat", times, production, demand, days, year, dates, hours, web)
    gen_total = float(production.sum())
    totals = {}
    for s, d in demand.items():
        sp = spare(production, d)
        totals[s] = {"demand_kwh": round(float(d.sum())), "spare_kwh": round(float(sp.sum())),
                     "share_of_solar": round(float(sp.sum() / gen_total), 4) if gen_total else 0.0}
    peak = float(spare(production, demand["base"]).max())
    out = {
        "id": pid,
        "case_kind": "actual_case_study" if actual else "worked_example",
        "case_label": "Actual case study" if actual else "Worked example",
        "label": ACTUAL if actual else SYNTHETIC,
        "demand_source": "school proxy profile, base only (step 04 data/host/cep9)" if actual else
                         f"step 05 synthetic demand, {schedule.replace('_', ' ')} schedule",
        "schedule": schedule,
        "layout": "as_installed" if actual else (main or "540_neat"),
        "layouts_charted": (["as_installed"] + list(layouts)) if actual else [k for k in (*LAYOUTS, *SOUTH_LAYOUTS) if k == (main or "540_neat") or k in layouts],
        "layout_order": list(LAYOUTS),
        "layout_order_south": [k for k in SOUTH_LAYOUTS if k in layouts or k in layouts_missing],
        "scenarios": [s for s in SCENARIOS if s in demand],
        "scenarios_missing": [s for s in SCENARIOS if s not in demand],
        "calendar_year": year,
        "start_utc": str(times[0]) + "Z",
        "hours": len(times),
        "utc_offsets": utc_offsets(times),
        "time_note": "Stored as UTC hours; the charts show Barcelona clock time (Europe/Madrid, with summer time).",
        "production_kwh_year": round(gen_total),
        "totals": totals,
        "colour_kwh": list(COLOUR_KWH) if actual else colour_steps(peak),   # CEP9 keeps its chart's steps
        "days": days,
        "production_kwh": r1(production),
        "demand_kwh": {s: r1(d) for s, d in demand.items()},
        "spare_kwh": {s: r1(spare(production, d)) for s, d in demand.items()},
        "sources": [p.relative_to(HERE).as_posix() for p in have.values()],
        # sharing, new fields (7 Dec 2026): default route and default partners; absent scenarios -> sharing_note
        "sharing_route": "Fixed split (CEP9's real shares)" if actual else "Legal route, hourly coefficients, " +
                         SCHEDULE_TEXT.get(schedule, schedule.replace("_", " ")),
        "sharing_partners": partners,
        "hourly_host_used_kwh": host_used,
        "hourly_shared_kwh": shared,
        "sharing_note": sharing_note,
        # partners' hourly demand, new fields (7 Dec 2026)
        "partner_demand_source": partner_src,
        "partner_demand_note": partner_note,
        "partners_default": partners_default,
        "partners_demand_kwh": partners_demand,
        # the other layouts (CEP9 and, since 7 Dec 2026, the worked examples) and why a scenario is missing (7 Dec 2026)
        "layouts": layouts,
        "layouts_missing": layouts_missing,
        "scenarios_missing_note": ACTUAL_SCEN_NOTE if actual and len(demand) < len(SCENARIOS) else None,
    }
    for s in shared:
        totals[s].update({"host_used_kwh": round(sum(host_used[s])), "shared_kwh": round(sum(shared[s]))})
    return out, None


def showcase_props(config=CONFIG):
    return [p for p in json.loads(Path(config).read_text(encoding="utf-8"))["properties"] if p.get("showcase")]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", default=str(CONFIG))
    ap.add_argument("--web", default=str(WEB))
    ap.add_argument("--only", nargs="*", default=[])
    a = ap.parse_args(argv)
    web = Path(a.web)
    props = showcase_props(a.config)
    if a.only:
        only = {x.lower() for x in a.only}
        props = [p for p in props if p["id"].lower() in only]
    (web / "hourly").mkdir(parents=True, exist_ok=True)
    entries = {}
    for prop in props:
        data, reason = build(prop, web)
        if data is None:
            entries[prop["id"]] = {"hourly": None, "hourly_missing": f"Not run yet: {reason}"}
            print(f"{prop['id']}: Not run yet - {reason}")
            continue
        path = web / "hourly" / f"{prop['id']}.json"
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        entries[prop["id"]] = {"hourly": f"hourly/{prop['id']}.json", "hourly_missing": None}
        t = data["totals"]
        print(f"{prop['id']}: sharing " + (", ".join(f"{s} {sum(v):,.0f} kWh shared" for s, v in data["hourly_shared_kwh"].items())
                                           or "none") + "".join(f"; {s}: {n}" for s, n in data["sharing_note"].items()))
        print(f"{prop['id']}: {path.stat().st_size / 1024:,.0f} KB, " + ", ".join(
            f"{s} spare {t[s]['spare_kwh']:,} kWh ({t[s]['share_of_solar']:.1%})" for s in data["scenarios"]))
    bpath = web / "buildings.json"
    if bpath.exists():
        b = json.loads(bpath.read_text(encoding="utf-8"))
        for x in b["buildings"]:
            if x["id"] in entries:
                x.update(entries[x["id"]])
        bpath.write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    return entries


if __name__ == "__main__":
    main()
