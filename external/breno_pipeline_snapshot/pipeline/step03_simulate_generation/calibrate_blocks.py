"""Grid search of the block-first rules on one roof, scored against an answer key (30 Nov 2026).

    python -m step03_simulate_generation.calibrate_blocks --lat 41.404361 --lon 2.2 --laz-dir data\\lidar --usable data\\roof\\cep9_yellow_good_usable.geojson --reference data\\roof\\cep9_real_blocks_reference.geojson --photo-count 130 --official-count 108 --real-kwh 73750 --real-blocks 4 --out data\\pv\\calibration\\cep9_round2

The layout never sees the reference: placement (step02_pv_capacity/blocks.py) gets only the LiDAR good zone, the
footprint, the tall LiDAR cells and the sunlight field. The reference is read here only to SCORE each set:
  IoU of the panels with the reference blocks, panels outside them (centre more than 0.3 m outside), panel count
  against the photo and official counts, kWh a year against the reported figure (estimated from the sunlight
  field; the chosen set is then computed exactly by shade_yield), the number of blocks, and per real block how
  many panels land on it (plus the panels on no real block).
Every set starts from options.NEAT_RULES and changes only the GRID keys. Writes <out>_grid.csv (best IoU first).

Round 1 (30 Nov 2026, 1,536 sets, data/pv/calibration/cep9_grid.csv) searched min area, depth, length, walkway,
access path, yield cut, pair gap and edge tolerance; GRID_ROUND1 keeps that list. Round 2 (GRID) retests the
minimum block area with the separate skylight walkway, after adding per-block shifts, tails and the
"2 panels or 4.5 m" length rule.
"""
import argparse
import csv
import dataclasses
import itertools
import json
import os
import time
from multiprocessing import Pool
from pathlib import Path

from shapely.geometry import shape
from shapely.ops import unary_union

GRID_ROUND1 = {
    "min_area_m2": [20.7, 25.8, 31.0, 41.3], "min_depth_m": [0.0, 4.5], "min_length_m": [4.5, 6.5, 11.0],
    "walkway_m": [0.6, 1.0], "access_path_m": [0.0, 1.0], "min_share": [0.70, 0.75, 0.80, 0.85],
    "pair_gap": [0.25, 0.40], "edge_tolerance": [0.0, 0.25],
}
GRID = {   # round 2 (Breno, 30 Nov 2026)
    "min_area_m2": [16.0, 20.0, 24.0, 31.0],
    "skylight_walkway_m": [0.0, 0.3, 0.6],
}
LAYOUT_KEYS = ("pair_gap", "edge_tolerance")      # not block rules: passed to place_blocks
WORKERS = 8
_CTX = {}


def _set(ctx):
    _CTX.update(ctx)


def build_context(args):
    """Roof, usable area, tall cells, sunlight field and reference, built ONCE (the LiDAR tiles are large) and sent
    to the workers."""
    from step01_select_host.find_building import find_building
    from step02_pv_capacity import layout as lo
    from step02_pv_capacity.lidar_roof import read_roof_from_tiles
    from step03_simulate_generation import yield_field
    from step03_simulate_generation.horizon import surface_model
    from step03_simulate_generation.shade_yield import load_usable, panel_heights, tall_cells
    from step03_simulate_generation.weather import load_tmy
    rec, fp = find_building(None, args["lat"], args["lon"])
    lroof = read_roof_from_tiles(fp, args["laz_dir"], refcat=rec.refcat)
    usable = load_usable(args["usable"])
    az = lo.facing_azimuth(fp)
    field = yield_field.build(lroof, usable, surface_model(fp, args["laz_dir"]), load_tmy(args["weather"]), rec.lat,
                              rec.lon, lo.EW_TILT_DEG, [az, (az + 180) % 360], heights=lambda xy: panel_heights(lroof, xy))
    feats = json.loads(Path(args["reference"]).read_text())["features"]
    refs = [(f["properties"].get("name", str(k)), shape(f["geometry"])) for k, f in enumerate(feats)]
    return dict(fp=fp, usable=usable, field=field, refs=refs, ref=unary_union([g for _, g in refs]),
                tall=tall_cells(lroof), module=lo.get_module(args["panel"]), args=args)


