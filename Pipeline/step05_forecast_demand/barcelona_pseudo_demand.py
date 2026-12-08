"""Barcelona-adjusted pseudo hourly demand: real GoiEner meters reshaped to Barcelona 2025.

WHAT IT MAKES
  A year (default 2025) of HOURLY kWh for a few hundred "pseudo" supply points. Each one is a
  real Spanish smart meter from GoiEner (Basque Country / Navarre), moved onto the 2025
  calendar and then reshaped so that, all together, homes and non-homes follow what Barcelona
  actually used in 2025 (Open Data BCN, from Datadis meters):
    - day by day (seasons, weekends, holidays, heat waves, the 28 Apr 2025 blackout is removed),
    - in each 6-hour band of the day (00-06, 06-12, 12-18, 18-24).
  Every member keeps its own ups and downs (it is a real meter), so the dataset can be used as
  guests/members in steps 07-08 (hourly demand against the roof's solar).

THE METHOD, in 5 steps (details and ASSUMPTIONS in README.md, section "Barcelona pseudo demand")
  1. Barcelona targets: daily kWh per group (homes = 'Residencial'; non-homes = 'Serveis' +
     'Indústria' + 'No especificat') and per 6-hour band. Bad days (data gaps, double counts)
     are found by comparing each day with similar days around it and replaced. Months with no
     data (December 2025) are copied from the year before, by day type, scaled by the
     November-to-November change.
  2. GoiEner members: a random sample per building type (CNAE code), without on-site solar.
     For each member the latest 365 days of its file are used.
  3. Calendar: each target day gets a source day of the same month and the same day type
     (working day / Saturday / Sunday or holiday), in order, so the source sequence is kept.
  4. Shape fit: for every day and group, one smooth hourly factor curve (4 knots at the band
     centres, straight lines between them) is solved so the group's total in each band matches
     Barcelona's share exactly. The same curve multiplies every member of the group, so each
     member keeps its own character.
  5. Outputs: members' hourly kWh (their own size kept), per-type profiles per 1 kWh/yr, the
     group totals scaled to the Barcelona area's real kWh, and a report with every check.

RUN (from pipeline\\, venv active; downloads the Barcelona CSVs itself):
  python -m step05_forecast_demand.barcelona_pseudo_demand --metadata data\\goiener\\metadata.csv --series-dir data\\goiener\\imp-post --out data\\pseudo_demand_bcn_2025

SOURCES
  GoiEner smart meters data, Zenodo 10.5281/zenodo.7362094 (CC BY 4.0 on the record), files
  imp-pre / imp-in / imp-post: hourly kWh per supply point, timestamps in Spanish local clock
  time (checked: the 02:00 hour of 28 Mar 2021, which does not exist in local time, is
  'imputed' in all 43 files we opened).
  Open Data BCN, dataset consum-electricitat-bcn (CC BY 4.0, from Datadis): daily kWh per postal
  code, sector and 6-hour band. The title says MWh but the values are kWh: 2024 sums to
  5,998,510,712, i.e. 6.0 TWh for the city, which matches Barcelona's yearly use; in MWh it
  would be 6,000 TWh, about 24 times Spain's whole yearly electricity demand (about 250 TWh).
  Barcelona 2025 holidays: Generalitat 2025 work calendar + the city's two local holidays
  (9 Jun, 24 Sep), as listed by betevé, 'Calendari laboral 2025 a Catalunya i Barcelona'.
"""
import argparse
import csv
import io
import json
import re
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from step05_forecast_demand.train_profile_model import cnae_group

CKAN = "https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_show"
DATASET = "consum-electricitat-bcn"
TIMEOUT = 300
GROUPS = ("home", "nonres")
BAND_CENTRES = np.array([2.5, 8.5, 14.5, 20.5])   # middle of 00-06, 06-12, 12-18, 18-24

# Barcelona holidays (Sundays-like days). 2025: betevé 'Calendari laboral 2025' (Generalitat
# calendar + local 9 Jun and 24 Sep). 2024 Dec only matters for the December fill.
HOLIDAYS = {
    2024: ["2024-01-01", "2024-01-06", "2024-03-29", "2024-04-01", "2024-05-01", "2024-05-20",
           "2024-06-24", "2024-08-15", "2024-09-11", "2024-09-24", "2024-10-12", "2024-11-01",
           "2024-12-06", "2024-12-25", "2024-12-26"],
    2025: ["2025-01-01", "2025-01-06", "2025-04-18", "2025-04-21", "2025-05-01", "2025-06-09",
           "2025-06-24", "2025-08-15", "2025-09-11", "2025-09-24", "2025-11-01", "2025-12-06",
           "2025-12-08", "2025-12-25", "2025-12-26"],
}
# ASSUMPTION: for the GoiEner source days we only know the Spanish national fixed-date
# holidays (regional ones differ by province), so only these count as holidays there.
NATIONAL_FIXED = ["01-01", "01-06", "05-01", "08-15", "10-12", "11-01", "12-06", "12-08", "12-25"]

