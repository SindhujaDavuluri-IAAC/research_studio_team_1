"""Hourly demand from a team dataset (measured or synthetic), checked and lined up with the solar year (2 Dec 2026).

The data contract is in Project Notes/references/DEMAND_DATA_CONTRACT.md. In short: one long CSV, one row per building, scenario and
hour, with the columns of the integrated repo's synthetic files (rooftops_repowered_v2,
datasets/synthetic/a160_goiener/hourly_demand_scenarios.csv), so those pass as they are:

    building_id, scenario, <one time column>, demand_kwh, data_origin, energy_sharing_eligible   (+ optional columns)

Time column, one of:
- timestamp_utc            UTC, hour start (e.g. 2023-01-01T00:00Z);
- timestamp_local          Barcelona wall-clock time with summer time (Europe/Madrid), hour start;
- timestamp_nominal_local  local clock labels with NO summer-time handling (the synthetic files): read as Barcelona
                           clock hours; a warning says the summer-time hours are approximate.

Steps 04 (host) and 07 (guests) take --dataset and --dataset-scenario. A building that is not in the dataset keeps
the step 05 estimate, and the source of every building is written in demand_hourly.csv. Rows with
energy_sharing_eligible = false are refused unless allow_ineligible is set (for tests and what-ifs only).

    python -m step05_forecast_demand.demand_dataset check path\\to\\hourly_demand_scenarios.csv
"""
import argparse
import csv
import json
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import baseline_profiles as dm

TIME_COLUMNS = ("timestamp_utc", "timestamp_local", "timestamp_nominal_local")
REQUIRED = ("building_id", "demand_kwh", "data_origin", "energy_sharing_eligible")
HOURS = (8760, 8784)
MAX_PEAK_TO_MEAN = 25.0      # an hour above this many times the yearly mean hour is flagged (ASSUMPTION: unit errors)
TRUE = {"true", "1", "yes", "y", "t"}
FALSE = {"false", "0", "no", "n", "f"}


@dataclass
class Series:
    building_id: str
    scenario: str
    time_kind: str                 # "utc" or "local"
    times: np.ndarray              # datetime64[m], as written (UTC or local clock)
    kwh: np.ndarray
    origin: str = ""
    typology: str = ""
    sharing_eligible: bool = True
    hypothetical: bool = False
    issues: list = field(default_factory=list)

    @property
    def yearly_kwh(self):
        return float(np.nansum(self.kwh))


def _time_column(cols):
    found = [c for c in TIME_COLUMNS if c in cols]
    if len(found) == 1:
        return found[0]
    if found:
        raise SystemExit("Exactly one time column is required")
    raise SystemExit(f"No time column: the dataset needs one of {TIME_COLUMNS} (Project Notes/references/DEMAND_DATA_CONTRACT.md)")


def _parse_time(s, utc):
    value = datetime.fromisoformat(s.strip().replace('Z', '+00:00'))
    if utc and (value.tzinfo is None or value.utcoffset() != timedelta(0)):
        raise ValueError(f"UTC timestamp must include Z or a zero offset: {s}")
    if not utc and value.tzinfo is not None:
        raise ValueError(f"Local timestamp must be a naive clock label: {s}")
    if value.minute or value.second or value.microsecond:
        raise ValueError(f"Demand must use exact hour-start timestamps: {s}")
    return value.replace(tzinfo=None).isoformat(timespec='minutes')


