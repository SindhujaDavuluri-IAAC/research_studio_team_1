"""Step 3 of the surrogate: train one model per target on the real runs and the virtual variants.

    py -m surrogate.train

Reads data/surrogate/real_runs.csv and variants.csv and writes
  data/surrogate/metrics.json            GroupKFold and leave-one-building-out scores
  data/surrogate/models/*.joblib         the final models (fitted on everything) + meta.json
  data/surrogate/pred_vs_pipeline.png    surplus kWh, NPV B, payback B: model vs pipeline, real runs
  data/surrogate/feature_importance.png  permutation importance per target
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.model_selection import GroupKFold

from surrogate.collect_runs import DATA
from surrogate.excluded import ids as excluded_ids

OUT = DATA / "surrogate"
MODELS = OUT / "models"

# Inputs that are cheap for a new address (Catastro + rules of thumb), plus the sharing route the user picks.
CATEGORICAL = ["kind", "weekend", "route"]
NUMERIC = ["kwp", "kwh_per_kwp", "floor_m2", "demand_ratio",
           "guests_office", "guests_shop", "guests_school", "guests_home", "guests_other", "guest_demand_kwh"]
# The three extra inputs for the sharing route (surrogate/features.py), switched on by set_features(True)
EXTRA = ["pv_offday_share", "est_surplus_share", "guest_daytime_share"]
FEATURES = CATEGORICAL + NUMERIC


# Roof shape inputs from the Catastro bulk index (surrogate/roof_shape.py), per base building, switched on by shape=True.
# Size-free, so a variant takes its base roof's shape whatever its scale factor.
SHAPE = ["compactness", "axis_angle_deg", "rect_fill", "floors_max", "n_parts", "tallest_share"]


def set_features(extra: bool, shape: bool = False):
    """Use the base inputs, plus EXTRA and / or SHAPE (module-wide, read by X, fit_final and the charts)."""
    global FEATURES
    FEATURES = CATEGORICAL + NUMERIC + (EXTRA if extra else []) + (SHAPE if shape else [])
    return FEATURES
CATEGORIES = {"kind": ["office", "school", "sports"], "weekend": ["open", "closed"],
              "route": ["legal", "legal_hourly", "wired"]}

# Each numeric target is learnt on a size-free scale and turned back afterwards:
#   kWh targets as a share of the yearly PV kWh, NPV per kWp, payback and self-use share as they are.
TARGETS = {
    "self_use_share": "none",
    "surplus_kwh": "per_yearly_kwh",
    "shared_kwh": "per_yearly_kwh",
    "grid_kwh": "per_yearly_kwh",
    "npv_a": "per_kwp",
    "npv_b": "per_kwp",
    "payback_a": "none",
    "payback_b": "none",
}
OPTION = "recommended"

# "Within 10%" needs a floor for values near zero.  ASSUMPTION: these floors (1% of the yearly kWh,
# EUR 1,000, 0.5 years, 0.01 of share) are judgement calls, not from any source.
FLOORS = {"per_yearly_kwh": lambda d: 0.01 * d["yearly_kwh"], "npv": 1000.0, "payback": 0.5, "share": 0.01}

SEED = 0
# Simple payback = cost / yearly net income runs to thousands of years when an option barely earns. Capped at the
# 25-year panel life used by step 08: "25" reads as "does not pay back within the life" (choice, see run_log.md).
PAYBACK_CAP = 25.0
HGB = dict(max_iter=400, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=10, l2_regularization=0.1,
           random_state=SEED)   # ASSUMPTION: hand-picked settings, not tuned


def load(n_variants: int | None = None, include_excluded: bool = False) -> pd.DataFrame:
    """Real runs + variants. n_variants: the first n of the variants in a fixed shuffled order (seed SEED), so the
    learning curve's smaller sets are nested inside the bigger ones. Rows of the buildings in
    excluded_buildings.json (real runs and variants built on them) are dropped unless include_excluded."""
    real = pd.read_csv(OUT / "real_runs.csv")
    var = pd.read_csv(OUT / "variants.csv", low_memory=False)
    if not include_excluded:
        skip = excluded_ids()
        real = real[~real["base_building"].isin(skip)]
        var = var[~var["base_building"].isin(skip)]
    var = var.sample(frac=1.0, random_state=SEED)
    if n_variants is not None:
        var = var.head(n_variants)
    d = pd.concat([real, var], ignore_index=True, sort=False)
    d["yearly_kwh"] = d["kwp"] * d["kwh_per_kwp"]
    d[OPTION] = option_label(d)
    for c in ("payback_a", "payback_b"):     # 25 = does not pay back within the panels' life (see PAYBACK_CAP)
        d[c] = d[c].clip(upper=PAYBACK_CAP)
    for c in ["guests_office", "guests_shop", "guests_school", "guests_home", "guests_other", "guest_demand_kwh"]:
        d[c] = d[c].fillna(0)
    shapes = OUT / "roof_shapes.csv"
    if shapes.exists():      # the base roof's shape (missing for a building not in roof_shapes.csv: NaN, HGB copes)
        s = pd.read_csv(shapes).set_index("building")[SHAPE]
        d = d.drop(columns=[c for c in SHAPE if c in d.columns]).join(s, on="base_building")
    return d


def option_label(d: pd.DataFrame) -> pd.Series:
    """The option to learn: B if its NPV beats A's, else A (no guests = no B = A). Option C is dropped: real runs
    never pick it, and in the variants it only came from reusing the base building's battery result. On the real
    runs this label equals the pipeline's own recommendation in all 702 rows."""
    return pd.Series(np.where(d["npv_b"].notna() & (d["npv_b"] > d["npv_a"]), "B", "A"), index=d.index)


