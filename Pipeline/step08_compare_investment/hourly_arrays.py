"""Hourly arrays of steps 06 and 07 for the worked examples' default runs, without rerunning those steps
(8 Dec 2026, for the 3.0TD hour-by-hour what-if, tariff_whatif.py).

Steps 06 and 07 save yearly results only. Their hours are worked out again with their own code on the same inputs:
  step 07 sharing  step09 export_hourly.sharing_flows (step 7's fixed_shares.flows on the run's shares or hourly
                   coefficients; already used for the website's day charts) ->
                   data/sharing/<sharing_dir>/hourly_flows.csv: host self-use, kWh received per guest, export
                   (the host's excess, what step 7 sells to the grid) and the guests' excess
  step 06 battery  the battery size option C chose in the default run (roi_summary.json options.C.battery_kwh),
                   replayed with step06 dispatch.simulate_year + dispatch.account exactly as battery_size.size_battery
                   calls them -> data/battery/<battery_dir>/hourly_<type>_<kwh>kwh.csv: PV to host, charge,
                   discharge, state of charge, export, curtailed
Each is checked against the step's own yearly file (fixed_share_summary.json / battery_sizing.json): every yearly
sum within CHECK_SHARE (0.5 %, or 1 kWh / 1 EUR for small values); otherwise it stops and prints both.

    python -m step08_compare_investment.hourly_arrays
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

from step04_read_host_demand.host_table import read_host_table
from step05_forecast_demand.baseline_profiles import local_hours
from step06_prices_and_battery import battery_types as bt
from step06_prices_and_battery import dispatch
from step06_prices_and_battery.prices import check_clock, read_solar_year_prices

HERE = Path(__file__).resolve().parents[1]
CHECK_SHARE = 0.005
# the website default run of each showcase building: (run, building id, actual case?, schedule, scenario)
RUNS = [("cep9_legal_fee0", "cep9", True, "typical", "base"),
        ("a160__closed_base_legal_hourly", "a160", False, "closed_weekends", "base"),
        ("p180__closed_base_legal_hourly", "p180", False, "closed_weekends", "base"),
        ("esc_pereiv__closed_base_legal_hourly", "esc_pereiv", False, "closed_weekends", "base"),
        ("esc_bogatell__closed_base_legal_hourly", "esc_bogatell", False, "closed_weekends", "base"),
        ("cem_bogatell__closed_base_legal_hourly", "cem_bogatell", False, "closed_weekends", "base"),
        ("cem_marbella__closed_base_legal_hourly", "cem_marbella", False, "closed_weekends", "base"),
        ("incubadora_165__closed_base_legal_hourly", "incubadora_165", False, "closed_weekends", "base")]


def close(a, b, floor=1.0):
    return abs(a - b) <= max(CHECK_SHARE * abs(b), floor)


def stamps(times):
    return [str(t)[:16] + "Z" for t in times]


def write_csv(path, cols):
    names = list(cols)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(names)
        for row in zip(*(cols[n] for n in names)):
            w.writerow([row[0]] + [round(float(v), 4) for v in row[1:]])


def read_csv(path):
    """-> {column: np.array} (timestamp_utc as datetime64[m])."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = {k: np.array([float(r[k]) for r in rows]) for k in rows[0] if k != "timestamp_utc"}
    out["timestamp_utc"] = np.array([r["timestamp_utc"].rstrip("Z") for r in rows], dtype="datetime64[m]")
    return out


def sharing_path(sharing_dir):
    return HERE / sharing_dir / "hourly_flows.csv"


def battery_path(battery_dir, kind, kwh):
    return HERE / battery_dir / f"hourly_{kind}_{kwh:g}kwh.csv"


def rebuild_sharing(run, pid, actual, schedule, s, inputs):
    from step09_publish_report.export_hourly import sharing_flows
    got, why = sharing_flows(pid, actual, schedule, s)
    if got is None:
        raise SystemExit(f"{run}: step 7 hours not rebuilt: {why}")
    sdir = HERE / inputs["sharing_dir"]
    if got["summary_path"].resolve().parent != sdir.resolve():
        raise SystemExit(f"{run}: rebuilt {got['summary_path']} but the ROI run read {sdir}")
    w = json.loads((sdir / "fixed_share_summary.json").read_text(encoding="utf-8"))["price_years"]["typical"]["without_battery"]
    ids, used, excess, host = got["ids"], got["used"], got["excess"], got["host"]
    checks = [(f"used_kwh {i}", float(used[k].sum()), w["per_building"][i]["used_kwh"]) for k, i in enumerate(ids)]
    checks += [("host_excess_kwh (export)", float(excess[0].sum()), w["host_excess_kwh"]),
               ("guests_excess_kwh", float(excess[1:].sum()), w["guests_excess_kwh"]),
               ("used_by_buildings_kwh", float(used.sum()), w["used_by_buildings_kwh"])]
    bad = [(n, round(a, 1), b) for n, a, b in checks if not close(a, b)]
    if bad:
        raise SystemExit(f"{run}: rebuilt sharing hours do not match {sdir.name}/fixed_share_summary.json:\n"
                         + "\n".join(f"  {n}: rebuilt {a} vs file {b}" for n, a, b in bad))
    cols = {"timestamp_utc": stamps(host["times"]), "generation_kwh": host["generation_kwh"],
            "host_demand_kwh": host["host_demand_kwh"], "host_self_use_kwh": used[0]}
    cols.update({f"received_{i}_kwh": used[k] for k, i in enumerate(ids) if k})
    cols.update({f"demand_{i}_kwh": got["demands"][k] for k, i in enumerate(ids) if k})
    cols.update({"export_kwh": excess[0], "guests_excess_kwh": excess[1:].sum(0)})
    write_csv(sharing_path(inputs["sharing_dir"]), cols)
    return len(host["times"]), max(abs(a - b) / max(abs(b), 1) for _, a, b in checks)


