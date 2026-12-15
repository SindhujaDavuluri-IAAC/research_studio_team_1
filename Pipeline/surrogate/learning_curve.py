"""Does more data help? Retrain with 0 variants up to all of them (always plus every real run that train.py uses, so without
the buildings in excluded_buildings.json), with and without the three sharing inputs of surrogate/features.py, and
score each on the real runs with leave-one-building-out.

    py -m surrogate.learning_curve [--sizes 0,500,1000,2000,5000,10000,26500] [--chart-only]

Writes data/surrogate/learning_curve.csv, learning_curve.png, and one image per side for phones straight to
UI/data (ai_learning_curve_base.png, ai_learning_curve_sharing.png; --chart-only redraws them from the saved csv), and prints the setting to keep: the fewest variants
(and, at equal size, the smaller input set) whose overall score is within 1 point of the best overall score.
A restart reuses the sizes already scored, but only if they were scored on the same real runs and buildings.
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from surrogate import train as tr

SIZES = [0, 500, 1000, 2000, 5000, 10000, 26500]     # the last = all variants in variants.csv
SCORED = ["surplus_kwh", "npv_a", "npv_b", "payback_b"]     # % within 10%; plus option accuracy
TOLERANCE = 1.0     # ASSUMPTION: "within 1 point" of the best overall score, as asked; overall = mean of the 5 scores
CSV = tr.OUT / "learning_curve.csv"
PNG = tr.OUT / "learning_curve.png"
UI_DATA = tr.OUT.parents[2] / "UI" / "data"
PNG_BASE = UI_DATA / "ai_learning_curve_base.png"       # one side each, for phones: only the website uses them
PNG_SHARING = UI_DATA / "ai_learning_curve_sharing.png"


def run(sizes, extras=(False, True)) -> pd.DataFrame:
    rows = []
    base = tr.load(0)
    n_runs, n_buildings = len(base), base["base_building"].nunique()
    done = pd.read_csv(CSV) if CSV.exists() else pd.DataFrame()
    if {"real_runs", "real_buildings"} <= set(done.columns):      # scores from other training data are not reused
        done = done[(done.real_runs == n_runs) & (done.real_buildings == n_buildings)]
    else:
        done = pd.DataFrame(columns=["variants", "extra_features"])
    for extra in extras:
        for n in sizes:
            hit = done[(done.variants == n) & (done.extra_features == extra)]
            if len(hit):                       # restart: keep what is already scored
                rows.append(hit.iloc[0].to_dict())
                continue
            t0 = time.time()
            tr.set_features(extra)
            d = tr.load(n)
            real, pred = tr.leave_one_building_out(d, SCORED)
            sc = tr.scores(real, pred)
            row = {"variants": int((d.source == "variant").sum()), "extra_features": extra,
                   "real_runs": n_runs, "real_buildings": n_buildings,
                   **{f"{t}_within_10pct": round(100 * sc[t]["within_10pct"], 1) for t in SCORED},
                   "option_accuracy": round(100 * sc[tr.OPTION]["accuracy"], 1),
                   **{f"{t}_mae": round(sc[t]["mae"], 2) for t in SCORED},
                   "seconds": round(time.time() - t0, 1)}
            row["overall"] = round(float(np.mean([row[f"{t}_within_10pct"] for t in SCORED] + [row["option_accuracy"]])), 2)
            rows.append(row)
            print(json.dumps(row))
            pd.DataFrame(rows).to_csv(CSV, index=False)
    out = pd.DataFrame(rows)
    out.to_csv(CSV, index=False)
    return out


def best_setting(lc: pd.DataFrame) -> dict:
    top = lc["overall"].max()
    ok = lc[lc["overall"] >= top - TOLERANCE].sort_values(["variants", "extra_features"])
    r = ok.iloc[0]
    return {"variants": int(r.variants), "extra_features": bool(r.extra_features), "overall": float(r.overall),
            "best_overall": float(top)}


# ---- chart (Pillow, as train.py): x = variants on a log scale, y = % within 10% / accuracy, one line per target ----
LINES = [("surplus_kwh_within_10pct", "Surplus"), ("npv_a_within_10pct", "NPV A"), ("npv_b_within_10pct", "NPV B"),
         ("payback_b_within_10pct", "Payback B"), ("option_accuracy", "Option right")]
# dataviz reference palette, fixed order (blue, orange, green, purple, gold); identity also by direct end label
COLOURS = [(37, 125, 224), (244, 114, 48), (0, 184, 148), (125, 86, 214), (196, 150, 0)]


def panel(d, lc: pd.DataFrame, extra: bool, x0, y0, pw, H, k: float = 1.0, name: bool = True):
    """One side of the chart (base inputs only, or with the 3 sharing inputs), pw wide from (x0, y0) down to H.
    k: font scale (the single-panel images are shown on phones, so their text is bigger); name: write the side's name above it."""
    S = tr.S
    f = lambda size: tr._font(round(size * k))
    xs = sorted(lc.variants.unique())
    lx = lambda n: np.log10(n + 100)          # log scale; +100 so that 0 variants has a place on the axis
    lo, hi = 20.0, 100.0
    px0, py0, px1, py1 = x0 + 50 * k * S, y0 + 30 * k * S, x0 + pw - 110 * k * S, H - 50 * k * S
    fx = lambda n: px0 + (lx(n) - lx(xs[0])) / (lx(xs[-1]) - lx(xs[0])) * (px1 - px0)
    fy = lambda v: py1 - (v - lo) / (hi - lo) * (py1 - py0)
    if name:
        d.text((x0, y0), "With the 3 sharing inputs" if extra else "Base inputs only", fill=tr.INK, font=f(13))
    for v in range(20, 101, 20):
        d.line([px0, fy(v), px1, fy(v)], fill=tr.GRID, width=1)
        d.text((px0 - 6 * S, fy(v)), f"{v}%", fill=tr.INK2, font=f(10), anchor="rm")
    for n in xs:
        d.text((fx(n), py1 + 6 * S), f"{n:,}", fill=tr.INK2, font=f(10), anchor="ma")
    d.text(((px0 + px1) / 2, py1 + 24 * k * S), "simulated variants (log scale)", fill=tr.INK2, font=f(10), anchor="ma")
    sub = lc[lc.extra_features == extra].sort_values("variants")
    ends = []
    for (col, label), c in zip(LINES, COLOURS):
        pts = [(fx(n), fy(v)) for n, v in zip(sub.variants, sub[col])]
        d.line(pts, fill=c, width=2 * S, joint="curve")
        for x, y in pts:
            d.ellipse([x - 4 * S, y - 4 * S, x + 4 * S, y + 4 * S], fill=c, outline=tr.SURFACE, width=S)
        ends.append([pts[-1][1], label, c, sub[col].iloc[-1]])
    ends.sort()
    for m in range(1, len(ends)):                       # keep end labels apart
        ends[m][0] = max(ends[m][0], ends[m - 1][0] + 15 * k * S)
    for y, label, c, v in ends:
        d.ellipse([px1 + 8 * S, y - 4 * S, px1 + 16 * S, y + 4 * S], fill=c)
        d.text((px1 + 20 * S, y), f"{label} {v:.1f}%", fill=tr.INK, font=f(10), anchor="lm")


