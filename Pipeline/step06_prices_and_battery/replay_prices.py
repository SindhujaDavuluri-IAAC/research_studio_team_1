"""Step 06a-bis: a price file on a host's OWN clock, for hosts whose hours are not the 2023 solar year.

    python -m step06_prices_and_battery.replay_prices --host-dir data\\host\\a160_base --out data\\prices\\a160_2025

Why: steps 06, 07 and 08 use prices row by row, next to the host's hours. The shared file
data\\prices\\prices_hourly_solar_year.csv is on the 2023 solar clock (2023-01-01 00:30 UTC first).
A160's research hours are on a 2025 demand clock (2024-12-31 23:30 UTC first), so every price
would be one hour off; prices.check_clock() now stops such a run.

Two ways, the first one by default:
1. REBUILD (default, needs REE's file data\\prices\\pvpc_hourly.csv from download_prices.py):
   prices.solar_year_prices() on the host's own hours. Each price year is moved by WHOLE WEEKS,
   so a Monday stays a Monday (the same method as the shared file). On a 2025 clock the 2025
   prices fall on their own dates; 2023 and 2024 move by 52 weeks.
2. --calendar-replay (when REE's file is missing): copy the shared file's row with the same UTC
   month, day, hour and minute (Sindhuja's research_fixed_comparison.price_profiles method).
   ASSUMPTION: weekdays then shift (1 Jan 2023 was a Sunday, 1 Jan 2025 a Wednesday).

Writes prices_hourly_solar_year.csv, prices_summary.json and replay_prices.provenance.json in --out.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from step04_read_host_demand.host_table import read_host_table
from step06_prices_and_battery import prices as pr

SHARED = Path("data/prices/prices_hourly_solar_year.csv")


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def calendar_replay(shared_path, host_times):
    """The shared file's prices on the host's hours, matched by UTC month-day-hour-minute.
    -> same dict as prices.solar_year_prices(). Stops if a host hour has no match (e.g. 29 Feb)."""
    with open(shared_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    keys = [r["timestamp_utc"][5:16] for r in rows]
    if len(set(keys)) != len(keys):
        raise SystemExit("the shared price file has repeated month-day-hour keys")
    index = {k: i for i, k in enumerate(keys)}
    want = [str(t)[5:16] for t in np.asarray(host_times, dtype="datetime64[m]")]
    missing = [k for k in want if k not in index]
    if missing:
        raise SystemExit(f"no price for {len(missing)} host hours (first {missing[0]}); use the REE rebuild")
    pick = [index[k] for k in want]
    out = {"pvpc": {}, "spot": {}}
    for col in rows[0]:
        if col == "timestamp_utc":
            continue
        kind, y = col.split("_", 1)
        out[kind][int(y) if y.isdigit() else y] = np.array([float(rows[i][col]) for i in pick])
    return out


def build(host_times, out_dir, ree_file=pr.DEFAULT_FILE, shared=SHARED, calendar=False):
    """-> (prices dict, method). Writes the price file on host_times into out_dir."""
    host_times = np.asarray(host_times, dtype="datetime64[m]")
    if calendar:
        sy, method = calendar_replay(shared, host_times), "calendar_replay_weekdays_shift"
        source = {"shared_price_file": str(shared), "sha256": _sha(shared)}
    else:
        if not Path(ree_file).exists():
            raise SystemExit(f"{ree_file} is missing: run download_prices.py, or use --calendar-replay")
        sy, method = pr.solar_year_prices(pr.read_prices(ree_file), host_times), "ree_rebuild_whole_week_shift"
        source = {"ree_file": str(ree_file), "sha256": _sha(ree_file)}
    for kind in ("pvpc", "spot"):
        for y, v in sy[kind].items():
            if not np.isfinite(v).all():
                raise SystemExit(f"{kind} {y}: {int((~np.isfinite(v)).sum())} host hours have no price")
    out = Path(out_dir)
    summary = pr.write(out, host_times, sy)
    meta = {"method": method, **source, "hours": len(host_times),
            "first_hour_utc": str(host_times[0]), "last_hour_utc": str(host_times[-1]),
            "assumption": ("weekdays kept: each price year moved by whole weeks" if not calendar else
                           "ASSUMPTION: prices copied by calendar date, so weekdays shift between years"),
            "output_sha256": _sha(out / "prices_hourly_solar_year.csv")}
    (out / "replay_prices.provenance.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return sy, method, summary


def main():
    ap = argparse.ArgumentParser(description="Step 06: prices on a host's own hours")
    ap.add_argument("--host-dir", required=True, help="step 04's output folder (its hours are used)")
    ap.add_argument("--ree-file", default=str(pr.DEFAULT_FILE), help="REE file from download_prices.py")
    ap.add_argument("--calendar-replay", action="store_true",
                    help="copy the shared file by calendar date instead (weekdays shift: ASSUMPTION)")
    ap.add_argument("--shared", default=str(SHARED), help="the shared price file, for --calendar-replay")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    host = read_host_table(args.host_dir)
    _, method, summary = build(host["times"], args.out, args.ree_file, args.shared, args.calendar_replay)
    print(f"{len(host['times'])} hours from {host['times'][0]} UTC, {method}:")
    for y, v in summary.items():
        print(f"  {y:>8}: PVPC mean {v['pvpc_mean_eur_kwh']:.3f} EUR/kWh, spot mean {v['spot_mean_eur_kwh']:.3f}")
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()
