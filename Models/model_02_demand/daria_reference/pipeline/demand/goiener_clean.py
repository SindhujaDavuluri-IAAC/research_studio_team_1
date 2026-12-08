"""Clean the GoiEner smart-meter data: one clear year after COVID, only the customers we can use.

GoiEner (Zenodo 10.5281/zenodo.7362094) has hourly kWh of 25,559 Spanish supply points, 2014 to June 2022.
We keep ONE year: 1 June 2021 to 31 May 2022 (UTC). Why this year:
  - after the COVID lockdowns and restrictions (imp-post = after May 2021),
  - after the Spanish tariff change of 1 June 2021 (2.0TD: peak, flat and valley hours),
  - it is a full year, so every season is in it once.

Steps (every step is counted in cleaning_report.json):

  Customers (metadata.csv)
    1  cover the whole year                 their meter series starts before 1 Jun 2021 and ends after 31 May 2022
    2  no solar panels of their own         self-consumption customers show net use, not real use
    3  known tariff, not very large (6.x)   2.x homes and small businesses, 3.x larger ones; 6.x high voltage left out
    4  contracted power known               p1 > 0 kW (used for the outlier check)
    5  few missing readings                 missing_samples_pct <= 10 %
    6  activity known                       CNAE code -> Barcelona's 3 sectors (residential, services, industry)
                                            and our building types (home, office, shop, school, bar ...)
    7  sample                               every non-home customer + a random sample of homes (--homes)

  Hourly readings (imp-post.tzst), for each customer kept
    8  only the year                        1 Jun 2021 00:00 to 31 May 2022 23:00 UTC = 8,760 hours
    9  complete                             <= 10 % of the hours missing or filled in by GoiEner (imputed)
   10  no negative readings
   11  in use                               at least 200 kWh in the year and fewer than 30 % zero hours
   12  no impossible readings               an hour above 1.5 x contracted power (kW) is set to empty;
                                            more than 1 % of such hours -> the customer is dropped

Outputs (in --out):
  goiener_customers_clean.csv     one row per kept customer: id, sector, type, tariff, contracted power, province, kWh/year
  goiener_hourly_clean.csv.gz     8,760 rows (UTC hours) x one column per kept customer, kWh
  cleaning_report.json            how many customers each step kept, and why the others went

Run once, from pipeline/ (needs `pip install zstandard`, unless your Python is 3.14 or newer):

  python -m demand.goiener_clean --metadata "<...>\\goiener\\metadata.csv" --archive "<...>\\goiener\\imp-post.tzst" --out "<...>\\goiener\\clean"
"""
import argparse
import io
import json
import os
import tarfile
from pathlib import Path

import numpy as np
import pandas as pd

YEAR_START = pd.Timestamp("2021-06-01 00:00", tz="UTC")
YEAR_END = pd.Timestamp("2022-05-31 23:00", tz="UTC")
HOURS = pd.date_range(YEAR_START, YEAR_END, freq="h")          # 8,760 hours

OK_TARIFFS = ["2.0TD", "3.0TD", "2.0A", "2.0DHA", "2.0DHS", "2.1A", "2.1DHA", "3.0A", "3.1A"]
NO_SELF_CONSUMPTION = ["00", "0"]   # empty also means none
MAX_MISSING_PCT = 10.0              # step 5 (whole series) and step 9 (the year)
MIN_KWH_YEAR = 200.0                # step 11
MAX_ZERO_SHARE = 0.30               # step 11
POWER_FACTOR = 1.5                  # step 12: an hour above 1.5 x contracted kW is impossible
MAX_BAD_SHARE = 0.01                # step 12


def cnae_to_sector(code):
    """CNAE-2009 activity code -> the 3 sectors of Barcelona's open data (Residencial, Serveis, Industria).

    Sections: T (97-98) households -> residential; B-F (05-43) mining, manufacturing, energy, water,
    construction -> industry; G-S (45-96) trade, transport, hospitality, offices, public administration,
    education, health, culture, other services -> services. A (01-03, farming) is left out.
    """
    if pd.isna(code):
        return None
    d2 = int(code) // 100
    if d2 in (97, 98):
        return "residential"
    if 5 <= d2 <= 43:
        return "industry"
    if 45 <= d2 <= 96:
        return "services"
    return None