def chart(lc: pd.DataFrame):
    """learning_curve.png (both sides) and one image per side for narrow screens (PNG_BASE, PNG_SHARING)."""
    from PIL import Image, ImageDraw
    S, f = tr.S, tr._font
    trained = (f"Leave-one-building-out on {int(lc.real_runs.iloc[0]):,} real runs of {int(lc.real_buildings.iloc[0])} "
               "buildings")
    W, H = 1300 * S, 560 * S
    img = Image.new("RGB", (W, H), tr.SURFACE)
    d = ImageDraw.Draw(img)
    d.text((12 * S, 10 * S), f"Does more data help? {trained} (% within 10%; option: % right)", fill=tr.INK, font=f(15))
    pw = (W - 40 * S) // 2
    for i, extra in enumerate((False, True)):
        panel(d, lc, extra, 20 * S + i * pw, 44 * S, pw, H)
    img.save(PNG)
    k = 1.3
    for extra, path in ((False, PNG_BASE), (True, PNG_SHARING)):
        W = 660 * S
        img = Image.new("RGB", (W, H), tr.SURFACE)
        d = ImageDraw.Draw(img)
        d.text((12 * S, 10 * S), f"Does more data help? {'With the 3 sharing inputs' if extra else 'Base inputs only'}",
               fill=tr.INK, font=f(round(15 * k)))
        d.text((12 * S, 38 * S), f"{trained} (% within 10%; option: % right)", fill=tr.INK2, font=f(round(10 * k)))
        panel(d, lc, extra, 12 * S, 40 * S, W - 16 * S, H, k, name=False)
        img.save(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sizes", default=",".join(map(str, SIZES)))
    ap.add_argument("--chart-only", action="store_true", help="redraw the charts from learning_curve.csv, no training")
    a = ap.parse_args(argv)
    lc = pd.read_csv(CSV) if a.chart_only else run([int(x) for x in a.sizes.split(",")])
    chart(lc)
    best = best_setting(lc)
    print(lc.drop(columns=[c for c in lc if c.endswith("_mae")]).to_string(index=False))
    print("keep:", best)
    return lc, best


if __name__ == "__main__":
    main()
