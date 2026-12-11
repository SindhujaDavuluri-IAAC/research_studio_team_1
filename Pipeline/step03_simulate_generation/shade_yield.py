"""Pipeline steps 3 and 4: lay out panels, then shade and yield. Address in, hourly kWh out.

    python -m step03_simulate_generation.shade_yield "Carrer de Roger de Llúria 56, Barcelona" --laz-dir data\\lidar --out lluria56
    python -m step03_simulate_generation.shade_yield "..." --laz-dir data\\lidar --usable lluria56_usable.geojson --out lluria56

Without --usable it reads the roof with step 2's LiDAR rules. With --usable it
uses a step 2 result you already have (for example one read with the AI model).

Writes <out>_yield.json (totals, monthly kWh, every panel), <out>_hourly.csv
(8760 hours of AC kWh for the whole roof, for step 5 and energy sharing),
<out>_panels.geojson (panel outlines, EPSG:25831) and <out>_panels.png. Without
--usable it also writes <out>_usable.geojson (the usable roof it found).
The hourly CSV is what step 04 (host table) reads.

Panels: by default every panel that fits (team decision: fill the roof). To try a smaller
system after seeing the money in step 08, run again with --max-panels N; the N panels that
produce most are kept.

Layout options (see options.py): every run also works out three layouts, "max" (fill the
roof) and "neat" (neat blocks of good panels; "best" was removed on 30 Nov 2026),
for each panel wattage in --compare-wp (default 420 and 540 W). They are listed under
"variants" in <out>_yield.json, each with its own <out>_hourly_<W>_<option>.csv, and drawn
side by side in <out>_options.png. --panel-wp and --layout choose which one the main
outputs (<out>_hourly.csv, <out>_panels.*) and the later steps use.

Panel axis (10 Dec 2026): each group of panels lines up with the Catastro building part it sits on, not with the
whole outline (layout.roof_groups). The parts are kept in <out>_parts.geojson, so a later run does not ask Catastro
for them again; the "parts" list in <out>_yield.json has each group's axis and panels.

Facing (11 Dec 2026): each group is tried both ways, its panels turned 90 deg, and keeps the way that makes more energy
in the 540 W neat layout (choose_facings). Every layout and panel type then uses that way. The "parts" list has both
results.
"""
import argparse
import csv
import dataclasses
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

from step01_select_host.find_building import find_building, load_footprint
from step02_pv_capacity.lidar_roof import read_roof_from_tiles
from step02_pv_capacity import roof_source as rs
from step02_pv_capacity.read_roof import lidar_only, roof_reading
from step02_pv_capacity.layout import (CATALOGUE, DEFAULT_MODULE, EDGE_TOLERANCE_M, MODULES, SOUTH_TILTS_DEG, Layout,
                                       Module, PART_MERGE_DEG, best_south_tilt, clip_parts, facing_candidates,
                                       get_module, join_layouts, lay_out_oriented, roof_groups, whole_roof)

from .energy import yield_for_layout
from .horizon import FixedHorizon, horizons, surface_model
from .options import ONE_DEEP_MIN_PANELS, OPTIONS, all_options, make_block_options, make_options
from .weather import DEFAULT_PATH, load_tmy

MOUNT_HEIGHT_M = 0.4   # panel centre above the roof surface
MAX_SHADE_LOSS = 0.4   # drop panels that lose more than this share of their sun to shade
# which way each roof group faces (choose_facings, 11 Dec 2026)
FACING_WP = 540        # the layout the two directions are compared on is the website's main one, 540 W neat blocks.
FACING_OPTION = "neat"  # ASSUMPTION: one direction per group for every layout, so switching layouts never turns panels
FACING_TIE = 0.01      # two directions within 1% of each other's yearly kWh are a tie. ASSUMPTION: the model's noise


def panel_heights(lroof, centres):
    """Roof surface height under each panel centre, plus the mounting height."""
    row, col = lroof.grid.rowcol(centres[:, 0], centres[:, 1])
    row = row.clip(0, lroof.grid.height - 1)
    col = col.clip(0, lroof.grid.width - 1)
    z = lroof.dsm[row, col]
    fallback = np.nanmedian(lroof.dsm) if np.isfinite(lroof.dsm).any() else 0.0
    return np.where(np.isfinite(z), z, fallback) + MOUNT_HEIGHT_M


def existing_rectangles(usable_path, existing_path=None):
    """Rectangles of panels already on the roof (step 02 <out>_existing_panels.geojson), as polygons, to seed the
    East-West layout. existing_path None = the file next to usable_path, used only when that step 02 run treated
    the roof as empty (roof_state "empty"; otherwise the real panels stay and are not usable). [] if none."""
    if existing_path is None and usable_path:
        stem = str(usable_path).replace("_usable.geojson", "")
        step2 = Path(f"{stem}.json")
        if not step2.exists() or json.loads(step2.read_text(encoding="utf-8"))["roof"].get("roof_state") != "empty":
            return []
        existing_path = f"{stem}_existing_panels.geojson"
    if not existing_path or not Path(existing_path).exists():
        return []
    fc = json.loads(Path(existing_path).read_text(encoding="utf-8"))
    return [shape(f["geometry"]) for f in fc.get("features", [])]


def load_usable(path):
    fc = json.loads(Path(path).read_text(encoding="utf-8"))
    geoms = [shape(f["geometry"]) for f in fc.get("features", [])]
    return unary_union(geoms) if geoms else None


def to_utm(poly):
    """A Catastro polygon in EPSG:25831, like the footprint. The WFS is asked for EPSG:25831; degrees (EPSG:4326, in
    either axis order) are reprojected in case it ever answers in them."""
    if max(abs(v) for v in poly.bounds) > 360:
        return poly
    import shapely
    from pyproj import Transformer
    tr = Transformer.from_crs("EPSG:4326", "EPSG:25831", always_xy=True).transform
    lat_first = poly.bounds[0] > poly.bounds[1]      # Spain: latitude 27-44, longitude -19 to 5
    return shapely.transform(poly, lambda c: np.column_stack(tr(*(c.T[::-1] if lat_first else c.T))))


