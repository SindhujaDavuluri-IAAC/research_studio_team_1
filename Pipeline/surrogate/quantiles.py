"""Per-building ranges: 10th and 90th percentile models for surplus, NPV A, NPV B and payback B.

    py -m surrogate.quantiles        leave-one-building-out coverage, then the final quantile models
                                     -> data/surrogate/models/q10_<target>.joblib, q90_<target>.joblib, quantiles.json

Each quantile model is a HistGradientBoostingRegressor with loss="quantile", trained on the same rows, inputs and
size-free scale as the point models (train.py, current final settings read from models/meta.json).

Coverage = the share of real runs whose pipeline value falls inside the 10-90 range, with that run's building left
out of training (target about 80%). The raw quantile models learn the spread between variants of known buildings,
not the extra error of an unseen building, so they can come out too narrow. They are then widened by a margin c on
the size-free scale (conformalised quantile regression): c = the 80th percentile of max(q10 - y, y - q90) over the
left-out runs. The calibrated coverage is itself checked leave-one-building-out: each building's c comes from the
other buildings' runs only.
"""
import json
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from surrogate import train as tr
from surrogate.collect_runs import DATA

OUT = DATA / "surrogate"
MODELS = OUT / "models"
Q_TARGETS = ["surplus_kwh", "npv_a", "npv_b", "payback_b"]
QUANTILES = {"q10": 0.10, "q90": 0.90}
COVER = 0.80      # the 10-90 range should hold about 80% of the left-out runs


def qreg(alpha: float) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(loss="quantile", quantile=alpha, categorical_features="from_dtype", **tr.HGB)


def settings() -> tuple[bool, bool]:
    """The final models' inputs (extra, shape), from models/meta.json."""
    meta = json.loads((MODELS / "meta.json").read_text(encoding="utf-8"))
    return set(tr.EXTRA) <= set(meta["features"]), set(tr.SHAPE) <= set(meta["features"])


def _fit(train: pd.DataFrame, t: str) -> dict:
    d = train[train[t].notna()]
    x, z = tr.X(d), tr.to_scale(d, t, d[t])
    return {q: qreg(a).fit(x, z) for q, a in QUANTILES.items()}


def to_range(d: pd.DataFrame, t: str, z_lo, z_hi, c: float = 0.0):
    """Size-free quantiles (+/- margin c) -> (low, high) in the target's own units, ordered."""
    lo = tr.from_scale(d, t, pd.Series(np.asarray(z_lo) - c, index=d.index))
    hi = tr.from_scale(d, t, pd.Series(np.asarray(z_hi) + c, index=d.index))
    lo, hi = np.minimum(lo, hi), np.maximum(lo, hi)
    if t.startswith("payback"):
        lo, hi = lo.clip(0, tr.PAYBACK_CAP), hi.clip(0, tr.PAYBACK_CAP)
    return lo, hi


def leave_one_building_out(d: pd.DataFrame) -> dict:
    real = d[d["source"] == "real"]
    res = {}
    for t in Q_TARGETS:
        rows = []
        for b in sorted(real["base_building"].unique()):
            test = real[(real["base_building"] == b) & real[t].notna()]
            if test.empty:
                continue
            m = _fit(d[d["base_building"] != b], t)
            z = tr.to_scale(test, t, test[t])
            q10, q90 = m["q10"].predict(tr.X(test)), m["q90"].predict(tr.X(test))
            rows.append(pd.DataFrame({"building": b, "z": z.values, "q10": q10, "q90": q90, "y": test[t].values},
                                     index=test.index))
        r = pd.concat(rows)
        r["score"] = np.maximum(r["q10"] - r["z"], r["z"] - r["q90"])     # > 0: outside the raw range
        lo, hi = to_range(real.loc[r.index], t, r["q10"], r["q90"])
        raw = float(((r["y"] >= lo) & (r["y"] <= hi)).mean())
        inside = []
        for b, g in r.groupby("building"):           # c from the other buildings only
            c_b = float(np.quantile(r.loc[r["building"] != b, "score"], COVER))
            lo, hi = to_range(real.loc[g.index], t, g["q10"], g["q90"], c_b)
            inside.append((g["y"] >= lo) & (g["y"] <= hi))
        inside = pd.concat(inside)
        res[t] = {"coverage_raw": round(raw, 4), "coverage_calibrated": round(float(inside.mean()), 4),
                  "margin_c": float(np.quantile(r["score"], COVER)), "scale": tr.TARGETS[t], "n": int(len(r)),
                  "per_building_calibrated": {b: round(float(inside[r["building"] == b].mean()), 3)
                                              for b in sorted(r["building"].unique())}}
        print(f"{t:12s} raw {raw:.1%}  calibrated {inside.mean():.1%}  (n {len(r)})", flush=True)
    return res


def fit_final(d: pd.DataFrame, cover: dict):
    for t in Q_TARGETS:
        for q, m in _fit(d, t).items():
            joblib.dump(m, MODELS / f"{q}_{t}.joblib")
    meta = {"targets": Q_TARGETS, "quantiles": QUANTILES, "cover": COVER,
            "how": "HistGradientBoostingRegressor(loss='quantile') at 0.1 and 0.9 on the size-free scale, widened by "
                   "margin_c (conformalised, from the leave-one-building-out runs)",
            "coverage": cover}
    (MODELS / "quantiles.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def main():
    t0 = time.time()
    tr.set_features(*settings())
    d = tr.load(None)      # skips the buildings in excluded_buildings.json
    print(f"{len(d)} rows, {d.base_building.nunique()} buildings, inputs {tr.FEATURES}", flush=True)
    cover = leave_one_building_out(d)
    fit_final(d, cover)
    print(f"-> {MODELS} ({time.time() - t0:.0f} s)")
    return cover


if __name__ == "__main__":
    main()