def rebuild_battery(run, roi, inputs):
    c = roi["options"].get("C")
    if not c:
        return None
    kwh, kind = float(c["battery_kwh"]), inputs.get("battery_type") or roi.get("battery_type") or bt.DEFAULT
    bdir = HERE / inputs["battery_dir"]
    bs = json.loads((bdir / "battery_sizing.json").read_text(encoding="utf-8"))
    row = next(r for r in bs["rows"] if r["battery_type"] == kind and float(r["battery_kwh"]) == kwh)
    host = read_host_table(HERE / inputs["host_dir"])
    sy = read_solar_year_prices(HERE / inputs["prices_dir"] / "prices_hourly_solar_year.csv")
    check_clock(sy, host["times"], inputs["prices_dir"])
    year = int(bs["price_year"]) if str(bs["price_year"]).isdigit() else bs["price_year"]
    pvpc, spot = sy["pvpc"][year], sy["spot"][year]
    gen, use = host["generation_kwh"], host["host_demand_kwh"][None, :]
    _, _, months = local_hours(host["times"])
    b = {**bt.get(kind), "kwh": kwh}
    f = dispatch.simulate_year(gen, use, pvpc, spot, b)             # as battery_size.size_battery (no export limit)
    a = dispatch.account(f, gen, use, pvpc, spot, 0.10, ["host"], b, months)
    usable = kwh * b["usable_share"]
    discharge = float(f["bat_to"].sum())
    checks = [("discharge kWh (cycles x usable kWh)", discharge, row["cycles_per_year"] * usable),
              ("owner_host_saving_eur", a["owner_host_saving_eur"], row["owner_host_saving_eur"]),
              ("exported_kwh", a["exported_kwh"], row["exported_kwh"])]
    # cycles are stored to 0.1, so the discharge check allows that rounding too
    bad = [(n, round(x, 1), y) for n, x, y in checks
           if not close(x, y, floor=max(1.0, 0.05 * usable if n.startswith("discharge") else 1.0))]
    if bad:
        raise SystemExit(f"{run}: battery replay ({kind} {kwh:g} kWh) does not match battery_sizing.json:\n"
                         + "\n".join(f"  {n}: replay {x} vs file {y}" for n, x, y in bad))
    write_csv(battery_path(inputs["battery_dir"], kind, kwh), {
        "timestamp_utc": stamps(host["times"]), "generation_kwh": gen, "host_demand_kwh": use[0],
        "pv_to_host_kwh": f["pv_to"][0], "charge_kwh": f["charge"], "discharge_kwh": f["bat_to"][0],
        "soc_kwh": f["soc"], "export_kwh": f["export"], "curtailed_kwh": f["curtail"]})
    return kind, kwh, discharge, a["owner_host_saving_eur"]


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for run, pid, actual, schedule, s in RUNS:
        roi = json.loads((HERE / "data" / "roi" / run / "roi_summary.json").read_text(encoding="utf-8"))
        inputs = roi["inputs"]
        n, worst = rebuild_sharing(run, pid, actual, schedule, s, inputs)
        print(f"{run}: sharing {n:,} hours -> {inputs['sharing_dir']}/hourly_flows.csv (yearly sums within "
              f"{worst:.3%} of fixed_share_summary.json)")
        bat = rebuild_battery(run, roi, inputs)
        if bat:
            kind, kwh, dis, sav = bat
            print(f"{run}: battery {kind} {kwh:g} kWh replayed -> {inputs['battery_dir']}/hourly_{kind}_{kwh:g}kwh.csv "
                  f"(discharge {dis:,.0f} kWh, host saving EUR {sav:,}; matches battery_sizing.json)")


if __name__ == "__main__":
    main()