def load(path):
    """The dataset as {(building_id, scenario): Series}, each checked (Series.issues lists what is wrong)."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        missing = [c for c in REQUIRED if c not in cols]
        if missing:
            raise SystemExit(f"{path}: missing columns {missing} (Project Notes/references/DEMAND_DATA_CONTRACT.md)")
        tcol = _time_column(cols)
        groups = {}
        for r in reader:
            key = (r["building_id"].strip(), (r.get("scenario") or "base").strip() or "base")
            groups.setdefault(key, []).append(r)
    kind = "utc" if tcol == "timestamp_utc" else "local"
    out = {}
    sidecar = Path(path).with_suffix('.provenance.json')
    annual = {}
    if sidecar.exists():
        provenance = json.loads(sidecar.read_text(encoding='utf-8'))
        annual = {(str(r['building_id']), str(r['scenario'])): float(r['annual_electricity_target_kwh'])
                  for r in provenance.get('annual_assumptions', [])}
    for (bid, scen), rows in groups.items():
        issues = []
        try:
            t = np.array([_parse_time(r[tcol], tcol == 'timestamp_utc') for r in rows], dtype="datetime64[m]")
        except ValueError as e:
            raise SystemExit(f"{path}: {bid}/{scen}: {e}")
        v = np.array([float(r["demand_kwh"]) if (r["demand_kwh"] or "").strip() else np.nan for r in rows])
        order = np.argsort(t)
        t, v = t[order], v[order]
        eligibility_values = {(r.get("energy_sharing_eligible") or "").strip().lower() for r in rows}
        eligible = {value in TRUE for value in eligibility_values}
        origins = {(r.get("data_origin") or "").strip() for r in rows}
        hypothetical_values = {(r.get("hypothetical") or "false").strip().lower() for r in rows}
        s = Series(bid, scen, kind, t, v, origin=rows[0].get("data_origin", ""), typology=rows[0].get("source_typology", ""),
                   sharing_eligible=eligible == {True}, hypothetical=any(v in TRUE for v in hypothetical_values))
        if len(eligible) > 1:
            issues.append("energy_sharing_eligible differs between rows")
        if not eligibility_values.issubset(TRUE | FALSE):
            issues.append("energy_sharing_eligible must be an explicit boolean")
        if not hypothetical_values.issubset(TRUE | FALSE) or len({v in TRUE for v in hypothetical_values}) > 1:
            issues.append("hypothetical must be a consistent explicit boolean when present")
        if len(origins) != 1 or not next(iter(origins)):
            issues.append("data_origin must be present and consistent across the series")
        elif not next(iter(origins)).upper().startswith(('MEASURED', 'SYNTHETIC', 'SIMULATED')):
            issues.append("data_origin must identify measured, synthetic or simulated data")
        if np.isnat(t).any():
            issues.append("missing timestamps")
        if len(t) not in HOURS:
            issues.append(f"{len(t)} rows, expected 8,760 (or 8,784 in a leap year)")
        dup = int((np.diff(t) == np.timedelta64(0, "m")).sum())
        if dup:
            issues.append(f"{dup} duplicate hours")
        gaps = int((np.diff(t) != np.timedelta64(60, "m")).sum())
        if gaps:
            issues.append(f"{gaps} gaps in the hours")
        if not np.isfinite(v).all():
            issues.append(f"{int((~np.isfinite(v)).sum())} empty or non-finite values")
        if (v < 0).any():
            issues.append(f"{int((v < 0).sum())} negative values")
        if np.nansum(v) <= 0:
            issues.append("the year sums to zero")
        elif np.nanmax(v) > MAX_PEAK_TO_MEAN * np.nanmean(v):
            issues.append(f"peak hour {np.nanmax(v):.1f} kWh is over {MAX_PEAK_TO_MEAN:g} x the mean hour: check the units")
        if tcol == "timestamp_nominal_local":
            issues.append("warning: nominal local time without summer-time handling; summer hours may be one hour off")
        if annual:
            target = annual.get((bid, scen))
            if target is None or not np.isfinite(target) or target <= 0:
                issues.append("missing or invalid annual provenance target")
            elif abs(s.yearly_kwh - target) / target > 0.001:
                issues.append("annual total differs from provenance target by more than 0.1%")
        else:
            issues.append("warning: annual total has no adjacent provenance target")
        s.issues = issues
        out[(bid, scen)] = s
    return out


def errors(series):
    """The issues that stop a series from being used (everything except warnings)."""
    return [i for i in series.issues if not i.startswith("warning")]


def _local_times(times_utc):
    """UTC -> Barcelona wall clock (UTC+1, UTC+2 April-October, as baseline_profiles.local_hours)."""
    t = np.asarray(times_utc, dtype="datetime64[m]")
    month = (t.astype("datetime64[M]").astype(int) % 12) + 1
    return t + np.where((month >= 4) & (month <= 10), 120, 60).astype("timedelta64[m]")


def hourly_for(series, solar_times_utc):
    """The series as kWh for each hour of the solar year (the times of step 03's hourly file, UTC).
    UTC series require matching covered UTC hours; no silent cross-year replay.
    A PVGIS minute offset is paired to its containing hour as an approximation.
    Legacy local-clock series retain their documented approximate mapping."""
    from step04_read_host_demand.host_table import _key, align_to_year
    bad = errors(series)
    if bad:
        raise SystemExit(f"{series.building_id}/{series.scenario}: {'; '.join(bad)} (fix the dataset first)")
    solar = np.asarray(solar_times_utc, dtype="datetime64[m]")
    if series.time_kind == "utc":
        # PVGIS samples at a minute offset; pairing with the containing clock
        # hour is an explicit approximation, not exact interval overlap.
        target_hours = solar.astype('datetime64[h]').astype('datetime64[m]')
        positions = np.searchsorted(series.times, target_hours)
        if (positions >= len(series.times)).any() or not np.array_equal(series.times[positions], target_hours):
            raise SystemExit(f"{series.building_id}/{series.scenario}: UTC demand does not cover the solar timestamps. "
                             "Cross-year calendar replay requires a separately documented research scenario; no silent shifting or filling.")
        return series.kwh[positions]
    target = solar if series.time_kind == "utc" else _local_times(solar)
    shifted, _ = align_to_year(series.times, target[0])
    table = dict(zip(_key(shifted), series.kwh))
    use = np.array([table.get(k, np.nan) for k in _key(target)])
    if np.isnan(use).any():
        hour, weekday, _ = dm.local_hours(solar)
        slot = weekday * 24 + hour
        for s in np.unique(slot[np.isnan(use)]):
            same = (slot == s) & ~np.isnan(use)
            use[(slot == s) & np.isnan(use)] = use[same].mean() if same.any() else np.nanmean(use)
    return use


def demand(dataset, building_id, scenario, solar_times_utc, allow_ineligible=False):
    """(hourly kWh, source label) for one building from a loaded dataset, or None if it is not in it."""
    s = dataset.get((building_id, scenario))
    if s is None:
        return None
    if (s.hypothetical or not s.sharing_eligible or s.origin.strip().upper().startswith(('SYNTHETIC', 'SIMULATED'))) and not allow_ineligible:
        raise SystemExit(f"{building_id}/{scenario} is ineligible or synthetic/simulated. "
                         "Synthetic or simulated demand is restricted to explicitly labeled research what-ifs even if an upstream flag says true. "
                         "Use --allow-ineligible-demand only for isolated research tests.")
    return hourly_for(s, solar_times_utc), f"dataset:{s.origin or 'unknown'}:{scenario}"


def report(dataset):
    """One row per building and scenario: rows, kWh a year, peak, origin, sharing flag, issues."""
    return [{"building_id": s.building_id, "scenario": s.scenario, "rows": len(s.kwh),
             "yearly_kwh": round(s.yearly_kwh), "peak_kwh": round(float(np.nanmax(s.kwh)), 2) if len(s.kwh) else None,
             "peak_to_mean": round(float(np.nanmax(s.kwh) / np.nanmean(s.kwh)), 2) if len(s.kwh) and np.nanmean(s.kwh) > 0 else None,
             "origin": s.origin, "typology": s.typology, "sharing_eligible": s.sharing_eligible,
             "usable": not errors(s), "issues": s.issues} for s in dataset.values()]


def main():
    ap = argparse.ArgumentParser(description="Check a demand dataset against Project Notes/references/DEMAND_DATA_CONTRACT.md")
    ap.add_argument("command", choices=["check"])
    ap.add_argument("path")
    ap.add_argument("--json", help="also write the report to this JSON file")
    a = ap.parse_args()
    rows = report(load(a.path))
    for r in rows:
        flag = "OK " if r["usable"] else "BAD"
        print(f"{flag} {r['building_id']:<14} {r['scenario']:<6} {r['rows']:>5} rows {r['yearly_kwh']:>10,} kWh/yr "
              f"peak {r['peak_kwh']:>8} kWh ratio {r['peak_to_mean']}  {r['origin']:<26} source-flag {'yes' if r['sharing_eligible'] else 'NO'}"
              + (f"  | {'; '.join(r['issues'])}" if r["issues"] else ""))
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