def roof_parts(refcat, fp, out):
    """The Catastro building parts of the plot, cut to the roof's footprint (polygons, EPSG:25831). Kept in
    <out>_parts.geojson and read from there the next time. [] if Catastro has none or does not answer."""
    path = Path(f"{out}_parts.geojson")
    if path.exists():
        feats = json.loads(path.read_text(encoding="utf-8")).get("features", [])
        if feats and all(x["properties"].get("refcat") == refcat for x in feats):
            return clip_parts([shape(x["geometry"]) for x in feats], fp)
    from step01_select_host import catastro
    try:
        found = [p for p in catastro.buildings_for_refcat(refcat)[1] if p["footprint"] is not None]
    except Exception as e:        # no network, no such plot, a reply that does not parse: one axis, and say so
        print(f"Catastro building parts: {type(e).__name__}: {str(e)[:120]}")
        found = []
    pieces = [(p, g) for p in found for g in clip_parts([to_utm(p["footprint"])], fp)]
    if not pieces:
        print(f"WARNING: no Catastro parts for {refcat}, one panel axis for the whole roof")
        return []
    fc = {"type": "FeatureCollection",
          "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::25831"}},
          "features": [{"type": "Feature", "geometry": mapping(g),
                        "properties": {"refcat": refcat, "id": p["id"], "floors_above_ground": p["floors_above_ground"],
                                       "area_m2": round(g.area, 1)}} for p, g in pieces]}
    path.write_text(json.dumps(fc), encoding="utf-8")
    return [g for _, g in pieces]


def parts_summary(groups, layout, facings=None):
    """The yield json's "parts": each roof group's axis, facing direction, area and panels in the main layout.
    facings: choose_facings' second result, added to each group's entry."""
    of = layout.group_of if layout.group_of is not None else [0] * layout.count
    return [{"group": k + 1, "axis_deg": round(g.axis_deg, 1), "facing_az_deg": round(g.azimuth_deg, 1),
             "area_m2": round(g.area_m2, 1), "panels": sum(x == k for x in of), **(facings[k] if facings else {})}
            for k, g in enumerate(groups)]


def choose_facings(groups, kind, measure):
    """Which way each roof group faces: the one of its two directions (layout.facing_candidates) that makes more energy.
    Before 11 Dec 2026 it was the one closest to south, so on Poblenou's grid, 45 deg off north, a 1 deg change in a
    wall turned the panels 90 deg. The direction hardly changes a pair's energy; it changes how many panels fit.
    groups: layout.roof_groups, largest first. kind: "ew" or "south".
    measure(groups) -> [(panels, yearly kWh) of every group], the groups facing as given.
    Within FACING_TIE the panels run the same way as the largest group's, so the roof looks consistent. If neither
    direction is clearly nearer to that (the parts stand at about 45 deg to each other), nothing changes.
    Returns (groups, [{"facing_tested", "facing_chosen", "reason"} of every group])."""
    gap = lambda a, b, turn: abs((a - b + turn / 2) % turn - turn / 2)
    options = []
    for g in groups:
        pair = sorted(facing_candidates(g.axis_deg, kind), key=lambda a: gap(a, g.azimuth_deg, 360))
        options.append((g.azimuth_deg, pair[1]))          # the direction the group has now, and the other one
    turned = [[dataclasses.replace(g, azimuth_deg=o[n]) for g, o in zip(groups, options)] for n in (0, 1)]
    results = [measure(gs) for gs in turned]
    out, facings = [], []
    for k in range(len(groups)):
        kwh = [float(results[n][k][1]) for n in (0, 1)]
        pick, reason = 0, "tie: kept"
        if abs(kwh[0] - kwh[1]) > FACING_TIE * max(kwh):
            pick, reason = int(kwh[1] > kwh[0]), "more kWh"
        elif out:
            off = [gap(a, out[0].azimuth_deg, 180) for a in options[k]]     # rows 180 deg apart run the same way
            # a tie here too when both are about 45 deg off the largest group's rows (PART_MERGE_DEG: not visible)
            if abs(off[0] - off[1]) > 2 * PART_MERGE_DEG:
                pick, reason = int(off[1] < off[0]), "tie: matches largest group"
        out.append(turned[pick][k])
        facings.append({"facing_tested": [{"az": round(options[k][n], 1), "panels": int(results[n][k][0]),
                                           "kwh": round(kwh[n])} for n in (0, 1)],
                        "facing_chosen": round(options[k][pick], 1), "reason": reason})
    return out, facings


def roof_summary(lroof, usable, usable_path):
    """Step 2 numbers for the map: from the step 2 run that made --usable (it may have used
    the AI model), otherwise from the LiDAR reading done here."""
    if usable_path:
        step2_json = Path(str(usable_path).replace("_usable.geojson", ".json"))
        if step2_json.exists() and step2_json != Path(usable_path):
            return json.loads(step2_json.read_text(encoding="utf-8"))["roof"]
        return {**lidar_only(lroof)[0], "method": "usable area given",
                "usable_area_m2": round(usable.area, 1) if usable is not None else 0.0}
    return lidar_only(lroof)[0]


def usable_geojson(usable):
    return {"type": "FeatureCollection",
            "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::25831"}},
            "features": [] if usable is None or usable.is_empty else
            [{"type": "Feature", "geometry": mapping(usable),
              "properties": {"usable_area_m2": round(usable.area, 1)}}]}