def score(params):
    from step02_pv_capacity import blocks as bk
    from step02_pv_capacity import layout as lo
    from step03_simulate_generation.options import NEAT_RULES
    c = _CTX
    rules = dataclasses.replace(NEAT_RULES, **{k: v for k, v in params.items() if k not in LAYOUT_KEYS})
    pl = bk.place_blocks(c["usable"], c["fp"], c["module"], "ew", rules,
                         pair_gap=params.get("pair_gap", lo.EW_VALLEY_GAP_M),
                         edge_tolerance=params.get("edge_tolerance", lo.EDGE_TOLERANCE_M), values=c["field"],
                         tall_cells=c["tall"])
    lay = bk.to_layout(pl, c["module"])
    a = c["args"]
    per = {name: 0 for name, _ in c["refs"]}
    per["on no real block"] = 0
    if lay.count:
        P = unary_union(lay.panels)
        iou = P.intersection(c["ref"]).area / P.union(c["ref"]).area
        near = c["ref"].buffer(0.3)
        outside = sum(not near.contains(p.centroid) for p in lay.panels)
        for p in lay.panels:
            hit = [name for name, g in c["refs"] if g.buffer(0.3).contains(p.centroid)]
            per[hit[0] if hit else "on no real block"] += 1
        f = c["field"]
        kwh = 0.0
        for (x, y), az in zip(lay.centres(), lay.panel_azimuths()):
            k = min(f.kwh, key=lambda d: abs(((d - az) + 180) % 360 - 180))
            kwh += float(f.kwh[k][f.tree.query([x, y])[1]])
        kwh *= c["module"].wp / 1000
    else:
        iou, outside, kwh = 0.0, 0, 0.0
    return {**params, "panels": lay.count, "kwp": round(lay.kwp, 2), "blocks": lay.n_blocks, "iou": round(iou, 3),
            "outside": outside, "vs_photo": lay.count - a["photo_count"], "vs_official": lay.count - a["official_count"],
            "kwh_est": round(kwh), "kwh_vs_real": round(kwh / a["real_kwh"] - 1, 3) if a["real_kwh"] else None,
            "blocks_vs_real": lay.n_blocks - a["real_blocks"], "own_offset_blocks": pl.stats["own_offset_blocks"],
            "tail_units": pl.stats["tail_units"], "per_real_block": json.dumps(per, ensure_ascii=False)}


def main():
    ap = argparse.ArgumentParser(description="Grid search of the block-first rules, scored against a reference")
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--laz-dir", required=True)
    ap.add_argument("--usable", required=True)
    ap.add_argument("--reference", required=True, help="answer key: GeoJSON of the real panel blocks (scoring only)")
    ap.add_argument("--panel", default="cep9_540")
    ap.add_argument("--weather", default="data/weather/barcelona_tmy.json")
    ap.add_argument("--photo-count", type=int, default=0)
    ap.add_argument("--official-count", type=int, default=0)
    ap.add_argument("--real-kwh", type=float, default=0)
    ap.add_argument("--real-blocks", type=int, default=0)
    ap.add_argument("--limit", type=int, help="only the first N sets (to time a run)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    args = {k: getattr(a, k) for k in ("lat", "lon", "laz_dir", "usable", "reference", "panel", "weather",
                                         "photo_count", "official_count", "real_kwh", "real_blocks")}
    sets = [dict(zip(GRID, v)) for v in itertools.product(*GRID.values())][:a.limit]
    t = time.time()
    ctx = build_context(args)
    with Pool(min(WORKERS, os.cpu_count() or 1, len(sets)), initializer=_set, initargs=(ctx,)) as pool:
        rows = pool.map(score, sets, chunksize=1)
    rows.sort(key=lambda r: (-r["iou"], abs(r["vs_photo"])))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(f"{a.out}_grid.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} sets in {time.time() - t:.0f} s -> {a.out}_grid.csv")
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
