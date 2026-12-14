"""Three extra model inputs that help the sharing route (option B), computable for a new building with no hourly files.

  pv_offday_share     share of the roof's yearly PV that falls on weekends and Barcelona 2025 public holidays
  est_surplus_share   the host's yearly surplus after self-use, estimated hour by hour from the step 05 kind shape
                      (est_surplus_kwh), as a share of the yearly PV kWh so the model sees it size-free
  guest_daytime_share the guests' combined use between 10:00 and 17:00 local time, as a share of their yearly use

Everything comes from step 05's rule-of-thumb kind shapes (baseline_profiles.profile_shapes) and a PV profile
scaled to the roof's yearly kWh: the base roof's own pv_hourly.csv for real runs and variants, and the median
normalised profile of the studied roofs for a new address (pv_shape_median.csv, written here).

    py -m surrogate.features        adds the three columns to real_runs.csv and variants.csv (in place)
"""
from __future__ import annotations

import csv
import random
from functools import lru_cache

import numpy as np
import pandas as pd

from step04_read_host_demand import host_table
from step05_forecast_demand import baseline_profiles as dm
from step05_forecast_demand.barcelona_pseudo_demand import HOLIDAYS

from surrogate.collect_runs import DATA, PIPELINE, _load

OUT = DATA / "surrogate"
PV_SHAPE = OUT / "pv_shape_median.csv"
DAYTIME = (10, 17)          # ASSUMPTION: "daytime" = 10:00-17:00 local, the hours a PV roof gives most
FIRST_BATCH = 5000          # variants 0-4999: seed 0, made before the guest_ids column existed
NEW_COLUMNS = ["pv_offday_share", "est_surplus_kwh", "est_surplus_share", "guest_daytime_share"]
# ASSUMPTION: a sports host takes the office shape (step 05 has no sports shape; owner_schedule does the same).
HOST_SHAPE_KIND = {"office": "office", "school": "school", "sports": "office"}


@lru_cache(maxsize=1)
def clock():
    """The 2025 replay clock every real host table shares (UTC)."""
    run = next(p for p in sorted((DATA / "host").iterdir()) if (p / "pv_hourly.csv").exists())
    return host_table.read_host_table(run)["times"]


@lru_cache(maxsize=1)
def calendar():
    hour, weekday, _ = dm.local_hours(clock())
    t = np.asarray(clock(), dtype="datetime64[m]")
    month = (t.astype("datetime64[M]").astype(int) % 12) + 1
    local = t + np.where((month >= 4) & (month <= 10), 120, 60).astype("timedelta64[m]")
    days = local.astype("datetime64[D]")
    hol = np.isin(days, np.array([np.datetime64(d) for y in HOLIDAYS for d in HOLIDAYS[y]]))
    return hour, weekday, (weekday >= 5) | hol


@lru_cache(maxsize=1)
def kind_shapes() -> dict:
    return dm.profile_shapes(clock())


@lru_cache(maxsize=8)
def host_shape(kind: str, weekend: str) -> np.ndarray:
    """Step 05 shape of the host. The rule shapes are already low at weekends ("closed"); "open" copies Friday's
    hours onto Saturday and Sunday (simpler choice, see run_log.md)."""
    s = kind_shapes()[HOST_SHAPE_KIND.get(kind, "office")].copy()
    if weekend == "open":
        _, weekday, _ = calendar()
        idx = np.arange(len(s))
        src = np.where(weekday == 5, idx - 24, np.where(weekday == 6, idx - 48, idx))
        s = s[np.clip(src, 0, len(s) - 1)]
    return s / s.sum()


@lru_cache(maxsize=1)
def daytime_share_by_kind() -> dict:
    hour, _, _ = calendar()
    m = (hour >= DAYTIME[0]) & (hour < DAYTIME[1])
    return {k: float(v[m].sum() / v.sum()) for k, v in kind_shapes().items()}


def guest_daytime_share(guests: list[tuple[str, float]]) -> float:
    """guests: (use kind, yearly kWh). Demand-weighted daytime share; NaN with no guests."""
    tot = sum(y for _, y in guests)
    if not guests or tot <= 0:
        return float("nan")
    share = daytime_share_by_kind()
    return sum(y * share.get(k, share["home"]) for k, y in guests) / tot


def pv_features(pv_shape: np.ndarray, yearly_kwh: float, kind: str, weekend: str, host_kwh: float) -> dict:
    """pv_shape sums to 1. The host's surplus = sum over hours of max(0, PV - host use)."""
    _, _, offday = calendar()
    pv = pv_shape * yearly_kwh
    surplus = float(np.maximum(pv - host_shape(kind, weekend) * host_kwh, 0).sum())
    return {"pv_offday_share": round(float(pv_shape[offday].sum()), 4), "est_surplus_kwh": round(surplus),
            "est_surplus_share": round(surplus / yearly_kwh, 4) if yearly_kwh else float("nan")}


@lru_cache(maxsize=64)
def pv_shape_of(host_dir: str) -> np.ndarray:
    with open(PIPELINE / host_dir / "pv_hourly.csv", newline="", encoding="utf-8") as f:
        v = np.array([float(r["generation_kwh"]) for r in csv.DictReader(f)])
    return v / v.sum()


def median_pv_shape() -> np.ndarray:
    """ASSUMPTION: a new roof follows the hour-by-hour median of the studied roofs' normalised PV profiles."""
    if PV_SHAPE.exists():
        return pd.read_csv(PV_SHAPE)["share"].to_numpy()
    raise SystemExit(f"{PV_SHAPE} missing: run py -m surrogate.features first")


