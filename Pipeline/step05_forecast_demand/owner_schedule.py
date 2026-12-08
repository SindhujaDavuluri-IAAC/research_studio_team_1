"""Step 05: the owner's opening schedule (team decision, Breno, 4 Dec 2026).

    py -m step05_forecast_demand.owner_schedule --dataset ..\\Datasets\\synthetic\\offices_pseudo_demand_bcn_2025\\offices_hourly_demand_scenarios.csv --building-id P180 --kind office --out ..\\Datasets\\synthetic\\schedules_bcn_2025\\P180_closed_weekends.csv

The synthetic demand shapes (GoiEner, fitted to Barcelona 2025) already use less at weekends, but not much: P180's
Sunday is 74% of a weekday, Escola Pere IV's 53%. "Closed at weekends" reshapes one building's synthetic year so it
follows the owner's schedule, and keeps its yearly kWh unchanged (modelled, still synthetic, not a meter):

  open day    the synthetic day as it is (its own hourly shape)
  closed day  at most closed_share x the mean open day of that month (all open days of the year if the month
              has none): a CEILING. A day already below it keeps its own hours (only reduce, never raise); a day
              above it becomes a flat base load at the ceiling, spread evenly over 24 h (ASSUMPTION: flat)
  then        every hour x (yearly kWh before / yearly kWh after), so the year's total is unchanged

The schedule (inputs):
  open_weekdays   0 = Monday ... 6 = Sunday
  closed_months   whole months closed (1-12)
  holidays        closed on Barcelona's 2025 public holidays (barcelona_pseudo_demand.HOLIDAYS: Generalitat
                  calendar + the city's 9 Jun and 24 Sep)
  closed_share    closed-day use as a share of an open day, following the demand scenario: low 25%, base 35%,
                  high 45% (ASSUMPTION, Breno, 4 Dec 2026; supported by Price 2010 LBNL, CAIRNE 2026 and Energy
                  Sparks, see SOURCES.md; none is a Barcelona meter)

Defaults (Breno, 4 Dec 2026): offices closed Saturday, Sunday and holidays, open in August; schools also closed in
July and August. CEP9 keeps its real case (not rescheduled). The same schedule applies to GUEST buildings typed
office or school (step 07 candidates --guest-schedule closed_weekends); homes and every other use keep their
typical shape.

Writes the same contract dataset (Project Notes/references/DEMAND_DATA_CONTRACT.md) with only that building's
scenarios, data_origin + "_CLOSED_WEEKENDS", energy_sharing_eligible false (synthetic: research runs only).
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from step05_forecast_demand.barcelona_pseudo_demand import HOLIDAYS
from step05_forecast_demand.baseline_profiles import local_hours

# closed-day use / open day, by demand scenario: ASSUMPTION (Breno, 4 Dec 2026), see the docstring and SOURCES.md
CLOSED_SHARE = {"low": 0.25, "base": 0.35, "high": 0.45}
GUEST_KINDS = ("office", "school")      # guests that follow the closed-at-weekends schedule too
SCHEDULES = {
    "typical": {"label": "Typical (synthetic shape as is)"},
    "closed_weekends": {"label": "Closed at weekends"},
}
DEFAULT_SCHEDULE = "closed_weekends"
DEFAULTS = {
    "office": {"open_weekdays": [0, 1, 2, 3, 4], "closed_months": [], "holidays": True},
    "school": {"open_weekdays": [0, 1, 2, 3, 4], "closed_months": [7, 8], "holidays": True},
}
DEFAULTS["sports"] = DEFAULTS["office"]      # ASSUMPTION: no sports schedule was given; same as an office
SUFFIX = "_CLOSED_WEEKENDS"


def schedule_for(kind, scenario="base"):
    """The default schedule of a use kind, with the closed-day share of the demand scenario."""
    try:
        return {**DEFAULTS[kind], "closed_share": CLOSED_SHARE[scenario]}
    except KeyError:
        raise SystemExit(f"no default schedule for kind {kind!r} / scenario {scenario!r}; "
                         f"known: {sorted(DEFAULTS)} / {sorted(CLOSED_SHARE)}") from None


def local_dates(times_utc):
    """Barcelona-time calendar date of each hour (the same clock as baseline_profiles.local_hours)."""
    t = np.asarray(times_utc, dtype="datetime64[m]")
    month = (t.astype("datetime64[M]").astype(int) % 12) + 1
    offset = np.where((month >= 4) & (month <= 10), 120, 60).astype("timedelta64[m]")
    return (t + offset).astype("datetime64[D]")


def open_hours(times_utc, schedule):
    """True for each hour on an open day of the schedule."""
    _, weekday, month = local_hours(times_utc)
    is_open = np.isin(weekday, schedule["open_weekdays"]) & ~np.isin(month, schedule["closed_months"])
    if schedule.get("holidays"):
        days = local_dates(times_utc)
        hol = np.array([d for y in HOLIDAYS.values() for d in y], dtype="datetime64[D]")
        is_open &= ~np.isin(days, hol)
    return is_open


def day_types(times_utc, schedule):
    """'open' / 'closed' for each hour."""
    return np.where(open_hours(times_utc, schedule), "open", "closed")


def apply(demand, times_utc, schedule):
    """Hourly demand -> the same year on the owner's schedule (yearly kWh unchanged).
    The closed-day share is a CEILING (Breno, 4 Dec 2026): a closed day whose own use is already at or below
    closed_share x the open-day level keeps its own hours (only reduce, never raise); a day above it becomes the
    flat base load at the ceiling."""
    demand = np.asarray(demand, dtype=float)
    is_open = open_hours(times_utc, schedule)
    if not is_open.any():
        raise ValueError("the schedule has no open day")
    days = local_dates(times_utc)
    _, _, month = local_hours(times_utc)
    daily = pd.Series(demand).groupby(days).sum()
    open_day = pd.Series(is_open).groupby(days).all()
    day_month = pd.Series(month).groupby(days).first()
    year_open_mean = daily[open_day].mean()
    month_open_mean = daily[open_day].groupby(day_month[open_day]).mean()
    out = demand.copy()
    closed = ~is_open
    level = np.array([month_open_mean.get(m, year_open_mean) for m in month[closed]])
    ceiling = schedule["closed_share"] * level                   # kWh for the whole closed day
    own_day = daily.reindex(days[closed]).to_numpy()
    out[closed] = np.where(own_day <= ceiling, demand[closed], ceiling / 24.0)
    return out * (demand.sum() / out.sum())


def reshape_dataset(dataset, building_id, kind, closed_share=None):
    """The contract dataset's rows for one building, every scenario reshaped with its own closed-day share
    (or closed_share for every scenario)."""
    d = pd.read_csv(dataset)
    d = d[d.building_id == building_id].copy()
    if d.empty:
        raise SystemExit(f"{building_id} is not in {dataset}")
    parts = []
    for scen, g in d.groupby("scenario", sort=False):
        g = g.copy()
        schedule = schedule_for(kind, scen if scen in CLOSED_SHARE else "base")
        if closed_share is not None:
            schedule["closed_share"] = closed_share
        times = pd.to_datetime(g.timestamp_utc).dt.tz_convert(None).to_numpy()
        g["demand_kwh"] = np.round(apply(g.demand_kwh.to_numpy(), times, schedule), 4)
        g["data_origin"] = g["data_origin"].astype(str) + SUFFIX
        parts.append(g)
    return pd.concat(parts)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dataset", required=True, help="contract dataset holding the building's synthetic year")
    ap.add_argument("--building-id", required=True)
    ap.add_argument("--kind", required=True, choices=sorted(DEFAULTS))
    ap.add_argument("--closed-share", type=float,
                    help=f"closed-day use / open day for every scenario (default by scenario {CLOSED_SHARE}, ASSUMPTION)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows = reshape_dataset(a.dataset, a.building_id, a.kind, a.closed_share)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(a.out, index=False)
    print(f"{a.building_id} ({a.kind}) closed at weekends: {len(rows):,} rows -> {a.out}")


if __name__ == "__main__":
    main()