def cnae_to_type(code):
    """CNAE-2009 activity code -> our building type (the types of the demand engine).

    Customers whose activity is none of them keep their sector: 'other services' or 'industry'.
    """
    if pd.isna(code):
        return None
    c = int(code)
    d2 = c // 100
    if c in (9810, 9820, 9821):          # activities of households
        return "home"
    if c == 5610:
        return "restaurant"
    if c == 5630:
        return "bar"
    if d2 == 55:
        return "hotel"
    if c == 4711:
        return "supermarket"
    if d2 == 47:
        return "shop"
    if c in (8541, 8542, 8543, 8544):
        return "university"
    if d2 == 85:
        return "school"
    if c in (9311, 9312, 9313, 9319):
        return "gym"
    if c == 5914:
        return "cinema"
    if d2 in (58, 59, 60, 61, 62, 63, 64, 65, 66, 68, 69, 70, 71, 72, 73, 74, 78, 82, 84, 94):
        return "office"
    sector = cnae_to_sector(c)
    if sector == "services":
        return "other services"
    if sector == "industry":
        return "industry"
    return None


# ---------------------------------------------------------------- customers (metadata)

def clean_customers(metadata_csv, homes, seed):
    m = pd.read_csv(metadata_csv, dtype={"self_consumption_type": str})
    m["start_date"] = pd.to_datetime(m["start_date"], utc=True)
    m["end_date"] = pd.to_datetime(m["end_date"], utc=True)
    steps = [("all customers", len(m))]

    m = m[(m["start_date"] <= YEAR_START) & (m["end_date"] >= YEAR_END)]
    steps.append(("1 cover the whole year (Jun 2021 - May 2022)", len(m)))
    m = m[m["self_consumption_type"].fillna("00").isin(NO_SELF_CONSUMPTION)]
    steps.append(("2 no solar panels of their own", len(m)))
    m = m[m["contracted_tariff"].isin(OK_TARIFFS)]
    steps.append(("3 known tariff, not a very large high-voltage user (6.x)", len(m)))
    m = m[m["p1"].fillna(0) > 0]
    steps.append(("4 contracted power known", len(m)))
    m = m[m["missing_samples_pct"] <= MAX_MISSING_PCT]
    steps.append((f"5 at most {MAX_MISSING_PCT:g} % missing readings", len(m)))
    m = m.assign(sector=m["cnae"].map(cnae_to_sector), type=m["cnae"].map(cnae_to_type))
    m = m[m["sector"].notna() & m["type"].notna()]
    steps.append(("6 activity known: residential, services or industry (not farming)", len(m)))

    others = m[m["type"] != "home"]
    home_pool = m[m["type"] == "home"]
    home_sample = home_pool.sample(min(homes, len(home_pool)), random_state=seed)
    m = pd.concat([others, home_sample])
    steps.append((f"7 every non-home customer + {len(home_sample)} random homes (seed {seed})", len(m)))

    keep = m[["user", "sector", "type", "cnae", "contracted_tariff", "p1", "province"]].rename(
        columns={"user": "id", "contracted_tariff": "tariff", "p1": "contracted_kw"})
    return keep.reset_index(drop=True), steps


# ---------------------------------------------------------------- reading the archive

def open_archive(path):
    """Stream the tar inside a .tzst (zstandard) file; a plain .tar also works (for tests)."""
    path = str(path)
    if path.endswith(".tar"):
        return tarfile.open(path, mode="r|")
    try:
        import zstandard
    except ImportError:
        try:
            return tarfile.open(path, mode="r|zst")    # Python 3.14+
        except Exception as err:
            raise SystemExit("Cannot open .tzst files. Run:  pip install zstandard   and try again.") from err
    fh = open(path, "rb")
    reader = zstandard.ZstdDecompressor().stream_reader(fh)
    return tarfile.open(fileobj=reader, mode="r|")