def analyse(lroof, footprint, laz_dir, weather, lat, lon, usable=None, max_shade_loss=MAX_SHADE_LOSS,
            max_panels=None, module=DEFAULT_MODULE, surface=None, orient="building", ew=None,
            edge_tolerance=EDGE_TOLERANCE_M, seeds=None, groups=None):
    """Steps 3 + 4 for one roof and one panel model. Returns (kept layout, yearly kWh
    per kept panel, shade loss per kept panel, hourly kWh of the kept panels, dropped
    panels, hourly kWh of each kept panel as an (n_panels, n_hours) array).
    surface: (grid, dsm) from surface_model, to reuse it across panel models.
    ew: East-West layout settings for lay_out_ew (valley_gap, side_gap, ...).
    groups: layout.roof_groups, each laid out on its own axis (None = the whole roof on one)."""
    if usable is None:
        usable = lroof.grid.cells_to_polygon(lroof.usable)
    layout = lay_out_oriented(usable, footprint, orient, module=module, ew=ew, edge_tolerance=edge_tolerance,
                              seeds=seeds, groups=groups)
    if not layout.count:
        return layout, np.zeros(0), np.zeros(0), np.zeros(len(weather)), [], np.zeros((0, len(weather)))
    grid, dsm = surface if surface is not None else surface_model(footprint, laz_dir)
    centres = layout.centres()
    horizon = horizons(grid, dsm, centres[:, 0], centres[:, 1], panel_heights(lroof, centres))
    kwh, loss, hourly, keep, per_panel = yield_for_layout(layout, horizon, weather, lat, lon,
                                                          max_shade_loss, max_panels, per_panel=True)
    dropped = [p for p, k in zip(layout.panels, keep) if not k]
    return layout.subset(keep), kwh[keep], loss[keep], hourly, dropped, per_panel[keep]


def tall_cells(lroof):
    """Polygon of the roof's LiDAR cells at least blocks.LOW_OBSTACLE_M above the main roof level: plant rooms and
    stair housings (walkway_m); lower obstacle cells are skylights / low glass (skylight_walkway_m)."""
    from step02_pv_capacity.blocks import LOW_OBSTACLE_M
    from step02_pv_capacity.read_roof import height_above_roof
    h = height_above_roof(lroof)
    return lroof.grid.cells_to_polygon(lroof.roof & np.isfinite(h) & (h >= LOW_OBSTACLE_M))


def block_variants(lroof, fp, usable, weather, lat, lon, module, surface, orient, block_options, fields,
                   ew=None, edge_tolerance=EDGE_TOLERANCE_M, target_kwp=None, tilt_deg=None, groups=None):
    """Block-first placement (step02_pv_capacity/blocks.py) for every client option, for one panel model.
    orient 'eastwest' -> whole back-to-back pairs; anything else -> whole south rows (building axis, or due south
    with 'south'). fields: a dict cache of sunlight fields (yield_field), shared across panel models.
    tilt_deg: the South rows' tilt (default layout.TILT_DEG; the South option's search, 7 Dec 2026); East-West keeps
    EW_TILT_DEG whatever is given.
    groups: layout.roof_groups: each group is placed on its own axis, with the sunlight field of its own direction (None
    = the whole roof on facing_azimuth; due south has one direction for the whole roof).
    Returns [(option, layout, yearly kWh per panel, shade loss per panel, hourly kWh, funnel)]."""
    from step02_pv_capacity import blocks as bk
    from step02_pv_capacity.layout import EW_TILT_DEG, TILT_DEG
    from . import yield_field
    kind = "ew" if orient == "eastwest" else "south"
    tilt = EW_TILT_DEG if kind == "ew" else (TILT_DEG if tilt_deg is None else float(tilt_deg))
    groups = whole_roof(fp, 180.0) if orient == "south" else (groups or whole_roof(fp))

    def field(az):
        key = (kind, tilt, round(az, 2))
        if key not in fields:
            azs = [az, (az + 180.0) % 360] if kind == "ew" else [az]
            fields[key] = yield_field.build(lroof, usable, surface, weather, lat, lon, tilt, azs,
                                            heights=lambda xy: panel_heights(lroof, xy))
        return fields[key]
    ew = ew or {}
    out = []
    for o in block_options:
        pls = bk.place_groups(usable, fp, module, groups, kind, o["rules"], tilt, field, target_kwp,
                              ew.get("valley_gap", bk.lo.EW_VALLEY_GAP_M), ew.get("side_gap"),
                              edge_tolerance=edge_tolerance, tall_cells=fields.setdefault("tall", tall_cells(lroof)))
        lay = join_layouts([bk.to_layout(pl, module, tilt) for pl in pls])
        if lay.count:
            c = lay.centres()
            hz = horizons(*surface, c[:, 0], c[:, 1], panel_heights(lroof, c))
            kwh, loss, hourly, _, _ = yield_for_layout(lay, hz, weather, lat, lon, None, None, per_panel=True)
        else:
            kwh, loss, hourly = np.zeros(0), np.zeros(0), np.zeros(len(weather))
        st = {k: sum(pl.stats[k] for pl in pls) for k in ("candidates", "weak", "loose")}
        funnel = {"fit": st["candidates"], "shaded_out": 0, "after_shade": st["candidates"], "weak": st["weak"],
                  "loose": st["loose"], "kept": lay.count}
        out.append((o, lay, kwh, loss, hourly, funnel))
    return out


def variants_for(layout, kwh, per_panel, weather, one_deep_min=None, options=None):
    """The three layout options (options.py) for one analysed layout.
    Returns a list of (option dict, keep mask, number of blocks, hourly kWh, weak mask).
    The block areas are judged with this panel model's size, so a 540 W panel needs fewer panels."""
    cells = layout.cells if layout.cells is not None else [(0, i) for i in range(layout.count)]
    chosen = all_options(cells, kwh, layout.module.long_m * layout.module.short_m, one_deep_min,
                         layout.azimuths, options, pairs=layout.kind == "ew")
    out = []
    for o in (options or OPTIONS):
        keep, n_blocks, weak = chosen[o["id"]]
        hourly = per_panel[keep].sum(axis=0) if keep.any() else np.zeros(len(weather))
        out.append((o, keep, n_blocks, hourly, weak))
    return out


def left_out(layout, keep, weak):
    """Panels the option does not keep, with the reason: 'weak' (below its cut-off) or 'loose'
    (good, but not inside a big enough block). For the website to draw them."""
    return [{"c": corners(p), "why": "weak" if w else "loose"}
            for p, k, w in zip(layout.panels, keep, weak) if not k]


