"""Roof shape features from the Catastro bulk index, and three small roof sub-models that use them.

    py -m surrogate.roof_shape          # shapes of the real buildings -> roof_shapes.csv; fit and score the sub-models

roof_features(refcat or [refcats]) -> footprint m2, perimeter m, compactness (4 pi area / perimeter^2; 1 = a circle,
0.785 = a square), main axis angle (the long side of the minimum rotated rectangle, degrees from east, folded to 0-90:
0 = long axis east-west, 90 = north-south), rectangle fill (area / that rectangle's area), max floors above ground,
number of building parts, and the share of the parts' footprint in the tallest part(s).
The local index is the Poblenou one when it has the plot, otherwise the city-wide one (surrogate/catastro_atom.py).

The sub-models predict, per real building, from those features:
  usable_per_footprint   usable m2 / footprint m2
  kwp_per_usable_m2      kWp / usable m2
  kwh_per_kwp            kWh per kWp (LiDAR roofs only, as the median it replaces)
Each is scored leave-one-building-out against the median of the other buildings (today's rule in predict.py) and
kept only if its mean absolute error is lower. Kept ones go to data/surrogate/models/roof_<target>.joblib and
roof_models.json; predict.py uses them instead of the medians.
"""
from __future__ import annotations

import json
import math
import pickle
from functools import lru_cache

import numpy as np
import pandas as pd

from surrogate.catastro_atom import CITY_INDEX, INDEX
from surrogate.excluded import ids as excluded_ids
from surrogate.collect_runs import DATA, _load

OUT = DATA / "surrogate"
SHAPES = OUT / "roof_shapes.csv"
MODELS = OUT / "models"
ROOF_MODELS = MODELS / "roof_models.json"
SHAPE_FEATURES = ["compactness", "axis_angle_deg", "rect_fill", "floors_max", "n_parts", "tallest_share"]
SUB_FEATURES = ["footprint_m2", "perimeter_m"] + SHAPE_FEATURES
SUB_TARGETS = ["usable_per_footprint", "kwp_per_usable_m2", "kwh_per_kwp"]


@lru_cache(maxsize=2)
def _index(path):
    with open(path, "rb") as f:
        return pickle.load(f)


def _plot(ref: str):
    """(buildings, parts) of a plot from the Poblenou index if it has it, else the city index."""
    for path in (INDEX, CITY_INDEX):
        if path.exists():
            d = _index(str(path))
            if ref in d["buildings"]:
                return d["buildings"][ref], d["parts"].get(ref, [])
    raise LookupError(f"plot {ref} is in neither local Catastro index")


def axis_angle(geom) -> float:
    """Long side of the minimum rotated rectangle, degrees from east folded to 0-90."""
    rect = geom.minimum_rotated_rectangle
    xy = list(rect.exterior.coords)
    edges = [(xy[1][0] - xy[0][0], xy[1][1] - xy[0][1]), (xy[2][0] - xy[1][0], xy[2][1] - xy[1][1])]
    dx, dy = max(edges, key=lambda e: math.hypot(*e))
    a = math.degrees(math.atan2(dy, dx)) % 180.0
    return round(min(a, 180.0 - a), 2)


def shape_of(footprint, parts: list) -> dict:
    """The features of one outline (EPSG:25831, metres) and its building parts [(polygon, floors), ...]."""
    area, perim = footprint.area, footprint.length
    rect = footprint.minimum_rotated_rectangle
    floors = [f for _, f in parts if f]
    top = max(floors) if floors else None
    part_area = sum(g.area for g, _ in parts)
    return {"footprint_m2": round(area, 1), "perimeter_m": round(perim, 1),
            "compactness": round(4 * math.pi * area / perim ** 2, 4) if perim else np.nan,
            "axis_angle_deg": axis_angle(footprint),
            "rect_fill": round(area / rect.area, 4) if rect.area else np.nan,
            "floors_max": top if top is not None else np.nan,
            "n_parts": len(parts),
            "tallest_share": round(sum(g.area for g, f in parts if f == top) / part_area, 4) if top and part_area else np.nan}


def roof_features(refcat) -> dict:
    """Shape features of a plot (or several plots of one site) from the local Catastro bulk index."""
    from shapely.ops import unary_union
    refs = [refcat] if isinstance(refcat, str) else list(refcat)
    outlines, parts = [], []
    for r in refs:
        bs, ps = _plot(r[:14])
        outlines += [b["footprint"] for b in bs if b["footprint"] is not None]
        parts += [(p["footprint"], p["floors_above_ground"]) for p in ps if p["footprint"] is not None]
    return shape_of(unary_union(outlines), parts)


