"""Pipeline step 2: read the roof with LiDAR. Address in, usable m2 + obstacle map out.

    python -m step02_pv_capacity.read_roof "Carrer de Jordi Girona 29, Barcelona" --laz-dir data/lidar --out nexus2

Rules only, no AI: LiDAR for the roof surfaces and obstacles, the orthophoto + LiDAR
for panels already on the roof (existing_panels.py). V1 also had an AI photo model
(U-Net) here; it was left out of V2 because the midterm reviewers said this step does
not need AI. It is still in the V1 repository if we want it back.

Two usable areas are reported:
- "empty": as if the existing panels were not there (default; used to validate our
  layout against the real panels on the CEP9 school);
- "new only": room for new panels beside the existing ones.
--roof-state picks which one goes into <out>_usable.geojson for step 03.

Writes <out>.json (numbers), <out>_usable.geojson (usable area, EPSG:25831),
<out>_existing_panels.geojson (panel blocks found on the photo),
<out>_preview.png (photo with the reading on top), <out>_photo.png (the plain
roof photo) and <out>_height.png (LiDAR height above the main roof level).
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage
from shapely.geometry import mapping

from step01_select_host.find_building import find_building, load_footprint

from . import existing_panels, ortho, roof_source
from .grid import upsample
from .layout import get_module
from . import lidar_roof
from .lidar_roof import read_roof_from_tiles, usable_mask

MIN_LIDAR_COVERAGE = 0.9  # share of roof cells with LiDAR points
FACTOR = 5                # 0.5 m LiDAR cell = 5 x 5 photo pixels at 0.1 m
CLASSES = ["outside", "free_roof", "obstacle", "solar_panel"]
COLORS = [(0, 0, 0), (60, 180, 75), (230, 25, 75), (0, 130, 200)]
UNSURE = (255, 255, 255)


def height_above_roof(lroof):
    """LiDAR heights relative to the largest roof surface (metres)."""
    if lroof.summary["surfaces"]:
        base = lroof.summary["surfaces"][0]["height_m"]
    else:
        base = np.nanmedian(lroof.dsm) if np.isfinite(lroof.dsm).any() else 0.0
    return lroof.dsm - base


def lidar_classes(lroof):
    """Class number per 0.5 m cell from LiDAR (0 outside, 1 free roof, 2 obstacle)."""
    out = np.zeros(lroof.roof.shape, dtype=np.uint8)
    out[lroof.surface_id >= 0] = CLASSES.index("free_roof")
    out[lroof.obstacle] = CLASSES.index("obstacle")
    return out


def classes_to_colors(classes):
    out = np.zeros(classes.shape + (3,), dtype=np.uint8)
    for k, col in enumerate(COLORS):
        out[classes == k] = col
    return out


def lidar_only(lroof):
    s = lroof.summary
    coverage_ok = s["lidar_coverage"] >= MIN_LIDAR_COVERAGE
    summary = {
        "method": "lidar only",
        "usable_area_m2": s["usable_area_m2"],
        "free_area_m2": s["free_area_m2"],
        "obstacle_area_m2": s["obstacle_area_m2"],
        "existing_panels_m2": None,  # LiDAR can't tell panels from roof
        "confidence": "medium" if coverage_ok else "low",
        "lower_roof_m2": s.get("lower_roof_m2"),
        "excluded": s.get("excluded"),
    }
    return summary, lroof.usable, None, lroof.grid


USABLE_COLOR = (255, 230, 0)   # yellow outline: where panels fit
# height colours from 1 m below to 5 m above the main roof: blue, green, yellow, red
HEIGHT_STOPS = np.array([-1.0, 0.0, 1.0, 2.5, 5.0])
HEIGHT_COLORS = np.array([(40, 70, 160), (60, 180, 75), (180, 210, 60), (250, 200, 40), (215, 40, 40)])


def _edge(mask):
    return mask & ~ndimage.binary_erosion(mask)


PANEL_EDGE_COLOR = (0, 70, 170)   # dark blue outline: existing panel rectangles


def preview(rgb, classes, roof, usable, path, alpha=0.45, panels=None):
    """Photo + class colours on the roof, roof outline in white, usable area outlined in yellow,
    existing panel rectangles outlined in dark blue."""
    overlay = classes_to_colors(classes).astype(np.float32)
    base = rgb.astype(np.float32) if rgb is not None else np.full(overlay.shape, 128.0)
    out = base.copy()
    out[roof] = (1 - alpha) * base[roof] + alpha * overlay[roof]
    out[_edge(roof)] = 255
    out[_edge(usable)] = USABLE_COLOR
    if panels is not None and panels.any():
        edge = _edge(panels)
        out[edge | ndimage.binary_dilation(edge)] = PANEL_EDGE_COLOR
    Image.fromarray(out.clip(0, 255).astype(np.uint8)).save(path)


def height_image(height, roof, path):
    """LiDAR height above the main roof level as colours; outside the roof is grey."""
    out = np.full(height.shape + (3,), 200, dtype=np.float32)
    ok = roof & np.isfinite(height)
    h = np.clip(height[ok], HEIGHT_STOPS[0], HEIGHT_STOPS[-1])
    for ch in range(3):
        out[..., ch][ok] = np.interp(h, HEIGHT_STOPS, HEIGHT_COLORS[:, ch])
    out[_edge(roof)] = 0
    Image.fromarray(out.astype(np.uint8)).save(path)


def usable_with_panels(lroof, panels, roof_state, keep_out=None, reserved=None, edge_setback=None, clearance=None):
    """Usable cells when the existing panels are ignored ("empty") or kept ("existing").

    keep_out: look-alikes (e.g. solar water heaters) that stay on the roof either way;
    reserved: cells kept free on purpose (e.g. for a future extension), never usable.
    """
    zero = np.zeros_like(lroof.roof)
    lower = lroof.lower if lroof.lower is not None and not lroof.summary.get("lower_roofs_included") else zero
    keep_out = zero if keep_out is None else keep_out
    free = (lroof.surface_id >= 0) & ~lower & ~keep_out
    if roof_state == "empty":
        usable = usable_mask(lroof.roof, (free | panels) & ~lower & ~keep_out,
                             (lroof.obstacle & ~panels) | keep_out, lroof.grid.res, edge_setback, clearance)
    else:
        usable = usable_mask(lroof.roof, free & ~panels, lroof.obstacle | panels | keep_out, lroof.grid.res,
                             edge_setback, clearance)
    return usable if reserved is None else usable & ~reserved


def merge_existing(good_zone, rectangles):
    """The usable polygon = LiDAR good zone UNION the existing-panel rectangles (lists of corner [x, y]).
    Panels really installed there prove the space fits, even where the LiDAR reading (tilted panels look rough
    or raised) or the 0.5 m cells cut it short. Used when the roof is treated as empty."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    parts = [Polygon(c) for c in rectangles if c and len(c) >= 4]
    parts = [p for p in parts if p.is_valid and p.area > 0]
    if good_zone is not None and not good_zone.is_empty:
        parts.append(good_zone)
    return unary_union(parts) if parts else good_zone


