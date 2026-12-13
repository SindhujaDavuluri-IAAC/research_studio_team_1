"""Rewrite only the roof section (steps 02-03) of UI/data/site_data.json.

Use it when steps 02-03 change but the later steps (04-08) have not been rerun yet, for
example the CEP9 run on both roofs. Everything else in site_data.json stays as it is, and
the page says which roof run the sections below still use.

    python -m step09_publish_report.update_roof --yield examples\\cep9_both\\cep9_yield.json ^
        --actual examples\\cep9_actual.json --below-note "..."
"""
import argparse
import json
from pathlib import Path

from .export_site_data import actual_variant, layout_variants


def _rings(geojson_path, to_utm=False, only_role=None, tol=0.2):
    """Outer rings ([[x, y], ...] in EPSG:25831, rounded to 0.1 m) of the polygons in a GeoJSON file."""
    import shapely
    from pyproj import Transformer
    from shapely.geometry import shape
    fc = json.loads(Path(geojson_path).read_text(encoding="utf-8"))
    tr = Transformer.from_crs("EPSG:4326", "EPSG:25831", always_xy=True).transform if to_utm else None
    out = []
    for f in fc["features"]:
        props = f.get("properties") or {}
        if only_role and props.get("role") != only_role:
            continue
        g = shape(f["geometry"])
        if tr:
            g = shapely.transform(g, lambda c: __import__("numpy").column_stack(tr(c[:, 0], c[:, 1])))
        for part in getattr(g.simplify(tol), "geoms", [g.simplify(tol)]):
            if part.area >= 1:
                out.append({"name": props.get("name", ""), "c": [[round(x, 1), round(y, 1)] for x, y in part.exterior.coords]})
    return out