def corners(p):
    return [[round(x, 2), round(y, 2)] for x, y in list(p.exterior.coords)[:4]]


def summarise(layout, kwh, loss, hourly, weather):
    months = weather.times.astype("datetime64[M]").astype(int) % 12
    total = float(kwh.sum())
    return {
        "panels": layout.count,
        "kwp": round(layout.kwp, 2),
        "tilt_deg": layout.tilt_deg,
        "azimuth_deg": round(layout.azimuth_deg, 1),
        "layout_kind": layout.kind,
        "azimuths_deg": sorted({round(float(a), 1) for a in layout.panel_azimuths()}) if layout.count else [],
        "yearly_kwh": round(total),
        "kwh_per_kwp": round(total / layout.kwp) if layout.count else None,
        "mean_shade_loss": round(float(loss.mean()), 3) if layout.count else None,
        "monthly_kwh": [round(float(hourly[months == m].sum())) for m in range(12)],
        "peak_hour_kw": round(float(hourly.max()), 2),
    }


def panels_png(footprint, usable, layout, kwh, path, dropped=(), px_per_m=10, scale=None):
    minx, miny, maxx, maxy = footprint.buffer(2).bounds
    w, h = int((maxx - minx) * px_per_m), int((maxy - miny) * px_per_m)
    img = Image.new("RGB", (w, h), (235, 232, 226))
    d = ImageDraw.Draw(img)
    T = lambda xy: [((x - minx) * px_per_m, (maxy - y) * px_per_m) for x, y in xy]
    for g in getattr(usable, "geoms", [usable]) if usable is not None else []:
        d.polygon(T(g.exterior.coords), fill=(255, 240, 150))
        for hole in g.interiors:
            d.polygon(T(hole.coords), fill=(235, 232, 226))
    for g in getattr(footprint, "geoms", [footprint]):
        d.polygon(T(g.exterior.coords), outline=(60, 60, 60))
    for p in dropped:
        d.polygon(T(p.exterior.coords), fill=(200, 200, 200), outline=(150, 150, 150))
    lo, hi = scale if scale else ((kwh.min(), kwh.max()) if len(kwh) else (0, 1))
    for p, k in zip(layout.panels, kwh):
        t = 0.0 if hi <= lo else (k - lo) / (hi - lo)   # dark blue = most shade, orange = best
        colour = tuple(int(a + (b - a) * t) for a, b in zip((40, 60, 120), (240, 140, 20)))
        d.polygon(T(p.exterior.coords), fill=colour, outline=(255, 255, 255))
    if len(kwh):
        d.rectangle([6, 6, 22, 18], fill=(40, 60, 120))
        d.text((28, 6), f"most shade ({lo:.0f} kWh/yr)", fill=(30, 30, 30))
        d.rectangle([6, 24, 22, 36], fill=(240, 140, 20))
        d.text((28, 24), f"least shade ({hi:.0f} kWh/yr)", fill=(30, 30, 30))
        d.rectangle([6, 42, 22, 54], fill=(255, 240, 150))
        d.text((28, 42), "usable roof (step 2)", fill=(30, 30, 30))
    if dropped:
        d.rectangle([6, 60, 22, 72], fill=(200, 200, 200))
        d.text((28, 60), f"left out: too much shade ({len(dropped)})", fill=(30, 30, 30))
    img.save(path, format="PNG")


def write_hourly(path, times, hourly):
    with open(path, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["time_utc", "kwh"])
        wr.writerows((str(t), round(float(v), 4)) for t, v in zip(times, hourly))


def options_png(fp, usable, items, path):
    """The three layouts of one panel model side by side, with their totals underneath."""
    pics = []
    every = np.concatenate([k for _, _, k, _ in items]) if items else np.zeros(0)
    scale = (every.min(), every.max()) if len(every) else None   # same colours in all three pictures
    for name, layout, kwh, text in items:
        buf = io.BytesIO()
        panels_png(fp, usable, layout, kwh, buf, scale=scale)
        pics.append((Image.open(buf).convert("RGB"), name, text))
    w = sum(p.width for p, _, _ in pics) + 20 * (len(pics) - 1)
    h = max(p.height for p, _, _ in pics) + 50
    img = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(img)
    x = 0
    for p, name, text in pics:
        img.paste(p, (x, 0))
        d.text((x + 6, p.height + 8), name, fill=(20, 20, 20))
        d.text((x + 6, p.height + 26), text, fill=(70, 70, 70))
        x += p.width + 20
    img.save(path)