def read_series(raw_bytes):
    """One customer's CSV (timestamp, kWh, imputed) -> kWh and imputed flag on the year's 8,760 hours."""
    df = pd.read_csv(io.BytesIO(raw_bytes))
    cols = {c.lower().strip(): c for c in df.columns}
    ts = cols.get("timestamp") or df.columns[0]
    kwh = cols.get("kwh") or df.columns[1]
    imp = cols.get("imputed")
    t = pd.to_datetime(df[ts], utc=True)
    s = pd.Series(df[kwh].astype(float).values, index=t)
    flag = pd.Series(df[imp].astype(float).values if imp else np.zeros(len(df)), index=t)
    s = s[~s.index.duplicated()].reindex(HOURS)          # missing hours -> empty
    flag = flag[~flag.index.duplicated()].reindex(HOURS)
    return s, flag


def check_series(s, flag, contracted_kw):
    """Steps 9-12. Returns (clean series or None, reason it was dropped)."""
    missing_or_filled = (s.isna() | (flag.fillna(0) > 0)).mean() * 100
    if missing_or_filled > MAX_MISSING_PCT:
        return None, "9 more than 10 % of the year missing or filled in"
    if (s < 0).any():
        return None, "10 negative readings"
    if s.sum() < MIN_KWH_YEAR or (s == 0).mean() >= MAX_ZERO_SHARE:
        return None, "11 not in use (under 200 kWh, or 30 % zero hours)"
    too_high = s > POWER_FACTOR * contracted_kw
    if too_high.mean() > MAX_BAD_SHARE:
        return None, "12 more than 1 % impossible readings"
    s = s.mask(too_high)                                   # a few impossible hours -> empty
    return s.astype("float32"), None


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--metadata", required=True)
    ap.add_argument("--archive", required=True, help="imp-post.tzst")
    ap.add_argument("--out", required=True)
    ap.add_argument("--homes", type=int, default=2000, help="how many homes to keep (random sample)")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    customers, steps = clean_customers(a.metadata, a.homes, a.seed)
    for name, n in steps:
        print(f"  {name:62s} {n:>7,}")
    wanted = dict(zip(customers["id"], customers["contracted_kw"]))

    series, dropped, seen = {}, {}, 0
    with open_archive(a.archive) as tar:
        for member in tar:
            if not member.isfile() or not member.name.endswith(".csv"):
                continue
            uid = os.path.basename(member.name)[:-4]
            if uid not in wanted:
                continue
            seen += 1
            s, flag = read_series(tar.extractfile(member).read())
            clean, why = check_series(s, flag, wanted[uid])
            if clean is None:
                dropped[why] = dropped.get(why, 0) + 1
            else:
                series[uid] = clean
            if seen % 250 == 0:
                print(f"  read {seen:,} of {len(wanted):,} customers ...")

    not_found = len(wanted) - seen
    hourly = pd.DataFrame(series, index=HOURS)
    hourly.index.name = "timestamp_utc"
    kept = customers[customers["id"].isin(hourly.columns)].copy()
    kept["kwh_year"] = kept["id"].map(hourly.sum()).round(1)

    steps.append(("8 found in the archive", seen))
    for why in sorted(dropped):
        steps.append((f"   dropped: {why}", -dropped[why]))
    steps.append(("kept, clean", len(kept)))
    print(f"  {'8 found in the archive':62s} {seen:>7,}")
    for why in sorted(dropped):
        print(f"     dropped: {why:53s} {dropped[why]:>7,}")
    print(f"  {'KEPT (clean)':62s} {len(kept):>7,}")
    print(kept.groupby(["sector", "type"]).size().to_string())

    kept.to_csv(out / "goiener_customers_clean.csv", index=False)
    hourly.round(4).to_csv(out / "goiener_hourly_clean.csv.gz", compression="gzip")
    report = {
        "year_utc": [str(YEAR_START), str(YEAR_END)],
        "rules": {"max_missing_pct": MAX_MISSING_PCT, "min_kwh_year": MIN_KWH_YEAR,
                  "max_zero_share": MAX_ZERO_SHARE, "power_factor": POWER_FACTOR, "max_bad_share": MAX_BAD_SHARE,
                  "homes_sample": a.homes, "seed": a.seed},
        "steps": [{"step": s, "customers": n} for s, n in steps],
        "not_found_in_archive": not_found,
        "kept_by_sector": kept["sector"].value_counts().to_dict(),
        "kept_by_type": kept["type"].value_counts().to_dict(),
    }
    (out / "cleaning_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"\nWritten to {out}: goiener_customers_clean.csv, goiener_hourly_clean.csv.gz, cleaning_report.json")


if __name__ == "__main__":
    main()