def real_buildings() -> pd.DataFrame:
    """One row per real building with its plots' shape features and the three roof ratios (from status.json)."""
    status = _load(DATA / "run_all" / "status.json")
    skip = excluded_ids()
    rows = []
    for b, s in status.items():
        if b == "cep9" or b in skip or not s.get("plots") or not s.get("usable_m2") or not s.get("kwp"):
            continue
        try:
            f = roof_features(s["plots"])
        except LookupError as e:
            print(f"{b}: no shape ({e})")
            continue
        rows.append({"building": b, "kind": s.get("kind", "office"), "roof_source": s.get("roof_source"), **f,
                     "usable_per_footprint": s["usable_m2"] / f["footprint_m2"],
                     "kwp_per_usable_m2": s["kwp"] / s["usable_m2"],
                     "kwh_per_kwp": s.get("kwh_per_kwp")})
    d = pd.DataFrame(rows)
    d.to_csv(SHAPES, index=False)
    return d


def _models():
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import RidgeCV
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.impute import SimpleImputer
    # ASSUMPTION: settings for ~20 rows (small leaves, few trees; ridge alpha chosen by its own inner CV)
    return {"hgb": lambda: HistGradientBoostingRegressor(max_iter=60, learning_rate=0.08, max_leaf_nodes=4,
                                                         min_samples_leaf=3, random_state=0),
            "ridge": lambda: make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                           RidgeCV(alphas=np.logspace(-2, 3, 21)))}


def _rows_for(d: pd.DataFrame, target: str) -> pd.DataFrame:
    r = d[d[target].notna()]
    return r[r.roof_source == "lidar"] if target == "kwh_per_kwp" else r     # as the median it replaces


def score_sub_models(d: pd.DataFrame) -> dict:
    """Leave one building out: the median of the others vs each model trained on the others."""
    out = {}
    for t in SUB_TARGETS:
        r = _rows_for(d, t).reset_index(drop=True)
        errs = {"median": [], **{k: [] for k in _models()}}
        for i in range(len(r)):
            tr, te = r.drop(index=i), r.iloc[[i]]
            y = float(te[t].iloc[0])
            errs["median"].append(abs(float(tr[t].median()) - y) / y)
            for k, make in _models().items():
                m = make().fit(tr[SUB_FEATURES], tr[t])
                errs[k].append(abs(float(m.predict(te[SUB_FEATURES])[0]) - y) / y)
        mape = {k: round(float(np.mean(v)) * 100, 1) for k, v in errs.items()}
        best = min((k for k in mape if k != "median"), key=mape.get)
        out[t] = {"buildings": len(r), "mean_abs_pct_error": mape, "best_model": best,
                  "kept": mape[best] < mape["median"]}
    return out


def fit_sub_models(write: bool = True) -> dict:
    import joblib
    d = real_buildings()
    res = score_sub_models(d)
    for t, s in res.items():
        r = _rows_for(d, t)
        s["range"] = [float(r[t].min()), float(r[t].max())]
        path = MODELS / f"roof_{t}.joblib"
        if s["kept"]:
            m = _models()[s["best_model"]]().fit(r[SUB_FEATURES], r[t])
            if write:
                joblib.dump(m, path)
        elif write and path.exists():
            path.unlink()
    meta = {"features": SUB_FEATURES, "targets": res, "buildings": sorted(d.building),
            "how": "leave one building out, mean absolute % error of the ratio; a model is kept only if it beats the "
                   "median of the other buildings"}
    if write:
        ROOF_MODELS.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


_SUB = {}


def roof_ratios(features: dict, medians: dict) -> tuple[dict, dict]:
    """The three roof ratios for a new building: a kept sub-model, otherwise the median. -> (ratios, how)."""
    import joblib
    meta = _load(ROOF_MODELS) if ROOF_MODELS.exists() else {"targets": {}}
    ratios, how = dict(medians), {}
    x = pd.DataFrame([{k: features.get(k, np.nan) for k in SUB_FEATURES}])
    for t in SUB_TARGETS:
        s = meta["targets"].get(t)
        if s and s["kept"] and (MODELS / f"roof_{t}.joblib").exists():
            key = str(MODELS / f"roof_{t}.joblib")
            if key not in _SUB:
                _SUB[key] = joblib.load(key)
            v = float(_SUB[key].predict(x)[0])
            # ASSUMPTION: kept inside the range of the real buildings' values (a shape far outside them is not trusted)
            lo, hi = s.get("range", [None, None]) if s.get("range") else (None, None)
            ratios[t] = v if lo is None else min(max(v, lo), hi)
            how[t] = f"{s['best_model']} roof sub-model from the footprint shape"
        else:
            how[t] = "median of the real buildings (ASSUMPTION)"
    return ratios, how


if __name__ == "__main__":
    m = fit_sub_models()
    print(json.dumps(m["targets"], indent=1))
