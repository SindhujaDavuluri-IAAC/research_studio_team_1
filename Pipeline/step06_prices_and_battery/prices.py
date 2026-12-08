"""Step 06a: read real Spanish electricity prices and line them up with the solar year.

    python -m step06_prices_and_battery.prices --prices data\\prices\\pvpc_hourly.csv --out data\\prices

WHY: in Spain the grid price changes every hour (every 15 minutes on the wholesale market
since 1 Oct 2025). A battery earns money by storing midday solar and using it in the
expensive evening hours, so we need real hourly prices, not one flat price.

THE FILE (made by download_prices.py from REE's free REData API, see Project Notes/references/SOURCES.md):
    datetime,series,eur_mwh
    2023-01-01T00:00:00.000+01:00,PVPC,41.45
Two series are used:
- "PVPC"                 what a small consumer (under 10 kW) pays for each kWh, per hour.
                         We use it as the value of every kWh the host or a guest does NOT
                         buy from the grid. (Big buildings pay differently: see 3.0TD below.)
- "Precio mercado spot"  the OMIE day-ahead (wholesale) price. We use it as the value of a
                         kWh exported to the grid (ASSUMPTION: export is paid at the
                         wholesale price). Hourly until Sep 2025, then 15-minute; we average
                         the quarters of each hour.
We checked this file against OMIE's own files: 99.7% of hours from Jan 2023 to Sep 2025
match to the cent (the rest are the clock-change days).

LINING UP WITH THE SOLAR YEAR: the solar output (step 03) is a "typical year" whose dates
are 2023. For each solar hour we take the price of the same hour in the chosen price year,
moved by whole weeks so a Monday stays a Monday (offices and schools are closed at weekends,
and weekend prices are lower). "typical" = the average of 2023, 2024 and 2025 after this step.

Outputs in --out:
- prices_hourly_solar_year.csv   timestamp_utc, then pvpc_<year> and spot_<year> in EUR/kWh
- prices_summary.json            per year: mean, cheapest and dearest hour, average daily
                                 shape (24 values, local time), and how often the evening
                                 is dearer than midday (the battery's chance to earn)
"""
import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

MADRID = ZoneInfo("Europe/Madrid")
YEARS = (2023, 2024, 2025)
PVPC = "PVPC"
SPOT = "Precio mercado spot"
DEFAULT_FILE = Path("data/prices/pvpc_hourly.csv")


def read_prices(path=DEFAULT_FILE):
    """REE file -> {series: {UTC hour as datetime64[h]: EUR/kWh}}. 15-minute values are averaged per hour."""
    sums = defaultdict(lambda: defaultdict(float))
    counts = defaultdict(lambda: defaultdict(int))
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t = datetime.fromisoformat(r["datetime"]).astimezone(timezone.utc).replace(tzinfo=None)
            h = np.datetime64(t.replace(minute=0, second=0, microsecond=0), "h")
            sums[r["series"]][h] += float(r["eur_mwh"]) / 1000.0     # EUR/MWh -> EUR/kWh
            counts[r["series"]][h] += 1
    return {s: {h: v / counts[s][h] for h, v in d.items()} for s, d in sums.items()}


def _fill(series_by_hour, wanted):
    """Values at the wanted UTC hours; a missing hour takes the same hour a week earlier or later."""
    out = np.empty(len(wanted))
    week = np.timedelta64(168, "h")
    for k, h in enumerate(wanted):
        v = series_by_hour.get(h)
        for step in (week, -week, 2 * week, -2 * week):
            if v is not None:
                break
            v = series_by_hour.get(h - step)
        out[k] = np.nan if v is None else v
    return out


