"""Step 5a: predict each building's hourly electricity use from Catastro data.

We have no meter readings for these buildings, so demand is predicted from what
Catastro tells us: number of dwellings, floors, footprint and main use.

    yearly kWh = dwellings x kWh per flat (grows with flat size)
               + shop/office floor area x kWh per m2

The yearly total is spread over 8760 hours with a typical day shape (low at night,
peak in the evening for homes; daytime for shops), a weekday/weekend difference
and a month factor (winter lighting and heating, summer air conditioning).

Every number below is a first estimate, marked ASSUMPTION. They are kept in one
place so the team can replace them with real data, for example the hourly
consumption by postal code on Open Data BCN (consum-electricitat-bcn), or a
model trained on Datadis meter data from buildings that agree to share it.
"""
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from step01_select_host import catastro

# ASSUMPTION: a flat uses about 1,000 kWh/yr fixed (fridge, standby, lighting)
# plus 18 kWh per m2 (appliances, cooling). 85 m2 -> ~2,500 kWh/yr.
FLAT_BASE_KWH = 1000.0
FLAT_KWH_PER_M2 = 18.0
FLAT_M2_DEFAULT = 85.0
# ASSUMPTION: shops and offices on the ground floor, 100 kWh per m2 a year.
COMMERCIAL_KWH_PER_M2 = 100.0
FLOOR_HEIGHT_M = 3.0

# Local-time hour weights (0-23). Homes: low at night, small morning peak, evening peak.
HOME_DAY = np.array([0.75, 0.6, 0.5, 0.45, 0.45, 0.5, 0.65, 0.85, 0.95, 0.95, 0.95, 0.95,
                     1.0, 1.05, 1.05, 0.95, 0.9, 0.95, 1.1, 1.3, 1.5, 1.55, 1.35, 1.0])
# Shops/offices: open 9:00-20:00 Monday-Saturday, small base load otherwise.
SHOP_OPEN = (9, 20)
SHOP_CLOSED_SHARE = 0.2
# Month factors Jan..Dec: winter lighting/heating, summer air conditioning.
MONTH = np.array([1.15, 1.1, 1.0, 0.9, 0.85, 0.95, 1.1, 1.05, 0.95, 0.9, 1.0, 1.15])
WEEKEND_HOME = 1.1   # people at home more
# ASSUMPTION: offices use 120 kWh per m2 a year, open 8:00-18:00 Monday-Friday,
# August at 60%. Schools (Catastro "public services") 60 kWh per m2, open 8:00-17:00
# Monday-Friday, closed in July and August, over Christmas (23 Dec-7 Jan) and at Easter
# (Monday of Holy Week to Easter Monday, as the Catalan school calendar; added 27 Nov 2026).
OFFICE_KWH_PER_M2 = 120.0
SCHOOL_KWH_PER_M2 = 60.0
OFFICE_OPEN = (8, 18)
SCHOOL_OPEN = (8, 17)
OFFICE_CLOSED_SHARE = 0.15
SCHOOL_CLOSED_SHARE = 0.1
KIND_PER_M2 = {"shop": COMMERCIAL_KWH_PER_M2, "office": OFFICE_KWH_PER_M2, "school": SCHOOL_KWH_PER_M2}
# 8 Dec 2026 (Breno's demand fix, part E): partner offices in step 07 use the EMAS office benchmark of the run's
# demand scenario, as the host offices do (step05 office_demand.KWH_PER_M2: 79 / 97 / 115 kWh/m2, low / base / high;
# EMAS VOPI4 offices). OFFICE_KWH_PER_M2 (120) stays for the other callers (a host without a dataset, step 04).
PARTNER_OFFICE_KWH_PER_M2 = {"low": 79.0, "base": 97.0, "high": 115.0}


