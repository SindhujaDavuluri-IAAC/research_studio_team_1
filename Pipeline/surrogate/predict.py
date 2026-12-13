"""Step 4 of the surrogate: an instant AI estimate for a new building from its Catastro reference.

    py -m surrogate.predict --catastro 2936566DF3823F [--kind office|school|sports] [--closed-weekends]
                            [--guests N] [--guest-demand-kwh X] [--find-guests] [--route legal|legal_hourly|wired]
    py -m surrogate.predict --check        # P180 and Escola Pere IV next to their real pipeline results

Needs internet for Catastro (a few seconds). Writes data/surrogate/predict_<ref>.json.
AI estimate. Run the full pipeline to confirm.
"""
from __future__ import annotations

import argparse
import json
import shutil
import time

import joblib
import numpy as np
import pandas as pd

from step01_select_host import catastro
from step05_forecast_demand.office_demand import KWH_PER_M2 as OFFICE_KWH_PER_M2
from step05_forecast_demand.use_demand import USES

from surrogate.collect_runs import DATA, PIPELINE, _load
from surrogate.train import MODELS, OPTION, OUT, X, from_scale

NOTE = "AI estimate. Run the full pipeline to confirm."
KWH_PER_M2 = {"office": dict(OFFICE_KWH_PER_M2), "school": dict(USES["school"]["kwh_m2"]),
              "sports": dict(USES["sports"]["kwh_m2"])}
GUEST_KINDS = ["office", "shop", "school", "home", "other"]
FOOTPRINTS = OUT / "real_footprints.json"
CHECK = {"p180": "2936566DF3823F", "esc_pereiv": "3241427DF3834A"}


def footprint_m2(refcat: str) -> float:
    """Step 01: Catastro building footprints on the plot, added up (m2)."""
    buildings, _ = catastro.buildings_for_refcat(refcat)
    return float(sum(b["footprint"].area for b in buildings))


def real_ratios(status: dict) -> dict:
    """Medians over the real buildings (ASSUMPTIONS, printed): usable m2 per footprint m2, kWp per usable m2,
    kWh per kWp of the LiDAR runs. Footprints are fetched once and cached in real_footprints.json."""
    cache = json.loads(FOOTPRINTS.read_text(encoding="utf-8")) if FOOTPRINTS.exists() else {}
    real = {b: s for b, s in status.items() if s.get("usable_m2") and s.get("kwp") and b != "cep9"}
    for b, s in real.items():
        if b not in cache:
            cache[b] = sum(footprint_m2(p) for p in s["plots"])
    FOOTPRINTS.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    return {
        "usable_per_footprint": float(np.median([real[b]["usable_m2"] / cache[b] for b in real if cache[b]])),
        "kwp_per_usable_m2": float(np.median([s["kwp"] / s["usable_m2"] for s in real.values()])),
        "kwh_per_kwp": float(np.median([s["kwh_per_kwp"] for s in real.values() if s.get("roof_source") == "lidar"])),
    }


def guess_kind(uses: dict) -> str:
    plain = {k.upper(): v for k, v in uses.items()}
    best = {"office": sum(v for k, v in plain.items() if k.startswith("OFICINA")),
            "school": sum(v for k, v in plain.items() if k.startswith("ENSE")),
            "sports": sum(v for k, v in plain.items() if k.startswith("DEPORTIVO"))}
    return max(best, key=best.get) if any(best.values()) else "office"


def median_guests(route: str) -> dict:
    """ASSUMPTION: the median guests of the real 100 m searches (real runs, this route, base demand)."""
    real = pd.read_csv(OUT / "real_runs.csv")
    r = real[(real.route == route) & (real.demand_case == "base")]
    out = {f"guests_{k}": float(r[f"guests_{k}"].median()) for k in GUEST_KINDS}
    out["guest_demand_kwh"] = float(r["guest_demand_kwh"].median())
    out["n_guests"] = float(r["n_guests"].median())
    return out


def split_guests(n: int, route: str) -> dict:
    """n guests split over kinds in the real runs' proportions (ASSUMPTION)."""
    real = pd.read_csv(OUT / "real_runs.csv")
    r = real[real.route == route]
    tot = {k: float(r[f"guests_{k}"].sum()) for k in GUEST_KINDS}
    s = sum(tot.values()) or 1.0
    raw = {k: n * v / s for k, v in tot.items()}
    out = {k: int(np.floor(v)) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: raw[k] - out[k], reverse=True)[: n - sum(out.values())]:
        out[k] += 1
    return {f"guests_{k}": v for k, v in out.items()}