def to_solar_year(series_by_hour, solar_times, year):
    """Price of each solar hour, taken from `year`, keeping weekdays (whole-week shift)."""
    hours = np.asarray(solar_times, dtype="datetime64[h]")
    # the calendar year of the MIDDLE hour: a UTC clock for a local year starts at 23:00 of the year before
    solar_year = int(hours[len(hours) // 2].astype("datetime64[Y]").astype(int)) + 1970
    days = (np.datetime64(f"{year}-01-01") - np.datetime64(f"{solar_year}-01-01")).astype(int)
    weeks = int(round(days / 7))
    shifted = hours + np.timedelta64(weeks * 168, "h")
    return _fill(series_by_hour, shifted)


def solar_year_prices(prices, solar_times, years=YEARS):
    """-> {"pvpc": {year or "typical": array}, "spot": {...}} in EUR/kWh, one value per solar hour."""
    out = {}
    for key, name in (("pvpc", PVPC), ("spot", SPOT)):
        if name not in prices:
            raise SystemExit(f"Series '{name}' is not in the price file. Re-run download_prices.py.")
        per_year = {y: to_solar_year(prices[name], solar_times, y) for y in years}
        per_year["typical"] = np.nanmean(np.vstack(list(per_year.values())), axis=0)
        out[key] = per_year
    return out


def local_hour(times_utc):
    """Local (Madrid) clock hour and weekday (0 = Monday) of UTC times, with real daylight saving."""
    hours, days = [], []
    for t in np.asarray(times_utc, dtype="datetime64[m]"):
        lt = datetime.fromisoformat(str(t)).replace(tzinfo=timezone.utc).astimezone(MADRID)
        hours.append(lt.hour)
        days.append(lt.weekday())
    return np.array(hours), np.array(days)


# --- Tariff periods (what the hours are called on a bill) -----------------------------------
# 2.0TD (supplies up to 15 kW, includes PVPC homes). Source: Selectra PVPC page (Project Notes/references/SOURCES.md).
# Weekends are always off-peak. National holidays are also off-peak; not modelled here.
def period_2_0td(hour, weekday):
    """'P1' peak, 'P2' mid, 'P3' off-peak."""
    if weekday >= 5 or hour < 8:
        return "P3"
    if 10 <= hour < 14 or 18 <= hour < 22:
        return "P1"
    return "P2"


# 3.0TD (over 15 kW: most offices, schools, hotels). Six periods by season and hour, Peninsula (8 Dec 2026).
# Source: CNMC Circular 3/2020, art. 7.2 (memo https://www.cnmc.es/sites/default/files/2875531_0.pdf).
# Seasons: high = Jan, Feb, Jul, Dec; medium-high = Mar, Nov; medium = Jun, Aug, Sep; low = Apr, May, Oct.
# Weekdays: 00-08 = P6; peak hours 09-14 and 18-22, flat hours 08-09, 14-18 and 22-24.
# High: peak P1 / flat P2; medium-high: P2 / P3; medium: P3 / P4; low: P4 / P5.
# Saturdays, Sundays, 6 January and national holidays: P6 all day.
SEASON_3_0TD = {1: "high", 2: "high", 7: "high", 12: "high",
                3: "mid_high", 11: "mid_high",
                6: "mid", 8: "mid", 9: "mid",
                4: "low", 5: "low", 10: "low"}
_PEAK_MID = {"high": ("P1", "P2"), "mid_high": ("P2", "P3"), "mid": ("P3", "P4"), "low": ("P4", "P5")}
# (month, day). CNMC art. 7.2 counts the national holidays "excluding the substitutable ones and those without a fixed
# date" (so not Good Friday), plus 6 January. ASSUMPTION: this list of fixed-date national holidays, the same every year.
NATIONAL_HOLIDAYS_3_0TD = {(1, 1), (1, 6), (5, 1), (8, 15), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)}


def period_3_0td(hour, weekday, month, day=None):
    """'P1' (dearest) .. 'P6' (cheapest) for a local clock hour. Weekends, 6 January, national holidays (when day is
    given) and 00-08 h are P6."""
    if weekday >= 5 or hour < 8 or (day is not None and (month, day) in NATIONAL_HOLIDAYS_3_0TD):
        return "P6"
    peak, mid = _PEAK_MID[SEASON_3_0TD[month]]
    return peak if (9 <= hour < 14 or 18 <= hour < 22) else mid


def periods_3_0td(times_utc):
    """The 3.0TD period of every UTC hour (Madrid clock, real daylight saving)."""
    out = []
    for t in np.asarray(times_utc, dtype="datetime64[m]"):
        lt = datetime.fromisoformat(str(t)).replace(tzinfo=timezone.utc).astimezone(MADRID)
        out.append(period_3_0td(lt.hour, lt.weekday(), lt.month, lt.day))
    return np.array(out)


# 2026 tolls + charges for 3.0TD [CNMC Resolución 18 Dec 2025, BOE-A-2025-26348 (tolls); Orden TED/1524/2025,
# BOE-A-2025-26705 (charges); values as summed in https://vedraerp.es/guias/peajes-cargos-2026/].
TOLLS_3_0TD_2026 = {
    "power_eur_per_kw_yr": {"P1": 20.376927, "P2": 10.617621, "P3": 4.481534, "P4": 3.886333, "P5": 2.513851, "P6": 1.442287},
    "energy_eur_per_kwh": {"P1": 0.063352, "P2": 0.038914, "P3": 0.019279, "P4": 0.009795, "P5": 0.004706, "P6": 0.002898},
}
RETAIL_MARGIN_3_0TD = {"value": 0.010, "low": 0.005, "high": 0.020}   # EUR/kWh over spot, ASSUMPTION
# Electricity tax [Ley 38/1992, art. 99]: 5.11269632 %. The temporary 0.5 % rate (RDL 7/2026, AEAT page
# https://sede.agenciatributaria.gob.es/Sede/impuestos-especiales-medioambientales/impuesto-especial-sobre-electricidad/medidas-tributarias-combatir-crisis-energetica-electricidad.html)
# is ignored. VAT 21 % [Ley 37/1992] on top for buildings that cannot deduct it.
ELECTRICITY_TAX = 0.0511269632
VAT = 0.21
# ASSUMPTION: offices deduct VAT; the public bodies (schools, fire station, social services) and homes are final consumers.
VAT_DEDUCTIBLE_KINDS = {"office"}


def tax_factor(kind):
    """What a building pays on top of its pre-tax energy price: 1.0511269632 x (1.21 unless it deducts VAT)."""
    return (1 + ELECTRICITY_TAX) * (1.0 if kind in VAT_DEDUCTIBLE_KINDS else 1 + VAT)


def price_3_0td(times_utc, spot, margin=RETAIL_MARGIN_3_0TD["value"], periods=None):
    """3.0TD energy price per hour, before taxes: hourly spot + retailer margin + that hour's period toll and charges.
    Self-consumption avoids all of it (RD 244/2019 art. 17.1; Ley 24/2013 art. 9.5); the power term is not avoided."""
    periods = periods_3_0td(times_utc) if periods is None else periods
    toll = np.array([TOLLS_3_0TD_2026["energy_eur_per_kwh"][p] for p in periods])
    return np.asarray(spot, float) + margin + toll


def power_term_3_0td(demand_kwh, periods):
    """Yearly 3.0TD power term before taxes (printed for the bill only: solar does not change it). ASSUMPTION: the
    contracted power in each period is the highest hourly demand in that period, rounded up to 1 kW, and kept
    P1 <= P2 <= ... <= P6 as the tariff requires. -> (EUR a year, {period: kW})."""
    demand = np.asarray(demand_kwh, float)
    kw, run = {}, 0.0
    for p in ("P1", "P2", "P3", "P4", "P5", "P6"):
        m = demand[periods == p]
        run = max(run, float(np.ceil(m.max())) if m.size else 0.0)
        kw[p] = run
    return sum(kw[p] * TOLLS_3_0TD_2026["power_eur_per_kw_yr"][p] for p in kw), kw


# NOTE: the tool's default stays PVPC for everyone (team decision, 15 Nov 2026). The 3.0TD price above is a what-if:
# step08 roi.py --tariff 3.0td, and this module's --tariff 3.0td writes prices_3_0td_solar_year.csv.


def summarise(times_utc, sy):
    hours, days = local_hour(times_utc)
    out = {}
    for y, p in sy["pvpc"].items():
        shape = [round(float(np.nanmean(p[hours == h])), 4) for h in range(24)]
        n_days = len(p) // 24
        # evening (19-21 h local) dearer than midday (12-14 h local), day by day
        day_idx = np.arange(len(p)) // 24
        mid = np.array([np.nanmean(p[(day_idx == d) & (hours >= 12) & (hours < 15)]) for d in range(n_days)])
        eve = np.array([np.nanmean(p[(day_idx == d) & (hours >= 19) & (hours < 22)]) for d in range(n_days)])
        key = str(y)
        out[key] = {"pvpc_mean_eur_kwh": round(float(np.nanmean(p)), 4),
                    "pvpc_min_eur_kwh": round(float(np.nanmin(p)), 4),
                    "pvpc_max_eur_kwh": round(float(np.nanmax(p)), 4),
                    "spot_mean_eur_kwh": round(float(np.nanmean(sy["spot"][y])), 4),
                    "pvpc_by_local_hour": shape,
                    "days_evening_dearer_than_midday": int((eve > mid).sum()),
                    "mean_evening_minus_midday_eur_kwh": round(float(np.nanmean(eve - mid)), 4)}
    return out


def write(out_dir, times_utc, sy):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    keys = [(k, y) for k in ("pvpc", "spot") for y in sy[k]]
    with open(out_dir / "prices_hourly_solar_year.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp_utc"] + [f"{k}_{y}" for k, y in keys])
        for h, t in enumerate(times_utc):
            w.writerow([str(t) + ":00Z"] + [round(float(sy[k][y][h]), 5) for k, y in keys])
    s = summarise(times_utc, sy)
    (out_dir / "prices_summary.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
    return s


def read_solar_year_prices(path):
    """prices_hourly_solar_year.csv -> same dict as solar_year_prices(), plus "times": the file's UTC hours
    (datetime64[m]), so check_clock() can make sure they are the host's hours."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = {"pvpc": {}, "spot": {}}
    for col in rows[0]:
        if col == "timestamp_utc":
            continue
        kind, y = col.split("_", 1)
        out[kind][int(y) if y.isdigit() else y] = np.array([float(r[col]) for r in rows])
    out["times"] = np.array([r["timestamp_utc"].rstrip("Z")[:16] for r in rows], dtype="datetime64[m]")
    return out


def check_clock(sy, host_times, where="the price file"):
    """Stop unless the price rows are exactly the host's hours, in order. Prices are used row by row, so one
    hour off (e.g. a 2023 price file with a host on a 2025 clock) would price every hour wrongly.
    Make a price file on the host's own clock with step06 replay_prices.py."""
    times = sy.get("times")
    host = np.asarray(host_times, dtype="datetime64[m]")
    if times is None or len(times) != len(host) or not np.array_equal(times, host):
        first = str(times[0]) if times is not None and len(times) else "?"
        raise SystemExit(f"{where} has {0 if times is None else len(times)} hours starting {first}; the host has "
                         f"{len(host)} starting {host[0] if len(host) else '?'}. They must be the same hours. "
                         f"Run step06_prices_and_battery.replay_prices for this host.")


def main():
    from step04_read_host_demand.host_table import read_hourly
    ap = argparse.ArgumentParser(description="Step 06a: real hourly prices on the solar year")
    ap.add_argument("--prices", default=str(DEFAULT_FILE), help="REE file from download_prices.py")
    ap.add_argument("--solar", default="examples/cep9_hourly.csv",
                    help="any step 03 <name>_hourly.csv (only its hours are used)")
    ap.add_argument("--out", default="data/prices")
    ap.add_argument("--tariff", choices=["pvpc", "3.0td"], default="pvpc",
                    help="3.0td: also write prices_3_0td_solar_year.csv (spot + margin + toll, before taxes; a what-if)")
    args = ap.parse_args()
    times, _ = read_hourly(args.solar)
    sy = solar_year_prices(read_prices(args.prices), times)
    s = write(args.out, times, sy)
    for y, v in s.items():
        print(f"{y:>8}: PVPC mean {v['pvpc_mean_eur_kwh']:.3f} EUR/kWh (from {v['pvpc_min_eur_kwh']:.3f} "
              f"to {v['pvpc_max_eur_kwh']:.3f}); evening dearer than midday on "
              f"{v['days_evening_dearer_than_midday']} of 365 days")
    if args.tariff == "3.0td":
        periods = periods_3_0td(times)
        with open(Path(args.out) / "prices_3_0td_solar_year.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["timestamp_utc", "period"] + [f"price_3_0td_{y}" for y in sy["spot"]])
            cols = [price_3_0td(times, sy["spot"][y], periods=periods) for y in sy["spot"]]
            for h, t in enumerate(times):
                w.writerow([str(t) + ":00Z", periods[h]] + [round(float(c[h]), 5) for c in cols])
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()