def shade_yield(laz_dir, address=None, lat=None, lon=None, usable_path=None,
                weather_path=DEFAULT_PATH, out="roof", max_shade_loss=MAX_SHADE_LOSS, max_panels=None,
                panel_wp=420, layout_option="max", compare_wp=None, orient="building", panel_size=None, portrait=False,
                one_deep_min=None, neat_min_share=None, neat_min_area_m2=None, ew=None,
                edge_setback=None, obstacle_clearance=None, edge_tolerance=EDGE_TOLERANCE_M, existing_panels=None,
                placement="blocks", block_options=None, target_kwp=None, name=None, footprint=None, south_tilts=None):
    """Steps 3 + 4. panel_wp and layout_option pick the layout the main outputs use;
    compare_wp lists the panel wattages to work the three options out for (default: panel_wp only).
    panel_size = (length_m, width_m) replaces the catalogue size of the panel_wp module for this run
    (for example the size of the panel really installed); portrait=True puts the long side up the slope.
    neat_min_share / neat_min_area_m2 change the neat rule (options.make_options); ew = lay_out_ew settings;
    edge_setback / obstacle_clearance apply when the roof is read here (no usable_path).
    placement 'blocks' (default since 30 Nov 2026): block-first placement for every option (options.make_block_options,
    block_options overrides them); 'legacy': fill the zone, then keep the good panels (the earlier method).
    target_kwp: keep the sunniest blocks first and stop at this peak power (block placement; legacy uses max_panels).
    south_tilts (7 Dec 2026; 10-35 deg from 8 Dec 2026, layout.SOUTH_TILTS_DEG): the South option. Rows face one of the
    two building sides within 90 deg of south, the one with more energy (choose_facings, 11 Dec 2026; never
    true 180, never the --orient search), block placement at every tilt given; for each panel type the tilt whose
    "fill the roof" layout gives the most yearly kWh of its kept panels is kept (layout.best_south_tilt: ties within
    0.5% -> the lower tilt) and both options use it. Every variant gets orientation "south", tilt_deg and the
    tilt_table of every tilt tried."""
    options = make_options(neat_min_share, neat_min_area_m2)
    Path(out).parent.mkdir(parents=True, exist_ok=True)   # data\\pv does not exist on a fresh clone
    if south_tilts:
        if placement != "blocks":
            raise SystemExit("--south-tilts works with block placement only (--placement blocks)")
        orient = "building"     # South: rows square to the building (choose_facings picks the side)
    if layout_option not in {o["id"] for o in OPTIONS}:
        raise SystemExit(f"unknown layout {layout_option}; choose from {[o['id'] for o in OPTIONS]}")
    modules = dict(MODULES)
    if panel_size or portrait:
        base = modules.get(int(panel_wp))
        if base is None and not panel_size:
            get_module(panel_wp)   # --portrait alone needs a catalogue size: stops with a clear message
        long_m, short_m = panel_size if panel_size else (base.long_m, base.short_m)
        if portrait:
            long_m, short_m = short_m, long_m   # long side up the slope
        modules[int(panel_wp)] = Module(int(panel_wp), long_m, short_m,
                                        f"{int(panel_wp)} W, {max(long_m, short_m):.2f} x {min(long_m, short_m):.2f} m"
                                        f"{', portrait' if portrait else ''} (custom size)")
    elif int(panel_wp) not in modules:
        get_module(panel_wp)   # stops with a clear message
    module = modules[int(panel_wp)]
    wps = sorted({module.wp, *[modules[int(w)].wp for w in (compare_wp or []) if int(w) in modules]})
    record, fp = find_building(address, lat, lon)
    if footprint:   # one roof of a multi-roof site (GeoJSON, EPSG:25831)
        fp = load_footprint(footprint)
    # one panel axis per building part; due south and the orientation search give the whole roof one direction
    groups = (whole_roof(fp, 180.0) if orient == "south" else whole_roof(fp) if orient == "search" and placement != "blocks"
              else roof_groups(roof_parts(record.refcat, fp, out), fp))
    # LiDAR when the tiles cover the whole footprint, otherwise the Catastro footprint + PVGIS only (roof_source.py)
    lroof, source, missing = roof_reading(fp, laz_dir, record.refcat, edge_setback, obstacle_clearance, name or out)
    step2_source = None
    if usable_path:
        step2 = Path(str(usable_path).replace("_usable.geojson", ".json"))
        if step2.exists():
            step2_source = json.loads(step2.read_text(encoding="utf-8")).get("roof_source")
    if step2_source == rs.PVGIS_ONLY and source == rs.LIDAR:
        print("warning: --usable comes from a PVGIS-only step 02 run, but a LiDAR tile is there now: rerun step 02 "
              "for the LiDAR roof. This run keeps roof_source pvgis_only.")
        source = rs.PVGIS_ONLY
    if not Path(weather_path).exists():
        raise SystemExit(f"No weather file at {weather_path}. Run: python -m step03_simulate_generation.weather")
    weather = load_tmy(weather_path)
    usable = load_usable(usable_path) if usable_path else lroof.grid.cells_to_polygon(lroof.usable)
    # existing_panels: None = find them next to --usable; "" = do not use them
    # seeding from existing-panel rectangles is OFF unless a file is given (30 Nov 2026): placement uses the LiDAR
    # good zone and the general rules alone, so it can be scored fairly against a real plant
    seeds = existing_rectangles(usable_path, existing_panels) if existing_panels else []
    if source == rs.LIDAR and lroof.summary.get("roof_source") == rs.LIDAR:
        surface = surface_model(fp, laz_dir)
    else:   # no nearby buildings: PVGIS's terrain horizon for every panel
        surface = (FixedHorizon(rs.pvgis_horizon(record.lat, record.lon)), None)

    usable_fc = usable_geojson(usable)
    if usable_path:
        usable_file = str(usable_path)
    else:
        usable_file = f"{out}_usable.geojson"
        Path(usable_file).write_text(json.dumps(usable_fc), encoding="utf-8")

    variants, main, orient_table, tilt_by_wp = [], None, None, {}
    facings = None
    if placement == "blocks":
        from .options import block_rule_text
        # the shade limit (--max-shade) is judged per block in every option (block mean shade loss)
        bopts = [{**o, "rules": dataclasses.replace(o["rules"], max_shade=max_shade_loss)}
                 for o in (block_options or make_block_options())]
        bopts = [{**o, "rule": block_rule_text(o["rules"])} for o in bopts]
        block_options = bopts
        fields = {}
        if max_panels and target_kwp is None:
            target_kwp = max_panels * module.wp / 1000
        surf = surface if surface[0] is not None else surface_model(fp, laz_dir)

        def run(wp, gs, tilt=None, opts=bopts, cap=target_kwp):
            return block_variants(lroof, fp, usable, weather, record.lat, record.lon, modules[wp], surf, orient, opts,
                                  fields, ew, edge_tolerance, cap, tilt, gs)
        searched = {}

        def south_search(wp, gs):
            """(best tilt, {tilt: block_variants}, tilt table) of the South option, worked out once per set of groups."""
            key = (wp, tuple(g.azimuth_deg for g in gs))
            if key not in searched:
                runs, table = {}, []
                for t in south_tilts:
                    runs[t] = run(wp, gs, t)
                    full = next((r for r in runs[t] if r[0]["id"] == "max"), runs[t][-1])   # fill the roof
                    table.append({"tilt_deg": t, "panels": full[1].count, "kwp": round(full[1].kwp, 2),
                                  "yearly_kwh": round(float(full[2].sum())) if full[1].count else 0})
                    print(f"  South {wp} W tilt {t:>2}: {table[-1]['panels']} panels, {table[-1]['yearly_kwh']:,} kWh/yr")
                searched[key] = best_south_tilt(table), runs, table
            return searched[key]

        # which way each group faces, judged on the 540 W neat layout (South: at the tilt found with the groups as they
        # are); every layout below uses it. Due south has one direction for the whole roof, so there is nothing to test.
        # --target-kwp caps the roof after placing it, so it plays no part here.
        if orient != "south":
            test_tilt = south_search(FACING_WP, groups)[0] if south_tilts else None
            neat = [o for o in bopts if o["id"] == FACING_OPTION] or bopts[-1:]

            def measure(gs):
                _, lay, kwh, _, _, _ = run(FACING_WP, gs, test_tilt, neat, None)[0]
                of = np.asarray(lay.group_of if lay.group_of is not None else [0] * lay.count, int)
                return [(int((of == k).sum()), float(kwh[of == k].sum())) for k in range(len(gs))]
            groups, facings = choose_facings(groups, "ew" if orient == "eastwest" else "south", measure)
        for wp in wps:
            mod = modules[wp]
            pics = []
            south = {}
            if south_tilts:
                best, runs, table = south_search(wp, groups)
                results = runs[best]
                south = {"orientation": "south", "tilt_table": table}
                tilt_by_wp[wp] = best
            else:
                results = run(wp, groups)
            for o, lay, kwh, loss, hourly, funnel in results:
                summary = summarise(lay, kwh, loss, hourly, weather)
                hourly_file = f"{out}_hourly_{wp}_{o['id']}.csv"
                write_hourly(hourly_file, weather.times, hourly)
                variants.append({
                    "panel_wp": wp, "panel": mod.label, "option": o["id"], "name": o["name"], "rule": o["rule"],
                    "blocks": lay.n_blocks, **summary, "hourly_file": hourly_file, "funnel": funnel, "left_out": [],
                    "block_rules": o["rules"].__dict__, "target_kwp": target_kwp, **south,
                    "panel_list": [{"x": round(p.centroid.x, 2), "y": round(p.centroid.y, 2),
                                    "kwh_year": round(float(k), 1), "corners": corners(p), "block": int(b),
                                    **({"az": round(float(a), 1)} if len(groups) > 1 else {})}
                                   for p, k, b, a in zip(lay.panels, kwh, lay.block_of, lay.panel_azimuths())]})
                pics.append((f"{o['name']} ({wp} W)", lay, kwh,
                             f"{lay.count} panels in {lay.n_blocks} blocks, {lay.kwp:.1f} kWp, {summary['yearly_kwh']:,} kWh/yr"))
                if wp == module.wp and o["id"] == layout_option:
                    main = (lay, kwh, loss, hourly, [])
            if wp == module.wp:
                options_png(fp, usable, pics, f"{out}_options.png")
    for wp in (wps if placement != "blocks" else []):
        mod = modules[wp]
        full, kwh, loss, _, dropped, per_panel = analyse(
            lroof, fp, laz_dir, weather, record.lat, record.lon, usable, max_shade_loss, max_panels,
            module=mod, surface=surface if surface[0] is not None else None, orient=orient, ew=ew,
            edge_tolerance=edge_tolerance, seeds=seeds, groups=groups)
        if full.orientation_table and wp == module.wp:
            orient_table = full.orientation_table
        pics = []
        fits = full.count + len(dropped)
        for o, keep, n_blocks, hourly, weak in variants_for(full, kwh, per_panel, weather, one_deep_min, options):
            lay = full.subset(keep)
            summary = summarise(lay, kwh[keep], loss[keep], hourly, weather)
            hourly_file = f"{out}_hourly_{wp}_{o['id']}.csv"
            write_hourly(hourly_file, weather.times, hourly)
            variants.append({
                "panel_wp": wp, "panel": mod.label, "option": o["id"], "name": o["name"], "rule": o["rule"],
                "blocks": n_blocks, **summary, "hourly_file": hourly_file,
                "funnel": {"fit": fits, "shaded_out": len(dropped), "after_shade": full.count,
                           "weak": int((weak & ~keep).sum()), "loose": int((~weak & ~keep).sum()),
                           "kept": int(keep.sum())},
                "left_out": left_out(full, keep, weak),
                "panel_list": [{"x": round(p.centroid.x, 2), "y": round(p.centroid.y, 2),
                                "kwh_year": round(float(k), 1), "corners": corners(p),
                                **({"az": round(float(a), 1)} if len(groups) > 1 else {})}
                               for p, k, a in zip(lay.panels, kwh[keep], lay.panel_azimuths())]})
            pics.append((f"{o['name']} ({wp} W)", lay, kwh[keep],
                         f"{lay.count} panels, {lay.kwp:.1f} kWp, {summary['yearly_kwh']:,} kWh/yr"))
            if wp == module.wp and o["id"] == layout_option:
                main = (lay, kwh[keep], loss[keep], hourly, dropped)
        if wp == module.wp:
            options_png(fp, usable, pics, f"{out}_options.png")

    layout, kwh, loss, hourly, dropped = main
    result = {
        "building": {"refcat": record.refcat, "address": record.catastro_address, "query": record.query},
        "roof_source": source,
        "roof_source_note": rs.NOTE if source == rs.PVGIS_ONLY else None,
        "shade_model": ("LiDAR surface within 150 m (buildings, trees, roof obstacles)" if source == rs.LIDAR else
                        "PVGIS terrain horizon only (printhorizon, as usehorizon=1): no nearby buildings or obstacles"),
        "lidar_missing_tiles": [rs.TILE_NAME.format(sheet=m) for m in missing],
        "yield": {**summarise(layout, kwh, loss, hourly, weather), "panels_left_out": len(dropped),
                  "max_shade_loss": max_shade_loss, "panel_wp": module.wp, "layout": layout_option},
        "usable_area_m2": round(usable.area, 1) if usable is not None else 0.0,
        "usable_file": usable_file,
        "roof": roof_summary(lroof, usable, usable_path),   # step 2 numbers
        "lidar": lroof.summary,
        "panels": [{"x": round(p.centroid.x, 2), "y": round(p.centroid.y, 2),
                    "kwh_year": round(float(k), 1), "shade_loss": round(float(s), 3)}
                   for p, k, s in zip(layout.panels, kwh, loss)],
        "variants": variants,
        # one panel axis per group of building parts (10 Dec 2026), facing the way that makes more energy (11 Dec)
        "parts": parts_summary(groups, layout, facings),
        "orientation": {"mode": orient, "azimuth_deg": round(layout.azimuth_deg, 1), "tried": orient_table,
                        "layout_kind": layout.kind, "one_deep_rows": one_deep_min, "ew": ew or {},
                        "edge_tolerance_m": edge_tolerance, "existing_panel_rectangles_seeded": len(seeds),
                        "placement": placement,
                        **({"south": True, "tilts_tried": list(south_tilts), "tilt_by_wp": tilt_by_wp} if south_tilts else {})},
        "rules": ({o["id"]: o["rules"].__dict__ for o in (block_options or make_block_options())}
                  if placement == "blocks" else
                  {"neat": next(o for o in options if o["id"] == "neat"), "max_shade_loss": max_shade_loss}),
    }
    Path(f"{out}_yield.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    write_hourly(f"{out}_hourly.csv", weather.times, hourly)
    fc = {"type": "FeatureCollection",
          "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::25831"}},
          "features": [{"type": "Feature", "geometry": mapping(p),
                        "properties": {"kwh_year": round(float(k), 1), "shade_loss": round(float(s), 3)}}
                       for p, k, s in zip(layout.panels, kwh, loss)]}
    Path(f"{out}_panels.geojson").write_text(json.dumps(fc), encoding="utf-8")
    panels_png(fp, usable, layout, kwh, f"{out}_panels.png", dropped)
    return result