def find_guests(refcat: str) -> dict:
    """Step 07's Catastro candidate search within 100 m (about 30 s). Every candidate counts (no fit filter)."""
    from pyproj import Transformer
    from shapely.ops import unary_union
    from step07_share_energy.candidates import MAX_DISTANCE_M, from_catastro
    buildings, _ = catastro.buildings_for_refcat(refcat)
    outline = unary_union([b["footprint"] for b in buildings])
    lon, lat = Transformer.from_crs("EPSG:25831", "EPSG:4326", always_xy=True).transform(outline.centroid.x,
                                                                                         outline.centroid.y)
    cache = OUT / "catastro_cache.json"      # own copy: step 07's shared cache file is left untouched
    if not cache.exists():
        shutil.copyfile(DATA / "neighbours" / "catastro_cache.json", cache)
    rows = [r for r in from_catastro(lat, lon, MAX_DISTANCE_M, str(cache),
                                     host_outline=outline) if r["building_id"][:14] != refcat[:14]]
    out = {f"guests_{k}": 0 for k in GUEST_KINDS}
    for r in rows:
        k = r["use_type"] if r["use_type"] in GUEST_KINDS else "other"
        out[f"guests_{k}"] += 1
    out["guest_demand_kwh"] = float(sum(r["yearly_kwh"] or 0 for r in rows))
    out["n_guests"] = len(rows)
    return out


def estimate(features: dict) -> dict:
    """Run every saved model on one row of features; ranges from the cross-validation error."""
    meta = _load(MODELS / "meta.json")
    row = pd.DataFrame([features])
    row["yearly_kwh"] = row["kwp"] * row["kwh_per_kwp"]
    x = X(row)
    out = {}
    for t, how in meta["targets"].items():
        z = float(joblib.load(MODELS / f"{t}.joblib").predict(x)[0])
        band = meta["error_bands"][t]["p80_abs_error"]
        lo, mid, hi = (float(from_scale(row, t, pd.Series([v])).iloc[0]) for v in (z - band, z, z + band))
        if t.startswith("payback") or t.endswith("_kwh"):
            lo, mid = max(lo, 0.0), max(mid, 0.0)
        if t == "self_use_share":
            lo, mid, hi = max(lo, 0.0), min(max(mid, 0.0), 1.0), min(hi, 1.0)
        lo, hi = min(lo, mid), max(hi, mid)
        out[t] = {"estimate": round(mid, 4 if t == "self_use_share" else 1), "low": round(lo, 4 if t == "self_use_share" else 1),
                  "high": round(hi, 4 if t == "self_use_share" else 1)}
    clf = joblib.load(MODELS / f"{OPTION}.joblib")
    p = clf.predict_proba(x)[0]
    out[OPTION] = {"estimate": str(clf.classes_[int(np.argmax(p))]),
                   "probabilities": {str(c): round(float(v), 3) for c, v in zip(clf.classes_, p)}}
    if features["guests_office"] + features["guests_shop"] + features["guests_school"] + features["guests_home"] \
            + features["guests_other"] == 0:
        out["npv_b"]["note"] = out["payback_b"]["note"] = "no guests: option B does not exist"
        out[OPTION] = {"estimate": "A", "probabilities": {"A": 1.0, "B": 0.0}, "note": "no guests: only option A"}
    return out