def X(d: pd.DataFrame) -> pd.DataFrame:
    x = d[FEATURES].copy()
    for c in CATEGORICAL:
        x[c] = pd.Categorical(x[c], categories=CATEGORIES[c])
    return x


def to_scale(d, target, y):
    how = TARGETS[target]
    if how == "per_yearly_kwh":
        return y / d["yearly_kwh"]
    if how == "per_kwp":
        return y / d["kwp"]
    return y


def from_scale(d, target, z):
    how = TARGETS[target]
    if how == "per_yearly_kwh":
        return z * d["yearly_kwh"]
    if how == "per_kwp":
        return z * d["kwp"]
    return z


def floor_for(d, target):
    if TARGETS[target] == "per_yearly_kwh":
        return FLOORS["per_yearly_kwh"](d)
    if target.startswith("npv"):
        return FLOORS["npv"]
    if target.startswith("payback"):
        return FLOORS["payback"]
    return FLOORS["share"]


def regressor():
    return HistGradientBoostingRegressor(categorical_features="from_dtype", **HGB)


def classifier():
    return HistGradientBoostingClassifier(categorical_features="from_dtype", **HGB)


def fit_predict(train: pd.DataFrame, test: pd.DataFrame, targets=None) -> pd.DataFrame:
    """Fit every model (or only `targets`, plus the option) on train and predict test (original units)."""
    out = pd.DataFrame(index=test.index)
    for t in targets or TARGETS:
        tr = train[train[t].notna()]
        m = regressor().fit(X(tr), to_scale(tr, t, tr[t]))
        out[t] = from_scale(test, t, m.predict(X(test)))
        if t.startswith("payback"):
            out[t] = out[t].clip(lower=0, upper=PAYBACK_CAP)
    tr = train[train[OPTION].notna()]
    out[OPTION] = classifier().fit(X(tr), tr[OPTION]).predict(X(test))
    return out