def load_reserved(path, refcat, grid):
    """Cells inside the polygons of a reserved-areas GeoJSON (EPSG:25831) for this plot.
    A feature with a 'refcat' property only applies to that plot."""
    from shapely.geometry import shape
    fc = json.loads(Path(path).read_text(encoding="utf-8"))
    feats = [f for f in fc["features"]
             if ((f.get("properties") or {}).get("refcat") or refcat or "")[:14] == (refcat or "")[:14]]
    out = np.zeros((grid.height, grid.width), bool)
    for f in feats:
        out |= grid.mask(shape(f["geometry"]))
    return out, [(f.get("properties") or {}).get("reason", "") for f in feats]


def roof_reading(fp, laz_dir, refcat, edge_setback=None, clearance=None, name="this building"):
    """(reading, roof_source, missing sheets). LiDAR when the tiles in laz_dir cover the whole footprint;
    otherwise the flat footprint stand-in (roof_source.flat_roof), after printing one line and adding the missing
    tiles to data/lidar/missing_tiles.txt. Shared by step 02 (read_roof) and step 03 (shade_yield)."""
    tiles, missing = roof_source.lidar_status(fp, laz_dir)
    if not missing:
        lroof = read_roof_from_tiles(fp, laz_dir, refcat=refcat, edge_setback=edge_setback, clearance=clearance)
        lroof.summary["roof_source"] = roof_source.LIDAR
        return lroof, roof_source.LIDAR, []
    print(roof_source.missing_message(name, missing))
    roof_source.record_missing(missing, name)
    return roof_source.flat_roof(fp, edge_setback), roof_source.PVGIS_ONLY, missing