def predict(refcat: str, kind: str | None = None, closed_weekends: bool = False, guests: int | None = None,
            guest_demand_kwh: float | None = None, find: bool = False, route: str = "legal", save: bool = True) -> dict:
    t0 = time.time()
    from run_all_properties import demand_floor   # the same floor-area rules run_all uses for step 05
    status = _load(DATA / "run_all" / "status.json")
    ratios = real_ratios(status)
    fp = footprint_m2(refcat)
    _, uses, _, _ = demand_floor({"plots": [refcat]}, "office")
    kind = kind or guess_kind(uses)
    floor, uses, floor_source, _ = demand_floor({"plots": [refcat]}, kind)
    if not floor:
        floor = round(sum(uses.values()))
        floor_source = "every Catastro use added up (the kind's own uses are 0 m2): ASSUMPTION"
    usable = fp * ratios["usable_per_footprint"]
    kwp = usable * ratios["kwp_per_usable_m2"]
    yearly = kwp * ratios["kwh_per_kwp"]
    demand = floor * KWH_PER_M2[kind]["base"]
    assumptions = {
        "usable_m2": f"footprint {fp:,.0f} m2 x {ratios['usable_per_footprint']:.3f} (median usable/footprint of the "
                     "real buildings) (ASSUMPTION)",
        "kwp": f"usable m2 x {ratios['kwp_per_usable_m2']:.4f} kWp/m2 (median of the real buildings) (ASSUMPTION)",
        "kwh_per_kwp": f"{ratios['kwh_per_kwp']:.0f} (median of the LiDAR runs) (ASSUMPTION)",
        "demand_kwh": f"{floor:,.0f} m2 ({floor_source}) x {KWH_PER_M2[kind]['base']:g} kWh/m2 ({kind}, base, step 05)",
    }
    if find:
        g = find_guests(refcat)
        assumptions["guests"] = "step 07 Catastro search within 100 m, every candidate counted"
    elif guests is not None:
        g = split_guests(guests, route)
        g["n_guests"] = guests
        g["guest_demand_kwh"] = guest_demand_kwh if guest_demand_kwh is not None else median_guests(route)["guest_demand_kwh"]
        assumptions["guests"] = (f"{guests} guests split over kinds as in the real runs (ASSUMPTION); demand "
                                 + ("given" if guest_demand_kwh is not None else "= median of the real 100 m searches (ASSUMPTION)"))
    else:
        g = median_guests(route)
        if guest_demand_kwh is not None:
            g["guest_demand_kwh"] = guest_demand_kwh
        assumptions["guests"] = "median guest count and demand of the real 100 m searches (ASSUMPTION)"
    features = {"kind": kind, "weekend": "closed" if closed_weekends else "open", "route": route,
                "kwp": kwp, "kwh_per_kwp": ratios["kwh_per_kwp"], "floor_m2": floor, "demand_ratio": demand / yearly,
                **{f"guests_{k}": g[f"guests_{k}"] for k in GUEST_KINDS}, "guest_demand_kwh": g["guest_demand_kwh"]}
    result = {
        "catastro": refcat, "kind": kind, "note": NOTE,
        "inputs": {"footprint_m2": round(fp, 1), "usable_m2": round(usable, 1), "kwp": round(kwp, 2),
                   "yearly_kwh": round(yearly), "floor_m2": floor, "host_demand_kwh": round(demand),
                   "catastro_uses_m2": uses, **{k: v for k, v in features.items() if k not in ("kwp",)}},
        "assumptions": assumptions,
        "estimate": estimate(features),
    }
    result["seconds"] = round(time.time() - t0, 2)
    if save:
        (OUT / f"predict_{refcat}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def show(res: dict, real: dict | None = None):
    print(f"\n{res['catastro']} ({res['kind']}): {NOTE}")
    for k, v in res["assumptions"].items():
        print(f"  {k}: {v}")
    i = res["inputs"]
    print(f"  -> {i['kwp']:.1f} kWp, {i['yearly_kwh']:,} kWh a year, demand {i['host_demand_kwh']:,} kWh")
    head = f"  {'target':16s} {'AI estimate':>14s} {'range':>26s}" + (f" {'pipeline':>14s}" if real else "")
    print(head)
    for t, v in res["estimate"].items():
        if t == OPTION:
            line = f"  {t:16s} {v['estimate']:>14s} {str(v['probabilities']):>26s}"
            if real:
                line += f" {str(real.get(t)):>14s}"
        else:
            rng = f"{v['low']:,.2f} .. {v['high']:,.2f}"
            line = f"  {t:16s} {v['estimate']:>14,.2f} {rng:>26s}"
            if real:
                rv = real.get(t)
                line += f" {rv:>14,.2f}" if isinstance(rv, (int, float)) and rv == rv else f" {'-':>14s}"
        print(line)
    print(f"  run time {res['seconds']} s")


def check():
    """P180 and Escola Pere IV: the estimate next to the real pipeline run (main layout, base, open, legal)."""
    status = _load(DATA / "run_all" / "status.json")
    real = pd.read_csv(OUT / "real_runs.csv")
    out = {}
    for b, ref in CHECK.items():
        r = real[(real.run == f"{b}_base_legal")].iloc[0].to_dict()
        res = predict(ref, kind=status[b]["kind"])
        show(res, r)
        out[b] = {"catastro": ref, "seconds": res["seconds"], "inputs": res["inputs"],
                  "estimate": res["estimate"], "pipeline": {k: r[k] for k in list(res["estimate"]) if k in r},
                  "pipeline_inputs": {k: r[k] for k in ("usable_m2", "kwp", "yearly_kwh", "floor_m2", "host_demand_kwh",
                                                        "n_guests", "guest_demand_kwh")}}
    (OUT / "predict_check.json").write_text(json.dumps(out, indent=2, default=float), encoding="utf-8")
    return out


def main(argv=None):
    import os
    os.chdir(PIPELINE)
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--catastro", help="14-character Catastro plot reference")
    ap.add_argument("--kind", choices=["office", "school", "sports"])
    ap.add_argument("--closed-weekends", action="store_true")
    ap.add_argument("--guests", type=int)
    ap.add_argument("--guest-demand-kwh", type=float)
    ap.add_argument("--find-guests", action="store_true", help="step 07's Catastro search within 100 m (about 30 s)")
    ap.add_argument("--route", default="legal", choices=["legal", "legal_hourly", "wired"])
    ap.add_argument("--check", action="store_true", help="P180 and Escola Pere IV vs their real results")
    a = ap.parse_args(argv)
    if a.check:
        return check()
    if not a.catastro or len(a.catastro) < 14:
        ap.error("--catastro needs a 14-character reference")
    res = predict(a.catastro[:14], a.kind, a.closed_weekends, a.guests, a.guest_demand_kwh, a.find_guests, a.route)
    show(res)
    print(f"-> {OUT / ('predict_' + a.catastro[:14] + '.json')}")
    return res


if __name__ == "__main__":
    main()