def refresh_actual_blocks(actual_json, existing_geojson, roof="yellow", roof_name="Institut Quatre Cantons",
                          roof_json=None, checked_by=None, obstacles_geojson=None):
    """Rewrite the "blocks" of a real-system JSON (examples/cep9_actual.json) from a step 02 roof reading
    (<out>_existing_panels.geojson): one block per rectangle, all on this roof. Also updates "detected" from
    the roof reading's JSON when given, and "obstacles" (skylights etc.) from <out>_obstacles.geojson when
    given. -> the number of blocks written."""
    a = json.loads(Path(actual_json).read_text(encoding="utf-8"))
    fc = json.loads(Path(existing_geojson).read_text(encoding="utf-8"))
    from shapely.geometry import shape as _shape
    a["blocks"] = []
    # 12 Dec 2026: display names carry the building only, no roof colour; the "roof" field keeps the key
    for i, f in enumerate(fc["features"], 1):
        g = _shape(f["geometry"])
        parts = list(getattr(g, "geoms", [g]))       # a block with a separate extra pair is a MultiPolygon
        n = f["properties"].get("panels_estimate", f["properties"].get("panels"))
        for k, part in enumerate(parts):
            share = round(n * part.area / g.area) if n is not None else None
            a["blocks"].append({"name": f"{roof_name} rectangle {i}" + (f" part {k + 1}" if len(parts) > 1 else ""),
                                "group": f"{roof_name} rectangle {i}", "roof": roof,
                                "corners": [list(c) for c in part.exterior.coords],
                                "panels_estimate": share, "angle_deg": f["properties"].get("angle_deg"),
                                **({"checked": f["properties"]["manual"]} if f["properties"].get("manual") else {})})
    if obstacles_geojson:
        ob = json.loads(Path(obstacles_geojson).read_text(encoding="utf-8"))["features"]
        a["obstacles"] = [{"name": f"{roof_name} {f['properties'].get('kind', 'obstacle')} {f['properties'].get('name', '')}".strip(),
                           "kind": f["properties"].get("kind", "obstacle"), "roof": roof,
                           "corners": f["geometry"]["coordinates"][0], "what": f["properties"].get("what"),
                           "source": f["properties"].get("source")} for f in ob]
    if roof_json:
        r = json.loads(Path(roof_json).read_text(encoding="utf-8"))["roof"]
        a.setdefault("detected", {})[roof] = {k: r.get(k) for k in ("existing_panels_m2", "existing_panels_estimate",
                                                                    "existing_panels_pixels_m2")}
    if checked_by:
        a["traced_by"] = checked_by
    Path(actual_json).write_text(json.dumps(a, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(a["blocks"])


def rule_change(runs, panel_wp=540, option="neat"):
    """The 'what changed in the layout rules' block for the website (30 Nov 2026 rule change).
    runs: list of (label, step 03 yield file); each row is that run's layout of panel_wp and option.
    The 'new' column comes from the code's current defaults, so it cannot drift from what the pipeline does;
    the 'old' column is the history (the values until 30 Nov 2026, commit 67b0f59)."""
    from step02_pv_capacity import layout as lo, lidar_roof as lr
    from step03_simulate_generation import options as op
    n = op.NEAT_RULES
    m = lambda x: f"{x:g} m"
    # old = the rules until 30 Nov 2026 morning (commit 67b0f59); new = the code's defaults now
    rules = [
        ["How panels are placed", "fill the usable area, then keep good panels that form rectangles",
         "find rectangles of whole East-West pairs on ONE shared grid, biggest first, then fill them"],
        ["Edge setback (from the roof edge)", "1 m", m(lr.EDGE_SETBACK_M) + " (optional, e.g. for a fire-access rule)"],
        ["Clearance around every obstacle", "0.5 m", m(lr.OBSTACLE_CLEARANCE_M) + " (optional)"],
        ["Neat: walkway around plant rooms / around skylights", "none / none",
         f"{n.walkway_m:g} m / {n.walkway_m if n.skylight_walkway_m is None else n.skylight_walkway_m:g} m (tuned on CEP9)"],
        ["A block's own grid shift", "never", "when it gains a full row or column (every 5 cm)"],
        ["A block's tail (whole pairs continuing one of its columns)", "none", f"up to {n.tail_rows} row"],
        ["East-West: gap inside a pair / after a pair", "0 / 0.4 m", f"{lo.EW_RIDGE_GAP_M:g} / {lo.EW_VALLEY_GAP_M:g} m"],
        ["East-West: gap between panels side by side", "0.05 m", m(lo.EW_SIDE_GAP_M)],
        ["A panel edge may cross the good-zone boundary by", "0", m(lo.EDGE_TOLERANCE_M) + " (half a LiDAR cell)"],
        ["Lone half-rows and single panels", "possible", "never (whole pairs only)"],
        ["Neat: smallest block", "12 m² of panels", f"{n.min_area_m2:g} m² of panels (tuned on CEP9)"],
        ["Neat: shortest block along the rows", "2 panels",
         f"{n.min_length_panels} panels or {n.min_length_m:g} m, whichever is shorter"],
        ["Client options", "fill the roof, neat blocks, best blocks", "fill the roof, neat blocks"],
        ["Neat: sunlight", "each panel at least 85% of the roof's best",
         f"block mean at least {n.min_share:.0%} of the roof's best"],
        ["Rectangles of panels already on the roof", "not used", "not used: layouts come from the LiDAR alone"],
    ]
    rows = []
    for label, path in runs:
        y = json.loads(Path(path).read_text(encoding="utf-8"))
        v = next(v for v in y["variants"] if v["panel_wp"] == panel_wp and v["option"] == option)
        rows.append({"label": label, "panels": v["panels"], "kwp": v["kwp"], "yearly_kwh": v["yearly_kwh"],
                     "kwh_per_kwp": v["kwh_per_kwp"], "usable_m2": y.get("usable_area_m2"),
                     "file": Path(path).as_posix()})
    return {"date": "30 Nov 2026", "rules": rules, "runs": rows, "panel_wp": panel_wp, "option": option}


def update_roof(yield_json, actual_json=None, below_note="", out="../UI/data/site_data.json", chosen="actual", label=None,
                footprints=None, usable=(), reserved=None, rule_runs=None, rule_note=""):
    ry = json.loads(Path(yield_json).read_text(encoding="utf-8"))
    data = json.loads(Path(out).read_text(encoding="utf-8"))
    variants = layout_variants(ry)
    if actual_json:
        variants.insert(0, actual_variant(json.loads(Path(actual_json).read_text(encoding="utf-8")), variants))
    yl = ry["yield"]
    data["roof"].update({
        "address": label or ry["building"]["query"], "refcat": ry["building"]["refcat"],
        "usable_m2": ry.get("usable_area_m2"), "roofs": ry.get("roofs"),
        "monthly_kwh": yl["monthly_kwh"], "tilt_deg": yl["tilt_deg"], "azimuth_deg": yl["azimuth_deg"],
        "mean_shade_loss": yl["mean_shade_loss"], "panels_left_out": yl["panels_left_out"],
        "panels": [{"x": p["x"], "y": p["y"], "kwh": p["kwh_year"]} for p in ry["panels"]],
        "variants": variants,
        "separate": bool(below_note), "below_note": below_note,
        "chosen": {"panel_wp": yl.get("panel_wp", 540), "option": chosen},
        # drawn under the panels so the layouts sit on their buildings
        "outlines": _rings(footprints, to_utm=True, only_role="host") if footprints else [],
        "usable_areas": [r for u in usable for r in _rings(u, tol=0.3)],
        "reserved_areas": _rings(reserved) if reserved else [],
    })
    if rule_runs:
        data["roof"]["rule_change"] = {**rule_change(rule_runs), "note": rule_note}
    Path(out).write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"roof section of {out}: " + "; ".join(f"{v['name']} {v['panel_wp']} W: {v['panels']} panels" for v in variants))


def main():
    ap = argparse.ArgumentParser(description="Rewrite only the roof section of the website data")
    ap.add_argument("--yield", dest="yield_json", required=True, help="step 03 yield file (one roof, or combine_roofs output)")
    ap.add_argument("--actual", help="JSON of the real system (e.g. examples\\cep9_actual.json); adds the Actual tab")
    ap.add_argument("--below-note", default="", help="sentence saying which roof run the sections below still use")
    ap.add_argument("--label", help="what the roof section calls the roof(s), e.g. 'CEP9, Escola Pere IV + Institut Quatre Cantons'")
    ap.add_argument("--footprints", help="step 01 case map (cases/<case>_map.geojson, WGS84): host roof outlines to draw")
    ap.add_argument("--usable", action="append", default=[], help="step 02 <out>_usable.geojson to draw as the usable roof; repeat per roof")
    ap.add_argument("--reserved", help="reserved-areas GeoJSON (EPSG:25831) given to step 02, drawn dashed")
    ap.add_argument("--refresh-blocks", help="step 02 <out>_existing_panels.geojson: first rewrite the --actual file's "
                                             "blocks from it (one per rectangle, all on --roof)")
    ap.add_argument("--roof", default="yellow", help="roof name for --refresh-blocks (default yellow)")
    ap.add_argument("--roof-json", help="step 02 <out>.json, to update the --actual file's 'detected' figures")
    ap.add_argument("--obstacles", help="step 02 <out>_obstacles.geojson (hand-checked skylights etc.), copied into the "
                                        "--actual file with --refresh-blocks")
    ap.add_argument("--rule-run", action="append", default=[],
                    help="LABEL=step 03 yield file, repeat: rows of the 'what changed in the layout rules' card (540 W neat)")
    ap.add_argument("--rule-note", default="", help="sentence under that card")
    ap.add_argument("--chosen", default="actual", help="tab shown first: actual, max, neat or best (with the main panel)")
    ap.add_argument("--out", default="../UI/data/site_data.json")
    a = ap.parse_args()
    if a.refresh_blocks:
        if not a.actual:
            ap.error("--refresh-blocks needs --actual")
        n = refresh_actual_blocks(a.actual, a.refresh_blocks, a.roof, roof_json=a.roof_json, obstacles_geojson=a.obstacles)
        print(f"{a.actual}: {n} blocks from {a.refresh_blocks}")
    runs = [tuple(r.split("=", 1)) for r in a.rule_run]
    if any(len(r) != 2 for r in runs):
        ap.error("--rule-run must look like LABEL=data\\pv\\run_yield.json")
    update_roof(a.yield_json, a.actual, a.below_note, a.out, chosen=a.chosen, label=a.label,
                footprints=a.footprints, usable=a.usable, reserved=a.reserved, rule_runs=runs, rule_note=a.rule_note)


if __name__ == "__main__":
    main()