# ASSUMPTION: a day is 'bad' if its total is below 70% or above 140% of the median of the
# same day type within 28 days either side (real holidays compare with Sundays, so they pass).
BAD_LOW, BAD_HIGH, WINDOW_DAYS = 0.70, 1.40, 28
# ASSUMPTION: smooth factors are kept between these limits; outside them we fall back to one
# flat factor per band (exact, but with a small step at 06, 12, 18 h).
FACTOR_MIN, FACTOR_MAX = 0.2, 5.0
DEFAULT_PER_TYPE = {"household": 200}
SPIKE_FACTOR = 2.0   # see cap_spikes
MIN_KWH = {"household": 300.0, "other": 1000.0}   # see unusable
MIN_HOURS_WITH_USE = 0.8
MIN_MIDDAY_SHARE = 0.10
POST_COVID_FROM = "2021-06-01"   # GoiEner imp-in ends 30 May 2021; imp-post is after   # every other type: --members-per-type


# ---------------------------------------------------------------- 1. Barcelona targets
def sector_group(name):
    n = (name or "").lower()
    return "home" if "resid" in n else "nonres"   # Serveis, Indústria, No especificat


def band_index(text):
    m = re.search(r"(\d{1,2}):\d{2}", text or "")
    return min(int(m.group(1)) // 6, 3) if m else None   # 'No consta' -> None


def read_bcn_csv(text, postal=None):
    """Open Data BCN CSV text -> DataFrame date, group, b0..b3 (kWh), summed over postal codes.
    Rows with 'No consta' (no band) are spread over the 4 bands in proportion to that day's
    other rows of the same group (ASSUMPTION; 0.03% of 2025 kWh)."""
    rd = csv.reader(io.StringIO(text.lstrip("﻿")))
    head = [re.sub(r"^\d+\.", "", h.strip()).lower() for h in next(rd)]
    col = {k: next(i for i, h in enumerate(head) if k in h) for k in ("data", "codi_postal", "sector", "tram", "valor")}
    keep = {p.zfill(5) for p in postal} if postal else None
    acc, nob = {}, {}
    for r in rd:
        if len(r) < len(head):
            continue
        if keep and r[col["codi_postal"]].strip().zfill(5) not in keep:
            continue
        try:
            v = float(r[col["valor"]].replace(",", "."))
            d = r[col["data"]][:10]
        except ValueError:
            continue
        key = (d, sector_group(r[col["sector"]]))
        b = band_index(r[col["tram"]])
        if b is None:
            nob[key] = nob.get(key, 0.0) + v
        else:
            acc.setdefault(key, np.zeros(4))[b] += v
    for key, v in nob.items():
        bands = acc.setdefault(key, np.zeros(4))
        bands += v * (bands / bands.sum() if bands.sum() > 0 else 0.25)
    rows = [{"date": pd.Timestamp(d), "group": g, **{f"b{i}": x[i] for i in range(4)}} for (d, g), x in acc.items()]
    return pd.DataFrame(rows).sort_values(["group", "date"]).reset_index(drop=True)


def day_type(d, holidays):
    d = pd.Timestamp(d)
    if d.strftime("%Y-%m-%d") in holidays or d.weekday() == 6:
        return "sunday_holiday"
    return "saturday" if d.weekday() == 5 else "workday"


def clean_targets(raw, year, prev_raw=None):
    """Full calendar of daily band targets per group, with bad and missing days replaced.
    Returns DataFrame date, group, day_type, b0..b3, total, status ('ok' | 'replaced: ...')."""
    hol = set(HOLIDAYS.get(year, []))
    days = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
    out = []
    for g in GROUPS:
        t = raw[raw.group == g].set_index("date").reindex(days)[["b0", "b1", "b2", "b3"]]
        t["total"] = t.sum(axis=1, min_count=4)
        t["day_type"] = [day_type(d, hol) for d in days]
        t["status"] = np.where(t.total.isna(), "missing", "ok")
        # flag bad days against the median of the same day type nearby
        for d in days:
            if t.at[d, "status"] != "ok":
                continue
            near = t[(abs((t.index - d).days) <= WINDOW_DAYS) & (t.index != d) & (t.day_type == t.at[d, "day_type"])].total.dropna()
            if len(near) >= 3:
                ratio = t.at[d, "total"] / near.median()
                if not BAD_LOW <= ratio <= BAD_HIGH:
                    t.at[d, "status"] = f"bad ({ratio:.2f} x similar days)"
        good = t.status == "ok"
        month_cover = good.groupby(t.index.month).mean()
        prev = None
        if prev_raw is not None and not prev_raw.empty:
            prev = prev_raw[prev_raw.group == g].set_index("date")[["b0", "b1", "b2", "b3"]]
            prev_hol = set(HOLIDAYS.get(year - 1, []))
        for d in days[~good.values]:
            why = t.at[d, "status"]
            if month_cover[d.month] >= 0.5 or prev is None:
                near = t[good & (abs((t.index - d).days) <= WINDOW_DAYS) & (t.day_type == t.at[d, "day_type"])]
                near = near.iloc[np.argsort(abs((near.index - d).days))[:4]]
                t.loc[d, ["b0", "b1", "b2", "b3"]] = near[["b0", "b1", "b2", "b3"]].mean().values
                t.at[d, "status"] = f"replaced ({why}): mean of {len(near)} nearest same-type days"
            else:   # whole month missing: same month last year, same day type, nearest day of month
                cand = prev[(prev.index.month == d.month)]
                cand = cand[[day_type(x, prev_hol) == t.at[d, "day_type"] for x in cand.index]]
                src = cand.index[np.argmin(abs(cand.index.day - d.day))]
                ratio = _month_ratio(t[good], prev, d.month - 1 if d.month > 1 else 12)
                t.loc[d, ["b0", "b1", "b2", "b3"]] = cand.loc[src].values * ratio
                t.at[d, "status"] = f"filled ({why}): {src.date()} x {ratio:.3f} (previous-month change vs a year before)"
        t["total"] = t[["b0", "b1", "b2", "b3"]].sum(axis=1)
        out.append(t.assign(group=g).rename_axis("date").reset_index())
    return pd.concat(out, ignore_index=True)


def _month_ratio(cur_good, prev, month):
    """Mean kWh/day in `month` this year over the same month last year (cleaned days only)."""
    a = cur_good[cur_good.index.month == month][["b0", "b1", "b2", "b3"]].sum(axis=1).mean()
    b = prev[prev.index.month == month].sum(axis=1).mean()
    return float(a / b) if b and not np.isnan(a) else 1.0


def download_bcn(year):
    """{year: csv text} for `year` and the year before (for a missing December)."""
    import requests
    r = requests.get(CKAN, params={"id": DATASET}, timeout=TIMEOUT)
    r.raise_for_status()
    urls = {}
    for x in r.json()["result"]["resources"]:
        m = re.search(r"(20\d\d)", (x.get("name") or "") + " " + (x.get("url") or ""))
        if m and (x.get("format") or "").lower() == "csv":
            urls[int(m.group(1))] = x["url"]
    print(f"Open Data BCN years available: {sorted(urls)}")
    if year not in urls:
        raise SystemExit(f"No {year} file. Use --year with one of {sorted(urls)}")
    texts = {}
    for y in (year, year - 1):
        if y in urls:
            print(f"downloading {y} ...", flush=True)
            resp = requests.get(urls[y], timeout=TIMEOUT)
            resp.raise_for_status()
            resp.encoding = "utf-8"
            texts[y] = resp.text
    return texts


# ---------------------------------------------------------------- 2-3. GoiEner members
# The columns this loader reads, checked on the real files on 8 Dec 2026 (Zenodo record 7362094, version 1:
# metadata.csv and the first imp-post files; a series file has timestamp,kWh,imputed).
GOIENER_SERIES_COLUMNS = ("timestamp", "kWh")
GOIENER_METADATA_COLUMNS = ("user", "cnae", "self_consumption_type", "p1", "province")   # the ones read below


def check_columns(columns, expected, where):
    """Stop with the real column names when a GoiEner file does not have the columns this loader reads."""
    missing = [c for c in expected if c not in columns]
    if missing:
        raise SystemExit(f"{where}: GoiEner columns {missing} not found. The file has {list(columns)}; "
                         f"expected {list(expected)} (step05_forecast_demand/barcelona_pseudo_demand.py)")


def read_local_series(path):
    """GoiEner imp-* csv -> hourly kWh Series indexed by naive LOCAL clock time."""
    check_columns(pd.read_csv(path, nrows=0).columns, GOIENER_SERIES_COLUMNS, path)
    df = pd.read_csv(path, usecols=list(GOIENER_SERIES_COLUMNS))
    s = pd.Series(pd.to_numeric(df.kWh, errors="coerce").values, index=pd.to_datetime(df.timestamp))
    return s[~s.index.duplicated()].dropna()


def last_year_days(s):
    """Latest 365 days with all 24 hours -> DataFrame (index = date, 24 columns), or None."""
    s = s[s.index.minute == 0]
    days = s.groupby(s.index.normalize())
    full = days.size()
    full = full[full == 24].index
    if len(full) < 330:
        return None
    end = full.max()
    keep = full[full > end - pd.Timedelta(days=365)]
    if len(keep) < 330:
        return None
    sub = s[s.index.normalize().isin(keep)]
    mat = pd.DataFrame({"d": sub.index.normalize(), "h": sub.index.hour, "v": sub.values}).pivot(index="d", columns="h", values="v")
    return mat.reindex(columns=range(24))


def unusable(mat, btype):
    """Why a member's year can't be used, or None. ASSUMPTIONS, added after the first real run:
    - too little use: under MIN_KWH[household] / MIN_KWH[other] kWh a year (empty or nearly empty
      meters: one had 1.52 kWh in a single hour, which became 3% of the office profile's year once
      scaled to 1 kWh);
    - too few hours with use: under MIN_HOURS_WITH_USE of the hours above 0;
    - not a building: non-homes with under MIN_MIDDAY_SHARE of their kWh between 10:00 and 16:00
      (night-only meters such as street lighting, which CNAE 84 public administration includes)."""
    v = mat.values
    kwh = float(np.nansum(v))
    if kwh < MIN_KWH["household" if btype == "household" else "other"]:
        return "too little use"
    if np.mean(v > 0) < MIN_HOURS_WITH_USE:
        return "too few hours with use"
    if btype != "household" and np.nansum(v[:, 10:16]) / kwh < MIN_MIDDAY_SHARE:
        return "night-only meter"
    return None


def cap_spikes(mat):
    """Cap one-hour meter spikes. ASSUMPTION: an hour above SPIKE_FACTOR x the member's 99.9th
    percentile hour (its ~9th highest hour of the year) is a bad reading, not real use; it is set
    to that cap. Found on the first real run: single hours of ~10x a member's normal peak.
    Returns (capped matrix, hours capped, kWh removed)."""
    v = mat.values
    cap = SPIKE_FACTOR * np.nanpercentile(v, 99.9)
    over = v > cap
    if cap <= 0 or not over.any():
        return mat, 0, 0.0
    removed = float(np.nansum(v[over] - cap))
    return mat.clip(upper=cap), int(over.sum()), removed


def source_day_type(d):
    d = pd.Timestamp(d)
    if d.strftime("%m-%d") in NATIONAL_FIXED or d.weekday() == 6:
        return "sunday_holiday"
    return "saturday" if d.weekday() == 5 else "workday"


def map_calendar(target_days, target_types, source_days):
    """For each target day, a source day with the same month and day type (k-th to k-th, cycling).
    Falls back to Sunday-type days, then to any day of the month."""
    src = pd.DataFrame({"d": source_days, "m": source_days.month, "t": [source_day_type(x) for x in source_days]})
    counters, out = {}, []
    for d, t in zip(target_days, target_types):
        for want in (t, "sunday_holiday", None):
            pool = src[(src.m == d.month) & ((src.t == want) if want else True)].d
            if len(pool):
                break
        if not len(pool):   # month absent in source year: nearest month
            pool = src.iloc[np.argsort(abs(src.m - d.month))[:20]].d
        k = counters.get((d.month, t), 0)
        counters[(d.month, t)] = k + 1
        out.append(pool.iloc[k % len(pool)])
    return out


def pick_members(metadata, series_dir, per_type, seed=0, per_type_overrides=None):
    meta = pd.read_csv(metadata)
    check_columns(meta.columns, GOIENER_METADATA_COLUMNS, metadata)
    meta["btype"] = meta.cnae.map(lambda c: cnae_group(int(c)) if pd.notna(c) else "other")
    # ASSUMPTION: supply points with any self-consumption code have their own solar, so their
    # imports are net of it; they are left out.
    sc = pd.to_numeric(meta.self_consumption_type, errors="coerce").fillna(0)
    meta = meta[sc == 0]
    files = {p.stem: p for p in Path(series_dir).rglob("*.csv")}
    meta = meta[meta.user.isin(list(files))]
    if meta.empty:
        raise SystemExit(f"No GoiEner file in {series_dir} matches metadata 'user'. Check the folder.")
    caps = {**DEFAULT_PER_TYPE, **(per_type_overrides or {})}
    rng = np.random.default_rng(seed)
    chosen = []
    for t, g in meta.groupby("btype"):
        n = min(len(g), caps.get(t, per_type))
        chosen.append(g.iloc[rng.permutation(len(g))[: int(n * 2) + 10]])   # spares for short or unusable files
    return pd.concat(chosen), files, caps


def build_members(cands, files, caps, per_type, target_days, target_types):
    cols, info, skipped = {}, [], {}
    for t, g in cands.groupby("btype"):
        want, got = min(len(g), caps.get(t, per_type)), 0
        for _, row in g.iterrows():
            if got >= want:
                break
            mat = last_year_days(read_local_series(files[row.user]))
            why = "under 330 complete days" if mat is None else unusable(mat, t)
            if why:
                skipped[(t, why)] = skipped.get((t, why), 0) + 1
                continue
            kwh_raw = float(np.nansum(mat.values))
            mat, n_capped, kwh_capped = cap_spikes(mat)
            src = map_calendar(target_days, target_types, mat.index)
            got += 1
            mid = f"{t}_{got:03d}"
            cols[mid] = mat.loc[src].values.ravel()
            info.append({"member_id": mid, "goiener_user": row.user, "btype": t,
                         "group": "home" if t == "household" else "nonres", "cnae": row.cnae,
                         "contracted_kw": row.p1, "province": row.province,
                         "source_first_day": str(mat.index.min().date()), "source_last_day": str(mat.index.max().date()),
                         "kwh_year_source": round(kwh_raw, 1), "spike_hours_capped": n_capped,
                         "spike_kwh_removed": round(kwh_capped, 1)})
        left_out = {w: n for (tt, w), n in skipped.items() if tt == t}
        print(f"  {t}: {got} members" + (f" (left out: {left_out})" if left_out else ""), flush=True)
        if got < want:
            print(f"  WARNING: {t} has only {got} usable members of {want} wanted")
    return pd.DataFrame(cols), pd.DataFrame(info), {f"{t}: {w}": n for (t, w), n in skipped.items()}


# ---------------------------------------------------------------- 4. shape fit
def _weights():
    """W[h, j]: weight of knot j at hour h (circular straight lines between band centres)."""
    W = np.zeros((24, 4))
    for h in range(24):
        x = h + 0.5
        for j in range(4):
            dist = abs((x - BAND_CENTRES[j] + 12) % 24 - 12)
            W[h, j] = max(0.0, 1 - dist / 6)
    return W


W = _weights()


def day_factors(x, target):
    """Hourly factors f (24) so that sum over each band of f*x equals target (4 kWh values).
    Smooth (4 knots) when possible, else one flat factor per band. Returns (f, smooth?)."""
    A = np.array([[np.sum(W[b * 6:(b + 1) * 6, j] * x[b * 6:(b + 1) * 6]) for j in range(4)] for b in range(4)])
    try:
        k = np.linalg.solve(A, target)
        f = W @ k
        if np.all(f >= FACTOR_MIN) and np.all(f <= FACTOR_MAX):
            return f, True
    except np.linalg.LinAlgError:
        pass
    sums = x.reshape(4, 6).sum(axis=1)
    flat = np.divide(target, sums, out=np.ones(4), where=sums > 0)
    return np.repeat(flat, 6), False


def fit_group(raw, targets):
    """raw: (days*24, n) member kWh; targets: (days, 4) Barcelona kWh. Returns adjusted, stats.
    The group's yearly kWh is kept; only how it is spread over days and bands changes."""
    days = targets.shape[0]
    pool = raw.sum(axis=1).reshape(days, 24)
    scale = pool.sum() / targets.sum()
    out = raw.copy()
    smooth = 0
    for d in range(days):
        f, ok = day_factors(pool[d], targets[d] * scale)
        smooth += ok
        out[d * 24:(d + 1) * 24] *= f[:, None]
    return out, {"days_smooth": smooth, "days_flat_bands": days - smooth}


# ---------------------------------------------------------------- 5. outputs
def band_shares(hourly_by_day):
    b = hourly_by_day.reshape(-1, 4, 6).sum(axis=2)
    return b.sum(axis=0) / b.sum()


def run(metadata, series_dir, out, year=2025, postal=None, per_type=30, seed=0, bcn_texts=None, households=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    print("1/5 Barcelona targets", flush=True)
    texts = bcn_texts or download_bcn(year)
    raw = read_bcn_csv(texts[year], postal)
    prev = read_bcn_csv(texts[year - 1], postal) if year - 1 in texts else None
    tg = clean_targets(raw, year, prev)
    tg.to_csv(out / "barcelona_daily_targets.csv", index=False, float_format="%.1f")
    days = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
    types = tg[tg.group == "home"].day_type.tolist()

    print("2/5 picking GoiEner members", flush=True)
    over = {"household": households} if households else None
    cands, files, caps = pick_members(metadata, series_dir, per_type, seed, over)
    print("3/5 moving them onto the calendar", flush=True)
    raw_m, info, skipped = build_members(cands, files, caps, per_type, days, types)

    print(f"spike cap: {int((info.spike_hours_capped > 0).sum())} of {len(info)} members had hours capped, "
          f"{int(info.spike_hours_capped.sum())} hours, {info.spike_kwh_removed.sum():,.0f} kWh "
          f"({100 * info.spike_kwh_removed.sum() / info.kwh_year_source.sum():.2f}% of their kWh)")
    old = info[pd.to_datetime(info.source_last_day) < pd.Timestamp(POST_COVID_FROM)]
    if len(old):
        print(f"WARNING: {len(old)} of {len(info)} members end before {POST_COVID_FROM} (COVID or earlier data). "
              "Use the imp-post files for habits closest to 2025.")
    print("4/5 fitting each day to Barcelona", flush=True)
    adj = raw_m.copy()
    report = {"year": year, "postal_codes": postal or "all (city)", "members": len(info),
              "members_left_out": skipped,
              "spike_cap": {"factor_x_p99_9": SPIKE_FACTOR, "members_capped": int((info.spike_hours_capped > 0).sum()),
                            "hours_capped": int(info.spike_hours_capped.sum()),
                            "kwh_removed": round(float(info.spike_kwh_removed.sum()), 1)},
              "members_per_type": info.btype.value_counts().to_dict(), "groups": {}}
    group_cols = {}
    for g in GROUPS:
        ids = info[info.group == g].member_id.tolist()
        if not ids:
            continue
        T = tg[tg.group == g][["b0", "b1", "b2", "b3"]].values
        before = raw_m[ids].values
        fitted, stats = fit_group(before, T)
        adj[ids] = fitted
        bcn_share = T.sum(axis=0) / T.sum()
        bd, ad = before.sum(axis=1).reshape(-1, 24), fitted.sum(axis=1).reshape(-1, 24)
        bm = pd.Series(bd.sum(axis=1), index=days).groupby(days.month).sum()
        am = pd.Series(ad.sum(axis=1), index=days).groupby(days.month).sum()
        tm = pd.Series(T.sum(axis=1), index=days).groupby(days.month).sum()
        daily_err = np.abs(ad.reshape(-1, 4, 6).sum(axis=2) / ad.sum() - T / T.sum()).max()
        report["groups"][g] = {
            **stats, "members": len(ids),
            "band_share_barcelona": bcn_share.round(4).tolist(),
            "band_share_goiener_before": band_shares(bd).round(4).tolist(),
            "band_share_after": band_shares(ad).round(4).tolist(),
            "month_share_barcelona": (tm / tm.sum()).round(4).tolist(),
            "month_share_goiener_before": (bm / bm.sum()).round(4).tolist(),
            "month_share_after": (am / am.sum()).round(4).tolist(),
            "largest_daily_band_error_share_points": float(daily_err),
            "barcelona_kwh_year": round(float(T.sum()), 0),
            "days_replaced_or_filled": int((tg[tg.group == g].status != "ok").sum()),
        }
        # group total in the Barcelona area's real kWh (same shape, scaled to Barcelona's sum)
        group_cols[f"{g}_barcelona_kwh"] = ad.ravel() * (T.sum() / ad.sum())

    print("5/5 writing files", flush=True)
    stamps = pd.date_range(f"{year}-01-01", periods=len(days) * 24, freq="h")
    ts = stamps.strftime("%Y-%m-%d %H:%M")
    adj = pd.concat([pd.DataFrame({"timestamp_local": ts}), adj], axis=1)
    adj.to_csv(out / "members_hourly_kwh.csv", index=False, float_format="%.4f")
    info["kwh_year_adjusted"] = [round(float(adj[m].sum()), 1) for m in info.member_id]
    info.to_csv(out / "members.csv", index=False)
    prof = {"timestamp_local": ts}
    for t, g in info.groupby("btype"):
        ids = g.member_id.tolist()
        # mean of members, each scaled to 1 kWh/yr: a TYPICAL member of this type. Because small and
        # big members weigh the same here, its band split can differ a little from the group's fitted
        # (kWh-weighted) split in report.json; e.g. 2025 city households 14.8/24.8/31.4/29.1% vs 16.4/25.3/29.9/28.4%.
        prof[t] = (adj[ids] / adj[ids].sum()).mean(axis=1).values
    pd.DataFrame(prof).to_csv(out / "profiles_per_1kwh_year.csv", index=False, float_format="%.8f")
    pd.DataFrame({"timestamp_local": ts, **group_cols}).to_csv(out / "barcelona_area_hourly_kwh.csv", index=False, float_format="%.1f")
    report["target_days_not_ok"] = tg[tg.status != "ok"][["date", "group", "status"]].astype(str).to_dict("records")
    (out / "report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print_summary(report)
    print(f"-> {out}")
    return report


def print_summary(rep):
    bands = ["00-06", "06-12", "12-18", "18-24"]
    for g, r in rep["groups"].items():
        print(f"\n{g} ({r['members']} members), share of the year's kWh per band {bands}:")
        for k in ("band_share_barcelona", "band_share_goiener_before", "band_share_after"):
            print(f"  {k:28s} {[round(100 * x, 1) for x in r[k]]}")
        print(f"  days with smooth factors {r['days_smooth']}, flat per band {r['days_flat_bands']};"
              f" Barcelona days replaced or filled: {r['days_replaced_or_filled']}")


def size_cases(profiles_csv, members_csv, out_csv, factors=(("low", 0.75), ("base", 1.0), ("high", 1.25))):
    """Hourly kWh per building and size case = Barcelona-adjusted profile (1 kWh/yr) x yearly kWh x factor.
    ASSUMPTION: low/high = 0.75/1.25 x the yearly kWh, a size sensitivity, not a statistical range
    (same convention as Sindhuja's cep9_goiener package). The hourly shape is the same in all cases."""
    prof = pd.read_csv(profiles_csv)
    mem = pd.read_csv(members_csv)
    cols = {"timestamp_local": prof.timestamp_local}
    for _, m in mem.iterrows():
        if m.profile_type not in prof:
            raise SystemExit(f"{m.building_id}: no '{m.profile_type}' column in {profiles_csv}; have {list(prof.columns[1:])}")
        for name, f in factors:
            cols[f"{m.building_id}_{name}"] = prof[m.profile_type] * m.yearly_kwh * f
    df = pd.DataFrame(cols)
    df.to_csv(out_csv, index=False, float_format="%.3f")
    print(f"{len(mem)} buildings x {len(factors)} size cases -> {out_csv}")
    return df


# ---------------------------------------------------------------- export in the team's demand data contract
DATA_ORIGIN = "SYNTHETIC_GOIENER_BCN2025_FIT"


def nominal_to_utc(values, year=2025):
    """8,760 values on the nominal local clock (every day 24 h) -> 8,760 values on UTC hour starts.
    The clock-change hours are handled so no kWh is lost: the local 02:00 that does not exist in
    spring is added to 03:00; the local 02:00 that happens twice in autumn is split in half."""
    nominal = pd.date_range(f"{year}-01-01", periods=len(values), freq="h")
    utc = pd.date_range(pd.Timestamp(f"{year}-01-01", tz="Europe/Madrid").tz_convert("UTC"), periods=len(values), freq="h")
    pos = pd.Index(nominal).get_indexer(utc.tz_convert("Europe/Madrid").tz_localize(None))
    v = np.asarray(values, dtype=float).copy()
    hit = np.bincount(pos, minlength=len(v))
    for i in np.where(hit == 0)[0]:          # spring: no UTC hour shows this local hour
        v[i + 1] += v[i]
    out = v[pos] / hit[pos]                  # autumn: the doubled local hour is split
    return utc, out


def export_contract(profiles_csv, cases_csv, out_csv, sharing_eligible=True):
    """Write hourly kWh per building and scenario in the long format of the team's demand data
    contract (Project Notes/references/DEMAND_DATA_CONTRACT.md): building_id, scenario, timestamp_utc,
    demand_kwh, data_origin, energy_sharing_eligible, source_typology, hypothetical,
    training_eligible; plus a provenance JSON next to it.
    cases_csv columns: building_id, profile_type, yearly_kwh, source_url, derivation_note, and
    either a `scenario` column (one row per scenario) or none (then low/base/high = 0.75/1/1.25 x).
    ASSUMPTION: energy_sharing_eligible = true by default, because these profiles are fitted to
    Barcelona 2025 and are what the pipeline would otherwise estimate more crudely; data_origin
    says they are synthetic, so every result shows it."""
    prof = pd.read_csv(profiles_csv)
    cases = pd.read_csv(cases_csv)
    if "scenario" not in cases:
        cases = pd.concat([cases.assign(scenario=n, yearly_kwh=cases.yearly_kwh * f,
                                        derivation_note=cases.get("derivation_note", "").astype(str) + f"; {n} = {f} x base (size sensitivity, ASSUMPTION)")
                           for n, f in (("low", 0.75), ("base", 1.0), ("high", 1.25))], ignore_index=True)
    year = int(str(prof.timestamp_local.iloc[0])[:4])
    parts, prov = [], []
    for _, c in cases.iterrows():
        if c.profile_type not in prof:
            raise SystemExit(f"{c.building_id}: no '{c.profile_type}' profile; have {list(prof.columns[1:])}")
        utc, v = nominal_to_utc(prof[c.profile_type].values * c.yearly_kwh, year)
        parts.append(pd.DataFrame({
            "building_id": c.building_id, "scenario": c.scenario,
            "timestamp_utc": utc.strftime("%Y-%m-%dT%H:%MZ"), "demand_kwh": np.round(v, 4),
            "data_origin": DATA_ORIGIN, "energy_sharing_eligible": str(bool(sharing_eligible)).lower(),
            "source_typology": c.profile_type, "hypothetical": "true", "training_eligible": "false"}))
        prov.append({"building_id": c.building_id, "scenario": c.scenario, "annual_electricity_target_kwh": float(c.yearly_kwh),
                     "kwh_in_file": round(float(v.sum()), 1), "profile_type": c.profile_type,
                     "benchmark_source_urls": c.get("source_url", ""), "derivation_note": c.get("derivation_note", "")})
    df = pd.concat(parts, ignore_index=True)
    df.to_csv(out_csv, index=False)
    meta = {"description": "Barcelona-fitted GoiEner hourly profiles (step05 barcelona_pseudo_demand.py) x sourced yearly kWh; "
                           "synthetic, not site measurements",
            "profiles": str(profiles_csv), "data_origin": DATA_ORIGIN,
            "method": "profiles_per_1kwh_year.csv: 463 GoiEner meters (imp-post, Jun 2021-Jun 2022) moved onto the 2025 calendar and fitted per "
                      "day and 6-hour band to Open Data BCN 2025 (homes / non-homes). Hourly kWh = profile x yearly kWh. Nominal local clock "
                      "converted to UTC: the missing spring 02:00 is added to 03:00, the doubled autumn 02:00 is split in half.",
            "calendar": f"{year}, timestamp_utc = hour start in UTC; December {year} filled from December {year - 1} (Open Data BCN ends 30 Nov)",
            "energy_sharing_eligible": bool(sharing_eligible), "hypothetical": True, "training_eligible": False,
            "annual_assumptions": prov, "rows": len(df)}
    Path(out_csv).with_suffix(".provenance.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"{len(cases)} building-scenarios, {len(df)} rows -> {out_csv}")
    return df


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--metadata", default="data/goiener/metadata.csv")
    ap.add_argument("--series-dir", default="data/goiener/imp-post",
                    help="folder with the GoiEner csv files; default imp-post (after COVID, the most recent set)")
    ap.add_argument("--out", default="data/pseudo_demand_bcn_2025")
    ap.add_argument("--year", type=int, default=2025)
    ap.add_argument("--postal", nargs="+", help="Barcelona postal codes; default the whole city")
    ap.add_argument("--members-per-type", type=int, default=30, help="per non-household type (households: --households)")
    ap.add_argument("--households", type=int, default=200)
    ap.add_argument("--bcn-csv", nargs="+", help="use downloaded Open Data BCN csv files instead (names must contain the year)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--size-cases", nargs=2, metavar=("MEMBERS_CSV", "OUT_CSV"),
                    help="only make low/base/high hourly kWh from an earlier run's profiles in --out")
    ap.add_argument("--export-contract", nargs=2, metavar=("CASES_CSV", "OUT_CSV"),
                    help="only write hourly kWh in the team's demand data contract format from an earlier run's profiles in --out")
    a = ap.parse_args()
    if a.export_contract:
        export_contract(Path(a.out) / "profiles_per_1kwh_year.csv", a.export_contract[0], a.export_contract[1])
        raise SystemExit(0)
    if a.size_cases:
        size_cases(Path(a.out) / "profiles_per_1kwh_year.csv", a.size_cases[0], a.size_cases[1])
        raise SystemExit(0)
    texts = None
    if a.bcn_csv:
        texts = {int(re.search(r"(20\d\d)", Path(p).name).group(1)): Path(p).read_text(encoding="utf-8-sig") for p in a.bcn_csv}
    run(a.metadata, a.series_dir, a.out, a.year, a.postal, a.members_per_type, a.seed, texts, a.households)
