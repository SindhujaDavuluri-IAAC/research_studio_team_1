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
  demand_kwh[s]        host_demand_kwh for the low, base and high demand scenarios
  spare_kwh[s]         max(production - demand[s], 0)
Values are rounded to 0.1 kWh; spare is worked out before rounding, then rounded.

Which run: the building's main layout (data/run_all/status.json main_layout; the other 3 layouts are not charted
yet) and its default schedule (UI/data/<id>_case.json default_schedule: "closed_weekends" -> the "__closed" tags).
CEP9 is the actual case study (real published case, never rerun): its existing step 04 run data/host/cep9, the
installed array, school proxy demand, base scenario only, on the 2023 calendar its typical solar year was laid on.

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
SCHEDULE_SUFFIX = {"typical": "", "closed_weekends": "__closed"}
# Representative days (ASSUMPTION, display choice, 6 Dec 2026): the Wednesday and the Sunday of the 3rd full week
# of May (open weekday, closed weekend day) and the Wednesday of the 3rd full week of August (summer, schools shut).
DAYS = (("open_weekday", "Open weekday", 5, 2), ("closed_weekend", "Closed weekend day", 5, 6),
        ("august", "August weekday", 8, 2))
SYNTHETIC = "modelled from synthetic demand"
ACTUAL = "actual case study: installed panels; demand modelled (school proxy profile), not metered"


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


def day_of(year, month, weekday, week=3):
    """The given weekday (0=Mon) of the `week`-th full Monday-Sunday week of month/year."""
    d = date(year, month, 1)
    first_monday = d + timedelta(days=(7 - d.weekday()) % 7)
    return first_monday + timedelta(days=7 * (week - 1) + weekday)


def local_day(times, dates, hours, series, day):
    """The 24 local clock hours of one local date (0 where a clock hour has no UTC hour)."""
    out = [0.0] * 24
    for i, (d, h) in enumerate(zip(dates, hours)):
        if d == day:
            out[h] += float(series[i])
    return out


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
    for key, label, month, wd in DAYS:
        day = day_of(year, month, wd)
        days[key] = {"label": label, "date": day.isoformat(), "day": f"{day:%a} {day.day} {day:%b} {day.year}",
                     "production_kwh": r1(local_day(times, dates, hours, production, day)),
                     "demand_kwh": {s: r1(local_day(times, dates, hours, d, day)) for s, d in demand.items()}}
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
        "layouts_charted": ["as_installed"] if actual else [main or "540_neat"],
        "layout_order": list(LAYOUTS),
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
    }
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