def read_roof(laz_dir, address=None, lat=None, lon=None, out="roof", roof_state="empty", panel_wp=540,
              reserved_path=None, edge_setback=None, clearance=None, merge_existing_panels=False, name=None,
              footprint=None, check_existing=True):
    """footprint: GeoJSON (EPSG:25831) replacing the Catastro footprint (one roof of a multi-roof site).
    check_existing=False: no existing-panel detection on the photo (team rule 3 Dec 2026: every building except
    CEP9 is treated as empty, so its panels are neither looked for nor shown)."""
    record, fp = find_building(address, lat, lon)
    if footprint:
        fp = load_footprint(footprint)
    lroof, source, missing = roof_reading(fp, laz_dir, record.refcat, edge_setback, clearance, name or out)
    if source == roof_source.PVGIS_ONLY and edge_setback is None:
        edge_setback = roof_source.PVGIS_ONLY_SETBACK_M
    fine = lroof.grid.finer(FACTOR)

    rgb, photo_error = None, None
    try:
        rgb = ortho.get_ortho(fine)
    except Exception as e:  # the LiDAR reading still works without the photo
        photo_error = str(e)[:200]

    summary, usable, _, grid = lidar_only(lroof)
    classes = upsample(lidar_classes(lroof), FACTOR)

    panels_fine = None
    if rgb is not None and check_existing:
        not_panels = existing_panels.load_not_panels(record.refcat)
        module = get_module(panel_wp)
        found = existing_panels.detect(rgb, lroof, FACTOR, not_panels,
                                       roof_angle_deg=existing_panels.roof_edge_angle(fp), module=module,
                                       manual=existing_panels.load_manual(record.refcat))
        panels_fine, panels, look_alikes = found["rect_fine"], found["rect_coarse"], found["look_alikes"]
        summary.update(existing_panels.summary(found, module))
        summary["roof_angle_deg"] = found["roof_angle_deg"]
        summary["not_panels"] = sorted({w for *_, w in not_panels}) if look_alikes.any() else []
        reserved = None
        if reserved_path:
            reserved, reasons = load_reserved(reserved_path, record.refcat, grid)
            summary["reserved_m2"] = round(float((reserved & lroof.roof).sum() * grid.cell_area), 1)
            summary["reserved_reason"] = "; ".join(sorted(set(r for r in reasons if r)))
        empty = usable_with_panels(lroof, panels, "empty", look_alikes, reserved, edge_setback, clearance)
        new_only = usable_with_panels(lroof, panels, "existing", look_alikes, reserved, edge_setback, clearance)
        summary["usable_empty_roof_m2"] = round(float(empty.sum() * grid.cell_area), 1)
        summary["usable_new_only_m2"] = round(float(new_only.sum() * grid.cell_area), 1)
        usable = empty if roof_state == "empty" else new_only
        summary["usable_area_m2"] = round(float(usable.sum() * grid.cell_area), 1)
        summary["roof_state"] = roof_state
        summary["method"] = ("lidar + photo (existing panels)" if source == roof_source.LIDAR else
                             "footprint + photo (existing panels found on the photo only, no LiDAR check)")
        classes[panels_fine] = CLASSES.index("solar_panel")

    summary["roof_source"] = source
    summary["existing_pv_checked"] = panels_fine is not None
    if not check_existing:
        summary["roof_state"] = "empty"
        summary["existing_pv_note"] = "not checked: study assumption, the roof is treated as empty (ASSUMPTION)"
    if source == roof_source.PVGIS_ONLY:
        summary["lidar_missing_tiles"] = [roof_source.TILE_NAME.format(sheet=s) for s in missing]
        summary["obstacles_known"] = False
        summary["note"] = roof_source.NOTE
        if panels_fine is None:
            summary["existing_pv_note"] = "existing panels not checked"
    summary["edge_setback_m"] = lidar_roof.EDGE_SETBACK_M if edge_setback is None else edge_setback
    summary["obstacle_clearance_m"] = lidar_roof.OBSTACLE_CLEARANCE_M if clearance is None else clearance
    # the good zone, from the LiDAR cells' EDGES (cells_to_polygon), with no extra erosion
    poly = grid.cells_to_polygon(usable)
    # OFF by default (30 Nov 2026): the layout is built from the LiDAR good zone and the general rules alone
    if merge_existing_panels and roof_state == "empty" and panels_fine is not None:
        # real installed panels prove their rectangles are usable: merged with the good zone (30 Nov 2026)
        poly = merge_existing(poly, [r["corners"] for r in summary.get("existing_panel_rectangles", [])])
        summary["usable_lidar_only_m2"] = summary["usable_area_m2"]
        summary["usable_area_m2"] = round(poly.area, 1) if poly is not None else 0.0
    result = {
        "building": {"refcat": record.refcat, "address": record.catastro_address,
                     "query": record.query, "year_built": record.year_built,
                     "dwellings": record.dwellings},
        "roof_source": source,
        "roof": summary,
        "lidar": lroof.summary,
        "photo_error": photo_error,
    }
    Path(f"{out}.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    fc = {"type": "FeatureCollection",
          "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::25831"}},
          "features": [] if poly is None else [{"type": "Feature", "geometry": mapping(poly),
                                               "properties": {"usable_area_m2": summary["usable_area_m2"]}}]}
    Path(f"{out}_usable.geojson").write_text(json.dumps(fc), encoding="utf-8")
    if panels_fine is not None:
        crs = {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::25831"}}
        # one feature per rectangle: what step 03, the usable area and the website use
        rfc = {"type": "FeatureCollection", "crs": crs, "features": [
            {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [r["corners"]]},
             "properties": {k: v for k, v in r.items() if k != "corners"}}
            for r in summary["existing_panel_rectangles"]]}
        Path(f"{out}_existing_panels.geojson").write_text(json.dumps(rfc), encoding="utf-8")
        # rectangles the check dropped (not_panels.csv, too small, or rough), with the reason, for checking by eye
        dfc = {"type": "FeatureCollection", "crs": crs, "features": [
            {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [r["corners"]]},
             "properties": {k: v for k, v in r.items() if k != "corners"}}
            for r in summary.get("existing_panel_rectangles_dropped", [])]}
        Path(f"{out}_existing_panels_dropped.geojson").write_text(json.dumps(dfc), encoding="utf-8")
        # hand-checked obstacles (skylights etc., manual_rectangles.geojson): never panels, kept free in every layout
        ofc = {"type": "FeatureCollection", "crs": crs, "features": [
            {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [o["corners"]]},
             "properties": {k: v for k, v in o.items() if k != "corners"}}
            for o in summary.get("manual_obstacles", [])]}
        Path(f"{out}_obstacles.geojson").write_text(json.dumps(ofc), encoding="utf-8")
        # the raw pixels, for debugging the detector
        ppoly = grid.finer(FACTOR).cells_to_polygon(found["pixels"])
        pfc = {"type": "FeatureCollection", "crs": crs,
               "features": [] if ppoly is None else [{"type": "Feature", "geometry": mapping(ppoly.simplify(0.1)),
                                                     "properties": {"pixels_m2": summary["existing_panels_pixels_m2"]}}]}
        Path(f"{out}_existing_panels_pixels.geojson").write_text(json.dumps(pfc), encoding="utf-8")
    roof_fine = upsample(lroof.roof, FACTOR)
    preview(rgb, classes, roof_fine, upsample(usable, FACTOR), f"{out}_preview.png", panels=panels_fine)
    if rgb is not None:
        Image.fromarray(rgb).save(f"{out}_photo.png")
    height_image(upsample(height_above_roof(lroof), FACTOR), roof_fine, f"{out}_height.png")
    return result