def kind_from_use(current_use, override=None):
    """Which day pattern the non-home part of a building follows: shop, office or school.
    Catastro's main use: 4_1_office -> office, 4_3_publicServices -> school (schools, health
    centres... all daytime), anything else -> shop. An override (data/building_types.csv) wins."""
    if override:
        return override.strip().lower()
    use = (current_use or "").lower()
    if "office" in use:
        return "office"
    if "public" in use:
        return "school"
    return "shop"


@dataclass
class Building:
    refcat: str
    dwellings: int
    floors: int
    footprint_m2: float
    current_use: str
    year_built: int | None
    home_kwh: float
    shop_kwh: float          # the non-home part: shops, offices or a school (see kind)
    kind: str = "shop"

    @property
    def yearly_kwh(self):
        return self.home_kwh + self.shop_kwh


def predict_yearly(refcat, dwellings, floors, footprint_m2, current_use, year_built=None, kind=None,
                   floor_area_m2=None, ground_floor_m2=None, scenario="base"):
    """Yearly kWh for homes and for shops/offices/schools in one building.
    8 Dec 2026 (part E): floor_area_m2 = the floor area above ground, the sum over Catastro building parts of (part
    footprint x that part's floors above ground), from building_from_catastro. Before, the plot's whole footprint
    was multiplied by its tallest part's floors, which counts a tower's floors over its low wings too (up to 2.1
    times too much on the worked examples' top partners). Without it (an old cache entry that could not be
    refreshed) the old estimate is used. ground_floor_m2: the area of the parts with at least one floor (the shop
    floor of a block of flats); default the footprint. Offices: PARTNER_OFFICE_KWH_PER_M2 of `scenario`."""
    kind = kind_from_use(current_use, kind)
    if kind == "home":
        kind = "shop"
    per_m2 = (PARTNER_OFFICE_KWH_PER_M2.get(scenario, PARTNER_OFFICE_KWH_PER_M2["base"]) if kind == "office"
              else KIND_PER_M2.get(kind, COMMERCIAL_KWH_PER_M2))
    dwellings = dwellings or 0
    floors = max(int(floors or 1), 1)
    use = (current_use or "").lower()
    total_m2 = floor_area_m2 if floor_area_m2 else footprint_m2 * floors
    if dwellings == 0:
        shop_m2 = total_m2 if use and "residential" not in use else 0.0
        home_kwh = 0.0
    else:
        shop_floors = 1 if floors >= 3 else 0          # Eixample: shops on the ground floor
        shop_m2 = min((ground_floor_m2 or footprint_m2) * shop_floors, total_m2)
        home_m2 = total_m2 - shop_m2
        flat_m2 = home_m2 / dwellings if home_m2 > 0 else FLAT_M2_DEFAULT
        flat_m2 = float(np.clip(flat_m2, 30, 250))
        home_kwh = dwellings * (FLAT_BASE_KWH + FLAT_KWH_PER_M2 * flat_m2)
    return Building(refcat, dwellings, floors, round(footprint_m2, 1), current_use or "", year_built,
                    round(home_kwh), round(shop_m2 * per_m2), kind)


def local_hours(times_utc):
    """Hour of day, weekday (0=Mon) and month in Barcelona time (UTC+1, UTC+2 April-October)."""
    t = np.asarray(times_utc, dtype="datetime64[m]")
    month = (t.astype("datetime64[M]").astype(int) % 12) + 1
    offset = np.where((month >= 4) & (month <= 10), 120, 60).astype("timedelta64[m]")
    local = t + offset
    hour = ((local - local.astype("datetime64[D]")).astype("timedelta64[h]").astype(int)) % 24
    weekday = (local.astype("datetime64[D]").astype(int) + 3) % 7   # 1970-01-01 was a Thursday
    month = (local.astype("datetime64[M]").astype(int) % 12) + 1
    return hour, weekday, month


PROFILE_PATH = Path("data/weather/bcn_usage_profile.json")   # written by python -m step05_forecast_demand.bcn_data