def scores(d: pd.DataFrame, pred: pd.DataFrame) -> dict:
    res = {}
    for t in TARGETS:
        if t not in pred:
            continue
        m = d[t].notna() & pred[t].notna()
        if not m.any():
            continue
        err = (pred.loc[m, t] - d.loc[m, t]).abs()
        tol = np.maximum(0.10 * d.loc[m, t].abs(), floor_for(d.loc[m], t))
        res[t] = {"mae": round(float(err.mean()), 4), "within_10pct": round(float((err <= tol).mean()), 4),
                  "median_abs_error": round(float(err.median()), 4), "n": int(m.sum())}
    m = d[OPTION].notna()
    res[OPTION] = {"accuracy": round(float((pred.loc[m, OPTION] == d.loc[m, OPTION]).mean()), 4), "n": int(m.sum()),
                   "labels": {str(k): int(v) for k, v in d.loc[m, OPTION].value_counts().items()}}
    return res


def group_kfold(d: pd.DataFrame, n_splits: int = 5):
    """GroupKFold by base_building: no building (real or its variants) in both train and test."""
    pred = pd.DataFrame(index=d.index, columns=list(TARGETS) + [OPTION], dtype=object)
    for tr, te in GroupKFold(n_splits=n_splits).split(d, groups=d["base_building"]):
        p = fit_predict(d.iloc[tr], d.iloc[te])
        pred.loc[p.index, p.columns] = p
    for t in TARGETS:
        pred[t] = pred[t].astype(float)
    return pred


def leave_one_building_out(d: pd.DataFrame, targets=None):
    """For each real building: train on every other building's real runs and variants, test on its real runs.
    Its own variants are left out of training too (they carry its PV profile)."""
    targets = list(targets or TARGETS)
    real = d[d["source"] == "real"]
    pred = pd.DataFrame(index=real.index, columns=targets + [OPTION], dtype=object)
    for b in sorted(real["base_building"].unique()):
        train = d[d["base_building"] != b]
        test = real[real["base_building"] == b]
        p = fit_predict(train, test, targets)
        pred.loc[p.index, p.columns] = p
    for t in targets:
        pred[t] = pred[t].astype(float)
    return real, pred


def error_bands(d: pd.DataFrame, pred: pd.DataFrame) -> dict:
    """80th percentile of the absolute error on each model's size-free scale, for predict's +/- (the final run
    passes the leave-one-building-out errors on the real runs)."""
    bands = {}
    for t in TARGETS:
        m = d[t].notna() & pred[t].notna()
        z_err = (to_scale(d[m], t, pred.loc[m, t]) - to_scale(d[m], t, d.loc[m, t])).abs()
        bands[t] = {"scale": TARGETS[t], "p80_abs_error": float(np.quantile(z_err, 0.8))}
    return bands