def _write_median_shape(real: pd.DataFrame, roi_inputs):
    base = real[(real.route == "legal") & (real.demand_case == "base") & (real.weekend == "open")]
    shapes = np.array([pv_shape_of(roi_inputs(r)["host_dir"]) for r in base.drop_duplicates("building_id").run])
    med = np.median(shapes, axis=0)
    med /= med.sum()
    pd.DataFrame({"timestamp_utc": [str(t) for t in clock()], "share": np.round(med, 9)}).to_csv(PV_SHAPE, index=False)


def _variant_guest_ids(var: pd.DataFrame, pool) -> dict:
    """The guests of each variant: from the guest_ids column, or for the first batch (seed 0, before that column
    existed) by replaying make_variants' own draw with the same seed."""
    from surrogate.make_variants import draw
    out = {}
    if "guest_ids" in var:      # written from the second batch on; empty = no guests
        for v, g in zip(var.variant, var.guest_ids):
            if int(v) >= FIRST_BATCH:
                out[int(v)] = g.split("|") if isinstance(g, str) and g else []
    missing = {int(v) for v in var.variant if int(v) not in out}
    if missing:
        rng = random.Random(0)
        for v in (draw(pool, rng, i) for i in range(max(missing) + 1)):
            if v["variant"] in missing:
                grng = random.Random(v["guest_seed"])
                out[v["variant"]] = grng.sample(pool.guest_ids, min(v["n_guests"], len(pool.guest_ids)))
    return out


def variant_features(pool, row: dict, guest_ids: list[str]) -> dict:
    """The three inputs for one make_variants row (its base run's PV profile, its pooled guests)."""
    f = pv_features(pv_shape_of(pool.roi_inputs(row["base_run"])["host_dir"]), float(row["kwp"]) * float(row["kwh_per_kwp"]),
                    row["kind"], row["weekend"], float(row["host_demand_kwh"]))
    f["guest_daytime_share"] = guest_daytime_share(
        [((pool.guests[i][0].get("use_type") or "home").lower(), float(pool.guests[i][1].sum())) for i in guest_ids])
    return f


def add_features(write: bool = True):
    import os
    from surrogate.make_variants import Pool
    os.chdir(PIPELINE)
    pool = Pool()
    real = pd.read_csv(OUT / "real_runs.csv")
    var = pd.read_csv(OUT / "variants.csv", dtype={"guest_ids": str}, keep_default_na=False, na_values=[""])
    _write_median_shape(real, pool.roi_inputs)
    gkind = {g: (row.get("use_type") or "home").lower() for g, (row, _, _, _) in pool.guests.items()}
    gyear = {g: float(use.sum()) for g, (_, use, _, _) in pool.guests.items()}
    unmatched = 0

    def real_guests(run):
        nonlocal unmatched
        gs = []
        for g in _load(DATA / "roi" / run / "roi_summary.json").get("guests") or []:
            if g["id"] in gyear:
                gs.append((gkind[g["id"]], gyear[g["id"]]))
            else:
                unmatched += 1
                gs.append(((g.get("use_type") or "home").lower(), 1.0))   # unknown size: equal weight
        return gs

    rows = []
    for r in real.itertuples():
        f = pv_features(pv_shape_of(pool.roi_inputs(r.run)["host_dir"]), r.kwp * r.kwh_per_kwp, r.kind, r.weekend,
                        r.host_demand_kwh)
        f["guest_daytime_share"] = guest_daytime_share(real_guests(r.run))
        rows.append(f)
    real = _with(real, rows)

    # The first batch has no guest_ids column and its replay depends on the pooled guest list, which grows when
    # new buildings are run. Once its guest share has been worked out (against the 13-building pool it was drawn
    # from), keep it rather than replaying against a different pool.
    kept = {}
    if "guest_daytime_share" in var:
        for v, g, n in zip(var.variant, var.guest_daytime_share, var.n_guests):
            if int(v) < FIRST_BATCH and (pd.notna(g) or int(n) == 0):
                kept[int(v)] = float(g) if pd.notna(g) else float("nan")    # NaN = no guests
    gids = _variant_guest_ids(var[~var.variant.astype(int).isin(kept)], pool)
    check = 0
    rows = []
    for r in var.to_dict("records"):
        v = int(r["variant"])
        if v in kept:
            check += 1
            f = variant_features(pool, r, [])
            f["guest_daytime_share"] = kept[v]
            rows.append(f)
            continue
        ids = gids[v]
        check += len(ids) == int(r["n_guests"])
        rows.append(variant_features(pool, r, ids))
    var = _with(var, rows)
    if write:
        real.to_csv(OUT / "real_runs.csv", index=False)
        var.to_csv(OUT / "variants.csv", index=False)
    print(f"features added: {len(real)} real runs ({unmatched} guests not in the pooled shortlists, equal weight), "
          f"{len(var)} variants (guest count matches the replayed guests in {check} of {len(var)})")
    return real, var


def _with(d: pd.DataFrame, rows: list[dict]) -> pd.DataFrame:
    f = pd.DataFrame(rows, index=d.index)
    return pd.concat([d.drop(columns=[c for c in NEW_COLUMNS if c in d]), f[NEW_COLUMNS]], axis=1)


if __name__ == "__main__":
    add_features()