def _apply_learned(shape, hour, weekday, month, learned):
    """Rescale a built-in shape so that its time bands, months and weekends match real data."""
    band = np.minimum(hour // 6, 3)
    weekend = weekday >= 5
    out = shape.copy()
    for wk_name, wk_mask in (("weekday", ~weekend), ("weekend", weekend)):
        shares = np.array(learned["band_share"][wk_name], float)
        for b in range(4):
            m = wk_mask & (band == b)
            if m.any() and out[m].sum() > 0:
                # same total per band as the real data, keeping the hour-by-hour shape inside it
                out[m] *= shares[b] / (out[m].sum() / out[wk_mask].sum())
    # month and weekend levels from the real data
    for mo in range(1, 13):
        m = month == mo
        if m.any():
            out[m] *= learned["month_factor"][mo - 1] / (out[m].mean() / out.mean())
    ratio = out[weekend].mean() / out[~weekend].mean() if weekend.any() else 1.0
    out[weekend] *= learned["weekend_vs_weekday"] / ratio
    return out


def hourly_shapes(times_utc, profile_path=PROFILE_PATH):
    """Two 8760-hour shapes that each sum to 1: homes and shops. Uses the patterns learned
    from Open Data BCN (python -m step05_forecast_demand.bcn_data) when that file exists."""
    hour, weekday, month = local_hours(times_utc)
    home = HOME_DAY[hour] * MONTH[month - 1] * np.where(weekday >= 5, WEEKEND_HOME, 1.0)
    open_ = (hour >= SHOP_OPEN[0]) & (hour < SHOP_OPEN[1]) & (weekday < 6)
    shop = np.where(open_, 1.0, SHOP_CLOSED_SHARE) * MONTH[month - 1]
    learned = json.loads(Path(profile_path).read_text(encoding="utf-8")) if profile_path and Path(profile_path).exists() else {}
    if "home" in learned:
        home = _apply_learned(home, hour, weekday, month, learned["home"])
    if "shop" in learned:
        shop = _apply_learned(shop, hour, weekday, month, learned["shop"])
    return home / home.sum(), shop / shop.sum()


def easter_sunday(year):
    """Date of Easter Sunday (Gregorian calendar, the 'anonymous' computus)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month = (h + l - 7 * m + 90) // 25
    day = (h + l - 7 * m + 33 * month + 19) % 32
    return np.datetime64(f"{year:04d}-{month:02d}-{day:02d}")


def easter_holidays(days):
    """True on the Catalan school Easter holidays: Monday of Holy Week to Easter Monday (Easter Sunday - 6
    to + 1 day). 2023: 3-10 April, as set by Ordre EDU/113/2022 [school calendar 2022-23, Project Notes/references/SOURCES.md].
    days: datetime64 dates (or times; the date part is used)."""
    days = np.asarray(days, dtype="datetime64[D]")
    years = days.astype("datetime64[Y]").astype(int) + 1970
    out = np.zeros(days.shape, bool)
    for y in np.unique(years):
        sunday = easter_sunday(int(y))
        out |= (days >= sunday - np.timedelta64(6, "D")) & (days <= sunday + np.timedelta64(1, "D"))
    return out


def profile_shapes(times_utc, profile_path=PROFILE_PATH, model_dir=None):
    """8760-hour shapes that each sum to 1, for home, shop, office and school.

    With model_dir (or the environment variable DEMAND_MODEL_DIR) the shapes come from the
    GoiEner-trained tables (learned_shapes); otherwise from our rules of thumb."""
    model_dir = model_dir or os.environ.get("DEMAND_MODEL_DIR")
    if model_dir:
        return learned_shapes(times_utc, model_dir, profile_path)
    return rule_shapes(times_utc, profile_path)


def rule_shapes(times_utc, profile_path=PROFILE_PATH):
    """8760-hour shapes (each sums to 1) from our rules of thumb: home, shop, office, school and hotel."""
    home, shop = hourly_shapes(times_utc, profile_path)
    hour, weekday, month = local_hours(times_utc)
    t = np.asarray(times_utc, dtype="datetime64[D]")
    day_of_month = (t - t.astype("datetime64[M]")).astype(int) + 1
    workday = weekday < 5
    office = np.where(workday & (hour >= OFFICE_OPEN[0]) & (hour < OFFICE_OPEN[1]), 1.0, OFFICE_CLOSED_SHARE)
    office = office * np.where(month == 8, 0.6, 1.0)
    holidays = (month == 7) | (month == 8) | ((month == 12) & (day_of_month >= 23)) | ((month == 1) & (day_of_month <= 7))
    holidays |= easter_holidays(t)
    school = np.where(workday & ~holidays & (hour >= SCHOOL_OPEN[0]) & (hour < SCHOOL_OPEN[1]), 1.0, SCHOOL_CLOSED_SHARE)
    # hotel (2 Dec 2026): no rule-of-thumb shape of its own; the home shape is used, because the GoiEner meters show
    # the two behave alike (weekday share 22:00-07:00: hospitality 35%, households 37%; weekend / weekday daily use:
    # 1.02 and 0.99; Models/model_02_demand/daily_demand_gradient_boosted). ASSUMPTION until a hotel meter or the trained tables are used.
    return {"home": home, "shop": shop, "office": office / office.sum(), "school": school / school.sum(),
            "hotel": home}


# GoiEner types behind our four kinds (ASSUMPTION: the closest match by activity code)
LEARNED_TYPE = {"home": "household", "shop": "retail", "office": "office", "school": "education",
                "hotel": "hospitality"}   # hotel added 2 Dec 2026 (GoiEner CNAE 55-56: mostly bars, restaurants, hotels)


def learned_shapes(times_utc, model_dir, profile_path=PROFILE_PATH):
    """8760-hour shapes (each sums to 1) from real Spanish meters instead of our rules.

    model_dir holds train_profile_model.py's tables: hourly_shape.csv (share of a day's use in
    each hour, by type, season and weekday/weekend) and daily_averages.csv (kWh per day by type,
    month and weekday/weekend). Hour of day gives the shape inside a day; the daily average
    gives the level of that day, so weekends, summers and school holidays follow the data.
    Source: GoiEner smart meters, 2,960 Spanish supply points [Scientific Data 2024]."""
    import pandas as pd
    model_dir = Path(model_dir)
    hs = pd.read_csv(model_dir / "hourly_shape.csv")
    da = pd.read_csv(model_dir / "daily_averages.csv")
    hour, weekday, month = local_hours(times_utc)
    season_of = np.array(["autumn", "winter", "winter", "spring", "spring", "spring",
                          "summer", "summer", "summer", "autumn", "autumn", "winter"])[month - 1]
    weekend = (weekday >= 5).astype(int)
    out = {}
    present = set(hs.btype) & set(da.btype)
    for kind, btype in LEARNED_TYPE.items():
        if btype not in present:
            continue                      # a type the tables were not trained on: filled in below
        share = np.zeros(len(hour))
        level = np.ones(len(hour))
        hsb = hs[hs.btype == btype].set_index(["season", "weekend", "hour"]).share
        dab = da[da.btype == btype].set_index(["month", "weekend"]).kwh_day_mean
        for sea in ("winter", "spring", "summer", "autumn"):
            for wk in (0, 1):
                for hr in range(24):
                    share[(season_of == sea) & (weekend == wk) & (hour == hr)] = hsb.get((sea, wk, hr), 1 / 24)
        for mo in range(1, 13):
            for wk in (0, 1):
                level[(month == mo) & (weekend == wk)] = dab.get((mo, wk), np.nan)
        level = np.where(np.isnan(level), np.nanmean(level), level)
        v = share * level
        out[kind] = v / v.sum()
    # a type the tables were not trained on keeps its rule-of-thumb shape (before 2 Dec 2026 it became all NaN);
    # a hotel without hospitality meters takes the trained household shape, as in rule_shapes
    if "hotel" not in out and "home" in out:
        out["hotel"] = out["home"]
    missing = sorted(set(LEARNED_TYPE) - set(out))
    if missing:
        print(f"note: no trained data for {missing} in {model_dir}: their rule-of-thumb shapes are used")
        rules = rule_shapes(times_utc, profile_path)
        out.update({k: rules[k] for k in missing})
    return out


def hourly_demand(building, shapes):
    if isinstance(shapes, dict):
        return building.home_kwh * shapes["home"] + building.shop_kwh * shapes.get(building.kind, shapes["shop"])
    home, shop = shapes
    return building.home_kwh * home + building.shop_kwh * shop


def floor_areas(parts):
    """Catastro building parts -> (floor area above ground, ground floor area), m2: the sum of (part footprint x
    floors above ground), and the area of the parts with at least one floor above ground (8 Dec 2026, part E).
    A part with no floor count adds nothing (Catastro gives one for every part above ground)."""
    above = [(p["footprint"].area, p["floors_above_ground"] or 0) for p in parts if p.get("footprint") is not None]
    return round(sum(a * f for a, f in above), 1), round(sum(a for a, f in above if f >= 1), 1)


def building_from_catastro(refcat, cache):
    """Dwellings, floors, footprint, use and floor area above ground (per building part) for a plot, from Catastro
    (cached). A plot cached before 8 Dec 2026 has no floor_area_m2 yet: its parts are fetched once and added; if
    Catastro does not answer, the entry is kept as it is and predict_yearly falls back to the old estimate (said
    in floor_area_source and printed)."""
    if refcat in cache:
        info = cache[refcat]
        if info.get("floor_area_m2") is None and info.get("floor_area_source") is None:
            try:
                _, parts = catastro.buildings_for_refcat(refcat)
                info["floor_area_m2"], info["ground_floor_m2"] = floor_areas(parts)
                info["floor_area_source"] = "Catastro building parts (footprint x floors above ground)"
            except Exception as e:
                print(f"warning: {refcat}: no Catastro building parts ({str(e)[:60]}); old floor area estimate "
                      f"(footprint x tallest part's floors) used")
        return info
    buildings, parts = catastro.buildings_for_refcat(refcat)
    fp = sum(b["footprint"].area for b in buildings)
    floors = [p["floors_above_ground"] for p in parts if p["floors_above_ground"]]
    main = max(buildings, key=lambda b: b["footprint"].area)
    floor_m2, ground_m2 = floor_areas(parts)
    info = {"dwellings": sum(b["dwellings"] or 0 for b in buildings),
            "floors": max(floors) if floors else None,
            "footprint_m2": round(fp, 1), "current_use": main["current_use"],
            "year_built": main["year_built"], "outline_wkt": outline_wkt(buildings),
            "floor_area_m2": floor_m2, "ground_floor_m2": ground_m2,
            "floor_area_source": "Catastro building parts (footprint x floors above ground)"}
    cache[refcat] = info
    return info


def outline_wkt(buildings):
    """The plot's Catastro building outlines (EPSG:25831) as WKT, for edge-to-edge distances (step 07)."""
    from shapely import wkt
    from shapely.ops import unary_union
    return wkt.dumps(unary_union([b["footprint"] for b in buildings]).simplify(0.05), rounding_precision=2)