def fit_final(d: pd.DataFrame, bands: dict):
    MODELS.mkdir(parents=True, exist_ok=True)
    for t in TARGETS:
        tr = d[d[t].notna()]
        joblib.dump(regressor().fit(X(tr), to_scale(tr, t, tr[t])), MODELS / f"{t}.joblib")
    tr = d[d[OPTION].notna()]
    clf = classifier().fit(X(tr), tr[OPTION])
    joblib.dump(clf, MODELS / f"{OPTION}.joblib")
    meta = {"features": FEATURES, "categorical": CATEGORICAL, "categories": CATEGORIES, "targets": TARGETS,
            "option_classes": [str(c) for c in clf.classes_], "error_bands": bands,
            "rows": {"real": int((d["source"] == "real").sum()), "variant": int((d["source"] == "variant").sum())}}
    (MODELS / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


# ---- charts, drawn with Pillow (matplotlib is optional in requirements.txt and not installed here) ----
# dataviz skill: at most 3 hues on a scatter, so hue = kind and marker = building; text in neutral inks.
SURFACE, INK, INK2, GRID = (255, 255, 255), (25, 25, 25), (102, 102, 102), (230, 230, 230)
KIND_COLOR = {"office": (37, 125, 224), "school": (244, 114, 48), "sports": (0, 184, 148)}
MARKERS = ["circle", "square", "up", "diamond", "down", "left", "right", "ring"]
S = 2   # drawing scale (pixels per point)


def _font(size):
    from step08_compare_investment.roi import _font as roi_font
    return roi_font(size * S)


def _ticks(lo, hi, n=5):
    span = hi - lo or 1.0
    raw = span / n
    mag = 10 ** np.floor(np.log10(raw))
    step = min((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), default=10 * mag)
    first = np.ceil(lo / step) * step
    return [round(v, 10) for v in np.arange(first, hi + step * 0.001, step)]


def _fmt(v):
    v = 0.0 if abs(v) < 1e-9 else float(v)      # no "-0"
    return f"{v:,.0f}" if abs(v) >= 10 or v == int(v) else f"{v:,.1f}"


def _marker(d, x, y, kind, fill, r=5 * S):
    ring = dict(outline=SURFACE, width=S)
    if kind == "circle":
        d.ellipse([x - r, y - r, x + r, y + r], fill=fill, **ring)
    elif kind == "ring":
        d.ellipse([x - r, y - r, x + r, y + r], outline=fill, width=2 * S)
    elif kind == "square":
        d.rectangle([x - r * 0.85, y - r * 0.85, x + r * 0.85, y + r * 0.85], fill=fill, **ring)
    else:
        pts = {"up": [(0, -1.2), (1.1, 0.8), (-1.1, 0.8)], "down": [(0, 1.2), (1.1, -0.8), (-1.1, -0.8)],
               "left": [(-1.2, 0), (0.8, -1.1), (0.8, 1.1)], "right": [(1.2, 0), (-0.8, -1.1), (-0.8, 1.1)],
               "diamond": [(0, -1.25), (1.0, 0), (0, 1.25), (-1.0, 0)]}[kind]
        d.polygon([(x + a * r, y + b * r) for a, b in pts], fill=fill, outline=SURFACE)


def _scatter_panel(d, box, xs, ys, styles, title):
    x0, y0, x1, y1 = box
    px0, py0, px1, py1 = x0 + 70 * S, y0 + 34 * S, x1 - 12 * S, y1 - 44 * S
    lo, hi = float(min(np.min(xs), np.min(ys))), float(max(np.max(xs), np.max(ys)))
    pad = 0.04 * (hi - lo or 1)
    lo, hi = lo - pad, hi + pad
    fx = lambda v: px0 + (v - lo) / (hi - lo) * (px1 - px0)
    fy = lambda v: py1 - (v - lo) / (hi - lo) * (py1 - py0)
    d.text((x0 + 4 * S, y0 + 4 * S), title, fill=INK, font=_font(13))
    f = _font(10)
    for t in _ticks(lo, hi):
        d.line([fx(t), py0, fx(t), py1], fill=GRID, width=1)
        d.line([px0, fy(t), px1, fy(t)], fill=GRID, width=1)
        d.text((fx(t), py1 + 6 * S), _fmt(t), fill=INK2, font=f, anchor="ma")
        d.text((px0 - 6 * S, fy(t)), _fmt(t), fill=INK2, font=f, anchor="rm")
    # dashed 1:1 line
    n = 60
    for k in range(0, n, 2):
        a, b = lo + (hi - lo) * k / n, lo + (hi - lo) * (k + 1) / n
        d.line([fx(a), fy(a), fx(b), fy(b)], fill=INK2, width=S)
    for x, y, (shape, colour) in zip(xs, ys, styles):
        _marker(d, fx(x), fy(y), shape, colour)
    d.text(((px0 + px1) / 2, y1 - 18 * S), "Pipeline", fill=INK2, font=f, anchor="mm")
    d.text((x0 + 4 * S, y0 + 20 * S), "AI estimate (up)", fill=INK2, font=f)


def chart_pred_vs_pipeline(real, pred, path):
    from PIL import Image, ImageDraw
    panels = [("surplus_kwh", "Surplus (MWh a year)", 1e-3), ("npv_b", "NPV option B (EUR thousand)", 1e-3),
              ("payback_b", "Payback option B (years)", 1.0)]
    style, by_kind = {}, {}
    for b in sorted(real["base_building"].unique()):
        k = real.loc[real["base_building"] == b, "kind"].iloc[0]
        by_kind.setdefault(k, []).append(b)
        style[b] = (MARKERS[(len(by_kind[k]) - 1) % len(MARKERS)], KIND_COLOR[k])
    W, H, PH = 1500 * S, 560 * S, 430 * S
    img = Image.new("RGB", (W, H), SURFACE)
    d = ImageDraw.Draw(img)
    d.text((12 * S, 10 * S), "AI estimate vs pipeline on the real runs, each building left out of training "
                             "(dashed line = equal)", fill=INK, font=_font(15))
    for i, (t, label, f) in enumerate(panels):
        m = real[t].notna() & pred[t].notna()
        _scatter_panel(d, (i * W // 3, 36 * S, (i + 1) * W // 3, 36 * S + PH),
                       (real.loc[m, t] * f).to_numpy(), (pred.loc[m, t] * f).to_numpy(),
                       [style[b] for b in real.loc[m, "base_building"]], label)
    # legend: one entry per building, grouped by kind
    lx, ly, f = 20 * S, 36 * S + PH + 16 * S, _font(11)
    for k in ("office", "school", "sports"):
        for b in by_kind.get(k, []):
            shape, colour = style[b]
            w = d.textlength(f"{b} ({k})", font=f) + 34 * S
            if lx + w > W - 10 * S:
                lx, ly = 20 * S, ly + 22 * S
            _marker(d, lx + 6 * S, ly + 7 * S, shape, colour)
            d.text((lx + 16 * S, ly), f"{b} ({k})", fill=INK, font=f)
            lx += w
    img.save(path)


def chart_importance(d, path, n_rows=1500):
    from PIL import Image, ImageDraw
    sample = d.sample(min(n_rows, len(d)), random_state=SEED)
    names = list(TARGETS) + [OPTION]
    result = {}
    W, PW, PH = 1500 * S, 500 * S, 300 * S
    img = Image.new("RGB", (W, 40 * S + 3 * PH), SURFACE)
    dr = ImageDraw.Draw(img)
    dr.text((12 * S, 10 * S), "Permutation importance: drop in score when one input is shuffled "
                              "(final models, 1,500 rows; R2 for numbers, accuracy for the option)",
            fill=INK, font=_font(15))
    f = _font(10)
    for n, t in enumerate(names):
        s = sample[sample[t].notna()]
        m = joblib.load(MODELS / f"{t}.joblib")
        if t == OPTION:
            pi = permutation_importance(m, X(s), s[t], n_repeats=5, random_state=SEED, scoring="accuracy")
        else:
            pi = permutation_importance(m, X(s), to_scale(s, t, s[t]), n_repeats=5, random_state=SEED, scoring="r2")
        imp = pd.Series(pi.importances_mean, index=FEATURES).sort_values(ascending=False)
        result[t] = {k: round(float(v), 4) for k, v in imp.items()}
        x0, y0 = (n % 3) * PW, 40 * S + (n // 3) * PH
        dr.text((x0 + 12 * S, y0 + 4 * S), t, fill=INK, font=_font(13))
        bx0, bx1 = x0 + 130 * S, x0 + PW - 70 * S
        top = max(float(imp.max()), 1e-9)
        row_h = (PH - 40 * S) / len(imp)
        for j, (feat, v) in enumerate(imp.items()):
            yc = y0 + 30 * S + (j + 0.5) * row_h
            dr.text((bx0 - 6 * S, yc), feat, fill=INK2, font=f, anchor="rm")
            w = max(v, 0) / top * (bx1 - bx0)
            if w > 0:
                dr.rounded_rectangle([bx0, yc - row_h * 0.3, bx0 + max(w, 2 * S), yc + row_h * 0.3],
                                     radius=2 * S, fill=KIND_COLOR["office"])
            dr.text((bx0 + w + 4 * S, yc), f"{v:.3f}", fill=INK2, font=f, anchor="lm")
    img.save(path)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--variants", type=int, help="use only the first N variants (learning-curve order)")
    ap.add_argument("--extra", action=argparse.BooleanOptionalAction, default=True,
                    help="add the three sharing inputs of surrogate/features.py")
    ap.add_argument("--shape", action=argparse.BooleanOptionalAction, default=False,
                    help="add the roof shape inputs of surrogate/roof_shape.py (roof_shapes.csv)")
    ap.add_argument("--include-excluded", action="store_true",
                    help="also train on the buildings in surrogate/excluded_buildings.json")
    ap.add_argument("--out", type=Path, help="write metrics, charts and models here instead of data/surrogate "
                                             "(the inputs are still read from data/surrogate)")
    args = ap.parse_args(argv)
    t0 = time.time()
    global MODELS
    out = args.out or OUT
    if args.out:
        out.mkdir(parents=True, exist_ok=True)
        MODELS = out / "models"
    set_features(args.extra, args.shape)
    d = load(args.variants, args.include_excluded)
    print(f"{len(d)} rows: {(d.source == 'real').sum()} real, {(d.source == 'variant').sum()} variants; "
          f"{d.base_building.nunique()} buildings")

    gk = group_kfold(d, args.folds)
    real, lobo = leave_one_building_out(d)
    bands = error_bands(real, lobo)
    metrics = {
        "rows": {"real": int((d.source == "real").sum()), "variant": int((d.source == "variant").sum())},
        "features": FEATURES, "setting": {"variants": int((d.source == "variant").sum()), "extra_features": args.extra,
                                                "shape_features": args.shape},
        "error_bands_from": "leave-one-building-out errors on the real runs (80th percentile)",
        "within_10pct_rule": "|estimate - pipeline| <= max(10% of |pipeline|, floor); floors (ASSUMPTION): "
                             "1% of yearly PV kWh, EUR 1,000, 0.5 years, 0.01 share",
        "group_kfold": {"folds": args.folds, "all_rows": scores(d, gk),
                        "real_rows": scores(d[d.source == "real"], gk[d.source == "real"])},
        "leave_one_building_out": {"real_rows": scores(real, lobo),
                                   "per_building": {b: scores(real[real.base_building == b], lobo[real.base_building == b])
                                                    for b in sorted(real.base_building.unique())}},
        "error_bands": bands,
    }
    fit_final(d, bands)
    chart_pred_vs_pipeline(real, lobo, out / "pred_vs_pipeline.png")
    metrics["permutation_importance"] = chart_importance(d, out / "feature_importance.png")
    lobo.assign(run=real["run"], building=real["base_building"]).to_csv(out / "lobo_predictions.csv", index=False)
    metrics["seconds"] = round(time.time() - t0, 1)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    for name, block in (("GroupKFold (all rows)", metrics["group_kfold"]["all_rows"]),
                        ("GroupKFold (real rows)", metrics["group_kfold"]["real_rows"]),
                        ("Leave one building out (real rows)", metrics["leave_one_building_out"]["real_rows"])):
        print(name)
        for t, s in block.items():
            if t == OPTION:
                print(f"  {t:15s} accuracy {s['accuracy']:.1%} (n {s['n']})")
            else:
                print(f"  {t:15s} MAE {s['mae']:>12,.2f}  within 10% {s['within_10pct']:.1%} (n {s['n']})")
    print(f"-> {out} ({metrics['seconds']} s)")


if __name__ == "__main__":
    main()