def case_layout_defaults(case):
    """The 'layout' block of a step 01 case's first host roof ({} if none), e.g. {"orient": "eastwest"}.
    This is how one case gets a different default without special-casing it in the code."""
    from step01_select_host.cases import load_case
    roofs = load_case(case)["host"]["roofs"]
    return {k: v for k, v in (roofs[0].get("layout") or {}).items() if k in ("orient", "one_deep_rows")}


def block_options_from_args(args):
    """The fill / neat block rules with the command-line overrides (None = the defaults in options.py)."""
    from .options import NEAT_RULES
    over = {k: v for k, v in (("min_area_m2", args.neat_min_area), ("min_share", args.neat_min_share),
                              ("min_depth_m", args.neat_min_depth), ("min_length_m", args.neat_min_length),
                              ("walkway_m", args.walkway), ("access_path_m", args.access_path),
                              ("skylight_walkway_m", args.skylight_walkway), ("tail_rows", args.tail_rows),
                              ("max_shade", args.max_shade)) if v is not None}
    if not over:
        return None
    return make_block_options(dataclasses.replace(NEAT_RULES, **over))


def ew_settings(args):
    """lay_out_ew keyword arguments from the command line (only the ones given)."""
    ew = {}
    if args.ew_pair_gap is not None:
        ew["valley_gap"] = args.ew_pair_gap
    if args.ew_side_gap is not None:
        ew["side_gap"] = args.ew_side_gap
    return ew