def main():
    ap = argparse.ArgumentParser(description="Pipeline step 2: read the roof (LiDAR)")
    ap.add_argument("address", nargs="?")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--laz-dir", default="data/lidar",
                    help="folder with ICGC/CNIG LAZ tiles (default data/lidar). If no tile covers the whole building, "
                         "the roof is read from the Catastro footprint and PVGIS only (roof_source pvgis_only)")
    ap.add_argument("--name", help="building name for messages and data/lidar/missing_tiles.txt (default: --out)")
    ap.add_argument("--out", default="roof", help="output name, without extension")
    ap.add_argument("--roof-state", choices=["empty", "existing"], default="empty",
                    help="empty (default): ignore panels already on the roof; existing: keep them, usable = room for new ones")
    ap.add_argument("--panel-wp", type=int, default=540,
                    help="panel (watts) whose catalogue size counts the existing panels: 540 (default, cep9_540) or 420")
    ap.add_argument("--reserved", help="GeoJSON (EPSG:25831) of roof areas kept free on purpose, e.g. for a future extension; "
                    "never usable. Optional 'refcat' and 'reason' properties per feature")
    ap.add_argument("--edge-setback", type=float, default=None,
                    help="metres kept free along the roof edge (default 0: panels anywhere in the LiDAR good zone). "
                         "A real project may need one for fire access (CTE DB-SI / local rules), e.g. 1")
    ap.add_argument("--merge-existing-panels", action="store_true",
                    help="add the detected existing-panel rectangles to the usable area (off by default: layouts and their "
                         "scores use the LiDAR good zone alone)")
    ap.add_argument("--obstacle-clearance", type=float, default=None,
                    help="metres kept free around LiDAR obstacles (default 0), e.g. 0.5")
    ap.add_argument("--footprint", help="GeoJSON (EPSG:25831) of one roof, replacing the Catastro footprint "
                                        "(sites with several roofs on one Catastro building)")
    ap.add_argument("--no-existing-check", action="store_true",
                    help="skip the existing-panel detection (the roof is treated as empty; every building but CEP9)")
    args = ap.parse_args()
    if not args.address and (args.lat is None or args.lon is None):
        ap.error("give an address, or both --lat and --lon")
    result = read_roof(args.laz_dir, args.address, args.lat, args.lon, args.out, args.roof_state, args.panel_wp,
                       args.reserved, args.edge_setback, args.obstacle_clearance, args.merge_existing_panels,
                       args.name, args.footprint, not args.no_existing_check)
    roof = {k: v for k, v in result["roof"].items() if k not in ("existing_panel_blocks", "existing_panel_rectangles")}
    print(json.dumps({"building": result["building"], "roof": roof, "photo_error": result["photo_error"]}, indent=2, default=str))


if __name__ == "__main__":
    main()