def building_outline(refcat, cache):
    """A plot's building outlines (shapely, EPSG:25831), from the cache; plots cached before 4 Dec 2026 have no
    outline yet, so it is fetched once and added."""
    from shapely import wkt
    info = building_from_catastro(refcat, cache)
    if not info.get("outline_wkt"):
        buildings, _ = catastro.buildings_for_refcat(refcat)
        info["outline_wkt"] = outline_wkt(buildings)
    return wkt.loads(info["outline_wkt"])


def load_cache(path):
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_cache(cache, path):
    Path(path).write_text(json.dumps(cache, indent=1), encoding="utf-8")


def to_row(b):
    d = asdict(b)
    d["yearly_kwh"] = b.yearly_kwh
    return d


# ---- does our demand model cover a candidate building? (2 Dec 2026) ----------------------------------------
# The use labels of the integrated repo's case lists (Education, Residential, Office, Hospitality, Retail) -> the
# GoiEner type the trained tables would need, and the pipeline kind that uses it.
USE_TO_LEARNED = {"education": "education", "school": "education", "residential": "household", "home": "household",
                  "office": "office", "retail": "retail", "shop": "retail", "hospitality": "hospitality",
                  "hotel": "hospitality"}
MODEL_REPORT = Path(__file__).resolve().parents[2] / "Models" / "model_02_demand" / "daily_demand_gradient_boosted" / "report.json"