def main():
    ap = argparse.ArgumentParser(description="Pipeline steps 3 and 4: panel layout, shade and yield")
    ap.add_argument("address", nargs="?")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--laz-dir", default="data/lidar",
                    help="folder with ICGC LAZ tiles (default data/lidar). If no tile covers the whole building, the roof "
                         "is the Catastro footprint and the shade PVGIS's terrain horizon only (roof_source pvgis_only)")
    ap.add_argument("--name", help="building name for messages and data/lidar/missing_tiles.txt (default: --out)")
    ap.add_argument("--usable", help="step 2 usable area (<name>_usable.geojson); leave out to read the roof with LiDAR")
    ap.add_argument("--weather", default=str(DEFAULT_PATH), help="PVGIS typical year (python -m step03_simulate_generation.weather)")
    ap.add_argument("--max-shade", type=float, default=MAX_SHADE_LOSS,
                    help="leave out panels losing more than this share of their sun (default 0.4; 1 keeps all)")
    ap.add_argument("--max-panels", type=int,
                    help="keep only this many panels, best first (default: every panel that fits)")
    ap.add_argument("--panel-wp", type=int, default=420,
                    help="panel watts for the main outputs: 420 (default, residential_420) or 540 W (cep9_540), "
                         "or any number with --panel-size")
    ap.add_argument("--panel", choices=sorted(CATALOGUE),
                    help="panel from the catalogue (step02_pv_capacity/panels.csv): residential_420 or cep9_540; "
                         "sets --panel-wp to that panel's watts")
    ap.add_argument("--panel-size", help="panel length x width in metres, e.g. 2.38x1.13 (replaces the catalogue size "
                                         "of --panel-wp for this run; use the size of the panel really installed)")
    ap.add_argument("--portrait", action="store_true",
                    help="long side of the panel up the slope instead of along the row")
    ap.add_argument("--layout", default="max", choices=[o["id"] for o in OPTIONS],
                    help="layout for the main outputs: max (fill the roof, default) or neat")
    ap.add_argument("--compare-wp", default="420,540",
                    help="panel wattages to work out all three layouts for (default 420,540)")
    ap.add_argument("--orient", choices=["building", "south", "search", "eastwest"],
                    help="panel row direction: building = along the building edge nearest south (default), "
                         "south = due south, search = try every 5 degrees around the building axis and keep "
                         "the best panels x sun, eastwest = East-West back-to-back pairs along the building, "
                         "10 deg, no gap for shade (the case file's 'layout' can set it, see --case)")
    ap.add_argument("--one-deep-rows", type=int,
                    help="legacy placement, neat blocks: also accept a single row of at least this many panels "
                         f"(e.g. {ONE_DEEP_MIN_PANELS}; ASSUMPTION; default off unless the case file sets it)")
    ap.add_argument("--neat-min-share", type=float,
                    help="neat blocks: a panel joins a block at this share of the roof's p90 yield (default 0.75)")
    ap.add_argument("--neat-min-area", type=float,
                    help="neat blocks: smallest block, m2 of panels (default 6)")
    ap.add_argument("--ew-pair-gap", type=float,
                    help="East-West: gap after every back-to-back pair, metres (default 0.40)")
    ap.add_argument("--ew-side-gap", type=float,
                    help="East-West: gap between panels side by side in a row, metres (default 0.02, clamp gap)")
    ap.add_argument("--south-tilts", type=int, nargs="*",
                    help="the South option (7 Dec 2026): rows facing one of the two building sides nearest south, every tilt "
                         f"given is tried and the one with the most yearly kWh kept (no value = {list(SOUTH_TILTS_DEG)})")
    ap.add_argument("--edge-tolerance", type=float, default=EDGE_TOLERANCE_M,
                    help=f"metres a panel edge may cross the usable boundary (default {EDGE_TOLERANCE_M}: half a "
                         "0.5 m LiDAR cell, ASSUMPTION)")
    ap.add_argument("--existing-panels",
                    help="legacy placement only: step 02 <out>_existing_panels.geojson, rectangles filled first with their "
                         "own grid. Off by default (layouts use the LiDAR good zone and the general rules alone)")
    ap.add_argument("--ignore-existing-panels", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--footprint", help="GeoJSON (EPSG:25831) of one roof, replacing the Catastro footprint")
    ap.add_argument("--placement", choices=["blocks", "legacy"], default="blocks",
                    help="blocks (default): find tidy rectangles of whole pairs/rows on one shared grid, then fill them; "
                         "legacy: fill the zone, then keep the good panels")
    ap.add_argument("--target-kwp", type=float,
                    help="keep the sunniest blocks first and stop at this peak power (e.g. 58.32), every option")
    ap.add_argument("--neat-min-depth", type=float, help="neat blocks: minimum depth across the rows, m")
    ap.add_argument("--neat-min-length", type=float, help="neat blocks: minimum length along the rows, m")
    ap.add_argument("--walkway", type=float, help="neat blocks: walkway kept around plant rooms and tall obstacles, m")
    ap.add_argument("--skylight-walkway", type=float,
                    help="neat blocks: walkway kept around skylights and other low obstacles (under 1 m), m")
    ap.add_argument("--tail-rows", type=int,
                    help="neat blocks: rows of whole pairs a block may add beyond each end of its columns (0 = none)")
    ap.add_argument("--access-path", type=float, help="neat blocks: access path kept around every block, m (0 = off)")
    ap.add_argument("--edge-setback", type=float,
                    help="without --usable: metres kept free along the roof edge (default 0; e.g. 1 for a fire-access rule)")
    ap.add_argument("--obstacle-clearance", type=float,
                    help="without --usable: metres kept free around LiDAR obstacles (default 0)")
    ap.add_argument("--case", help="step 01 case name (step01_select_host/cases/<case>.json): its host roof's "
                                   "'layout' block sets the defaults of --orient and --one-deep-rows")
    ap.add_argument("--out", default="roof", help="output name, without extension")
    args = ap.parse_args()
    if not args.address and (args.lat is None or args.lon is None):
        ap.error("give an address, or both --lat and --lon")
    if args.panel:
        args.panel_wp = CATALOGUE[args.panel].wp
    case_layout = case_layout_defaults(args.case) if args.case else {}
    if args.orient is None:
        args.orient = case_layout.get("orient", "building")
    if args.one_deep_rows is None:
        args.one_deep_rows = case_layout.get("one_deep_rows")
    if case_layout:
        print(f"case {args.case}: layout defaults {case_layout} -> orient {args.orient}, one-deep rows {args.one_deep_rows}")
    compare = [int(w) for w in args.compare_wp.split(",") if w.strip()]
    size = None
    if args.panel_size:
        try:
            size = tuple(float(x) for x in args.panel_size.lower().replace(",", ".").split("x"))
            assert len(size) == 2 and min(size) > 0.3
        except (ValueError, AssertionError):
            ap.error("--panel-size must look like 2.28x1.13 (metres)")
        compare = [w for w in compare if w == args.panel_wp] or [args.panel_wp]
    result = shade_yield(args.laz_dir, args.address, args.lat, args.lon, args.usable, args.weather, args.out,
                         args.max_shade, args.max_panels, args.panel_wp, args.layout, compare, args.orient, size, args.portrait,
                         args.one_deep_rows, args.neat_min_share, args.neat_min_area, ew_settings(args),
                         args.edge_setback, args.obstacle_clearance, args.edge_tolerance,
                         None if args.ignore_existing_panels else args.existing_panels, args.placement,
                         block_options_from_args(args), args.target_kwp, args.name, args.footprint,
                         None if args.south_tilts is None else (args.south_tilts or list(SOUTH_TILTS_DEG)))
    print(json.dumps({k: result.get(k) for k in ("building", "roof_source", "yield", "usable_area_m2")}, indent=2))
    print("\nLayout options (choose with --panel-wp and --layout):")
    for v in result["variants"]:
        print(f"  {v['panel_wp']} W  {v['option']:<5} {v['name']:<14} {v['panels']:>4} panels "
              f"{v['kwp']:>7.2f} kWp {v['yearly_kwh']:>8,} kWh/yr  {v['kwh_per_kwp'] or 0:>5} kWh/kWp")
    if result["orientation"]["tried"]:
        print("\nOrientations tried (best first): azimuth, offset from building axis, panels, score = panels x sun factor")
        for r in result["orientation"]["tried"][:8]:
            print(f"  {r['azimuth_deg']:>6}  {r['offset_from_building_deg']:>+4}  {r['panels']:>4}  {r['score']:>7}")
    print(f"Pictures: {args.out}_options.png")


if __name__ == "__main__":
    main()