def demand_model_fit(building_use, current_use=None, dwellings_catastro=None, dwellings_source=None,
                     report_path=MODEL_REPORT, use_type=None, dwellings=None):
    """Whether steps 05-07 can estimate this building's hourly demand as configured, and why not.
    building_use: the case list's label (e.g. 'Hospitality'); current_use: Catastro's use. use_type / dwellings: what
    the candidate list (step 07 --candidates-csv) sets; without them the pipeline falls back on Catastro
    (kind_from_use, Catastro's dwellings). Returns {status: ready | check | not_covered, learned_type, pipeline_kind,
    ...}. 'ready' = the kind used is the trained type matching the use; 'check' = it would be after the fix the note
    names; 'not_covered' = the pipeline has no kind for this use (the trained tables may still have it)."""
    use = (building_use or "").strip().lower()
    learned = USE_TO_LEARNED.get(use)
    report = json.loads(Path(report_path).read_text(encoding="utf-8")) if Path(report_path).exists() else {}
    per = report.get("per_type", {}).get(learned or "", {})
    n = report.get("supply_points_per_type", {}).get(learned or "")
    wired = {v: k for k, v in LEARNED_TYPE.items()}
    is_home = learned == "household"
    kind = (use_type or "").strip().lower() or ("home" if is_home else kind_from_use(current_use))
    homes = dwellings if dwellings is not None else dwellings_catastro
    out = {"building_use": building_use, "learned_type": learned, "trained_supply_points": n,
           "model_mae_kwh_day": per.get("model_mae_kwh_day"), "baseline_mae_kwh_day": per.get("baseline_mae_kwh_day"),
           "wired_kind": wired.get(learned), "pipeline_kind": kind, "configured": bool(use_type or dwellings)}
    trained = f"GoiEner {learned} meters ({n} supply points; held-out error {per.get('model_mae_kwh_day')} kWh a day "               f"against {per.get('baseline_mae_kwh_day')} for plain averages)" if n else "no trained table"
    if learned is None:
        return {**out, "status": "not_covered", "note": f"No demand type for '{building_use}'."}
    if learned not in wired:
        return {**out, "status": "not_covered",
                "note": f"The trained tables have {trained}, but the pipeline has no kind that uses them: it treats "
                        f"this building as a '{kind}'. Add a kind with its own yearly level before sharing."}
    if is_home and dwellings_source and homes != dwellings_source:
        return {**out, "status": "check",
                "note": f"Covered by {trained}. Catastro lists {dwellings_catastro} dwelling(s), the source "
                        f"{dwellings_source}: set dwellings = {dwellings_source} in the candidate list."}
    if kind != wired[learned]:
        return {**out, "status": "check",
                "note": f"Covered by {trained}, but without a use_type the pipeline treats this building as a "
                        f"'{kind}' (Catastro use: {current_use or 'none'}): set use_type = '{wired[learned]}' in the "
                        f"candidate list."}
    level = "The yearly level comes from the candidate list or the team dataset" if out["configured"] else         "The yearly level comes from floor area (kWh per m2, ASSUMPTION)"
    return {**out, "status": "ready", "note": f"Covered by {trained}. {level}, not a meter."}
