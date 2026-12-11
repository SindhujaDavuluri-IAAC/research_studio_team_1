"""Step 3: place tilted panel rows on the usable roof area.

Flat Barcelona roofs usually get low-tilt rows on a frame. Rows run along the
building edge whose outward direction is closest to south (in the Eixample's
45-degree grid that means south-east or south-west), because rows squared to
the building fill far more of the roof than rows turned to true south, and at
10 degrees of tilt the yield difference is only a few percent.

Rows are spaced so the row in front does not shade the next one when the sun
is at WINTER_NOON_ELEVATION_DEG. Several grid shifts are tried and the one
that fits the most panels is kept.
"""
import csv
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import box

TILT_DEG = 10.0
GAP_M = 0.05               # between panels in a row
WINTER_NOON_ELEVATION_DEG = 25.0  # Barcelona, 21 December at noon
SHIFT_STEP_M = 0.25
# East-West ("ew") rows: pairs of panels leaning against each other, one half facing the building's
# south-side direction and the other the opposite way, no gap for shade (27 Nov 2026).
EW_TILT_DEG = 10.0         # CEP9's real plant: East-West "Delta Wing" at 10 deg [CEP9, email from César Ochoa, 27 Nov 2026]
# Pattern (Breno, from the photo, 27 Nov 2026): pair, gap, pair, gap ... The two halves of a pair touch at the ridge;
# a maintenance gap follows EVERY pair, on one side only (the valley). Racking makers put the walkway there too:
# 150 mm [Schletter FixGrid East-West manual], 8 in = 0.20 m [Unirac RMDT manual].
EW_RIDGE_GAP_M = 0.0       # the halves lean against each other (back to back) [CEP9, 27 Nov 2026; photo]
EW_VALLEY_GAP_M = 0.40     # gap after every pair: measured on ICGC orthophoto / LiDAR, ~0.25 m per pixel, approximate.
                           # Real block 1 repeats every 2.63 m on the photo and 2.66 m in the LiDAR (27 Nov 2026);
                           # minus the pair's depth 2 x 1.134 m x cos 10 deg = 2.234 m -> 0.40 m (LiDAR 0.43 m).
                           # Check: 5 pairs in block 1's 12.79 m = 5 x 2.234 + 4 x 0.40 = 12.77 m.
                           # ASSUMPTION as a general default (30 Nov 2026): typical EW walkway; the racking manuals
                           # give less (0.15-0.20 m), so 0.40 m is on the safe side. Change with --ew-pair-gap.
EW_SIDE_GAP_M = 0.02       # between panels side by side in an EW row: the clamp gap. EcoFasten ClickFit guide adds 3/4 in
                           # (19 mm) per gap between modules; Unirac RM5 allows 1/4-1 in (6-25 mm). Change with --ew-side-gap.
EW_SHIFT_STEP_M = 0.05     # EW grid offsets tried every 5 cm along and across the rows (was 0.25 m, 30 Nov 2026)
LIDAR_CELL_M = 0.5         # the step 02 LiDAR grid (lidar_roof.GRID_RES)
EDGE_TOLERANCE_M = LIDAR_CELL_M / 2   # a panel edge may cross the good-zone boundary by this much. ASSUMPTION
                           # (30 Nov 2026): LiDAR resolution tolerance, half a cell. --edge-tolerance in step 03.
SEED_GAP_M = 0.40          # gap kept between panels on a real panel rectangle and the panels laid around it
                           # (= EW_VALLEY_GAP_M, the walkway). ASSUMPTION
# One panel axis per building part (10 Dec 2026): roof_groups below
PART_MERGE_DEG = 3.0       # touching parts whose axes differ by less than this are one group. ASSUMPTION: 3 deg is below
                           # what shows on the aerial photo (1 m of drift over 20 m is about 3 deg)
SMALL_PART_M2 = 30.0       # a smaller part takes its neighbour's axis. ASSUMPTION: smaller than one 540 W neat block
                           # of 6 panels plus its spacing
MIN_PIECE_M2 = 1.0         # pieces of a part smaller than this are dropped (Catastro drawing slivers)
PART_TOUCH_M = 0.1         # parts closer than this touch. ASSUMPTION: Catastro's own rounding of shared edges
AXIS_WINDOW_DEG = 2.0      # part_axis: edges within this of the winning 1 deg bin are averaged
GROUP_REACH_M = 1.0        # a group may also use the usable LiDAR cells that stick out of the Catastro outline by up to
                           # this much (0.5 m cells and the edge tolerance), as the whole roof always could
PANELS_CSV = Path(__file__).resolve().parent / "panels.csv"   # the panel catalogue: the only place panel sizes live
DEFAULT_KEY = "residential_420"


@dataclass(frozen=True)
class Module:
    """One panel model from panels.csv: peak watts and size (sources in panels.csv and Project Notes/references/SOURCES.md)."""
    wp: int
    long_m: float          # along the row
    short_m: float         # up the slope (landscape)
    label: str
    key: str = ""
    status: str = ""       # REAL (from the project documents) or ASSUMPTION

    @property
    def area_m2(self):
        return self.long_m * self.short_m


NAMES = {"residential_420": "residential", "cep9_540": "CEP9 real"}


def load_catalogue(path=PANELS_CSV):
    """{key: Module} from panels.csv (sizes in mm there, metres here)."""
    out = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            long_m, short_m = int(r["length_mm"]) / 1000, int(r["width_mm"]) / 1000
            wp = int(r["wp"])
            name = NAMES.get(r["key"], r["key"])
            out[r["key"]] = Module(wp, long_m, short_m, f"{wp} W {name}, {long_m:.2f} x {short_m:.2f} m",
                                   r["key"], r["status"])
    return out


CATALOGUE = load_catalogue()
# keyed by wattage (420, 540) and by catalogue key ("residential_420", "cep9_540")
MODULES = {**{m.wp: m for m in CATALOGUE.values()}, **CATALOGUE}
WATTAGES = sorted({m.wp for m in CATALOGUE.values()})
DEFAULT_MODULE = CATALOGUE[DEFAULT_KEY]
PANEL_WP = DEFAULT_MODULE.wp
PANEL_LONG_M = DEFAULT_MODULE.long_m
PANEL_SHORT_M = DEFAULT_MODULE.short_m


def get_module(wp_or_key):
    """The Module for a wattage (420, 540) or a catalogue key (residential_420, cep9_540)."""
    if str(wp_or_key) in CATALOGUE:
        return CATALOGUE[str(wp_or_key)]
    try:
        return MODULES[int(wp_or_key)]
    except (KeyError, ValueError):
        raise SystemExit(f"unknown panel {wp_or_key}; choose a wattage {WATTAGES} or a key {sorted(CATALOGUE)}")


@dataclass
class Layout:
    panels: list           # shapely polygons (footprint on the roof, EPSG:25831)
    azimuth_deg: float     # direction the panels face, from north, clockwise
    tilt_deg: float
    module: Module = DEFAULT_MODULE
    cells: list = None     # (row, column) of each panel in the layout grid; rows run along the building
    orientation_table: list = None   # what --orient search tried: azimuth, panels, yield factor, score
    azimuths: list = None  # per-panel azimuth (East-West halves; the part each panel is on); None = all face azimuth_deg
    kind: str = "south"    # "south": rows facing one way with shade gaps; "ew": East-West back-to-back pairs
    group_of: list = None  # the roof group (roof_groups) of every panel; None = the whole roof is one group

    @property
    def count(self):
        return len(self.panels)

    @property
    def kwp(self):
        return self.count * self.module.wp / 1000

    def subset(self, keep):
        """A new Layout with only the panels where keep is True."""
        cells = None if self.cells is None else [c for c, k in zip(self.cells, keep) if k]
        az = None if self.azimuths is None else [a for a, k in zip(self.azimuths, keep) if k]
        groups = None if self.group_of is None else [g for g, k in zip(self.group_of, keep) if k]
        return Layout([p for p, k in zip(self.panels, keep) if k], self.azimuth_deg, self.tilt_deg,
                      self.module, cells, self.orientation_table, az, self.kind, groups)

    def panel_azimuths(self):
        """Azimuth of every panel (an array), for the yield model."""
        return np.full(self.count, self.azimuth_deg) if self.azimuths is None else np.asarray(self.azimuths, float)

    def centres(self):
        return np.array([[p.centroid.x, p.centroid.y] for p in self.panels]).reshape(-1, 2)


def facing_azimuth(footprint):
    """Of the directions square to the building's longest edge, the one closest to south."""
    ring = np.asarray(footprint.minimum_rotated_rectangle.exterior.coords)
    edges = np.diff(ring, axis=0)
    dx, dy = edges[np.argmax(np.hypot(edges[:, 0], edges[:, 1]))]
    edge_az = math.degrees(math.atan2(dx, dy)) % 360          # azimuth of the edge itself
    candidates = [(edge_az + k * 90) % 360 for k in range(4)]
    return min(candidates, key=lambda a: abs(((a - 180) + 180) % 360 - 180))


# ---- one panel axis per building part (10 Dec 2026) --------------------------------------------------------------
# A building whose wings stand at slightly different angles has no single axis: facing_azimuth takes the rectangle
# around the WHOLE outline, so only the wing that sets it got panels square to its edges. Each Catastro building part
# now has its own axis; touching parts with nearly the same axis are one group, and every group is laid out on its own.

@dataclass(frozen=True)
class RoofGroup:
    """Touching building parts with one panel axis. axis_deg: the edges' bearing, mod 90; azimuth_deg: the direction
    the panels (or the first half of an East-West pair) face."""
    polygon: object
    axis_deg: float
    azimuth_deg: float
    parts: int = 1

    @property
    def area_m2(self):
        return self.polygon.area


def part_axis(poly):
    """The dominant edge direction of an outline, as a bearing mod 90 deg: the length-weighted mode of the edge
    bearings in 1 deg bins, then the length-weighted mean of the edges within AXIS_WINDOW_DEG of that bin.
    (The minimum rotated rectangle of an irregular part is skewed, so it is not used.)"""
    e = np.concatenate([np.diff(np.asarray(r.coords)[:, :2], axis=0) for g in getattr(poly, "geoms", [poly])
                        for r in (g.exterior, *g.interiors)])
    length = np.hypot(e[:, 0], e[:, 1])
    bearing = np.degrees(np.arctan2(e[:, 0], e[:, 1])) % 90
    weight = np.bincount(np.floor(bearing).astype(int) % 90, length, minlength=90)
    centre = int(np.argmax(weight)) + 0.5
    off = (bearing - centre + 45) % 90 - 45
    near = np.abs(off) <= AXIS_WINDOW_DEG
    return float((centre + np.average(off[near], weights=length[near])) % 90)


def facing_from_axis(axis_deg):
    """The panels' facing direction for an axis, chosen as facing_azimuth does: of the directions square to the
    edges, the one closest to south."""
    return min(((axis_deg + k * 90) % 360 for k in range(4)), key=lambda a: abs(a - 180))


def facing_candidates(axis_deg, kind="ew"):
    """The two facing directions step 03 tests for a roof group (11 Dec 2026): facing_from_axis(axis), and the one a
    quarter turn from it.
    kind "ew": both ways a back-to-back pair can sit square to the edges, as the direction of the half closer to south.
    kind "south": the two directions square to the edges within 90 deg of south, never one facing north of that.
    Both rules give the same two directions: a quarter turn from the one closest to south leaves one direction on each
    side, and the one closer to south is within 90 deg of it and is also the first half of the turned pair."""
    if kind not in ("ew", "south"):
        raise ValueError(f"unknown kind {kind}; choose ew or south")
    first = facing_from_axis(axis_deg)
    return [first, min((first + 90) % 360, (first + 270) % 360, key=lambda a: abs(a - 180))]


def axis_difference(a, b):
    """Angle between two axes (mod 90), 0-45 deg."""
    return abs((a - b + 45) % 90 - 45)


def clip_parts(parts, footprint, min_m2=MIN_PIECE_M2):
    """The building parts cut to the footprint, as single polygons of at least min_m2."""
    out = []
    for p in parts:
        if p is None or p.is_empty:
            continue
        g = (p if p.is_valid else p.buffer(0)).intersection(footprint)
        out += [q for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and q.area >= min_m2]
    return out


def whole_roof(footprint, azimuth_deg=None):
    """[one group: the whole roof], on the axis used before 10 Dec 2026 (facing_azimuth of the outline)."""
    az = facing_azimuth(footprint) if azimuth_deg is None else azimuth_deg
    return [RoofGroup(footprint, az % 90, az)]


def roof_groups(parts, footprint):
    """The roof's parts (polygons, EPSG:25831) gathered into groups that share one panel axis, largest first.
    - No parts, or one: the whole roof on facing_azimuth(footprint), exactly as before 10 Dec 2026.
    - A part under SMALL_PART_M2 takes the axis of the neighbour it shares the longest boundary with (a neighbour of
      SMALL_PART_M2 or more, or a small one that already has its axis).
    - Touching parts whose axes differ by less than PART_MERGE_DEG are one group, so a block can run across them.
    - The group's axis is its parts' area-weighted mean. Roof the parts do not cover counts as a part of its own."""
    pieces = clip_parts(parts or [], footprint)
    if pieces:
        rest = footprint.difference(shapely.union_all(pieces).buffer(PART_TOUCH_M / 2, join_style="mitre"))
        pieces += clip_parts([rest], footprint)
    if len(pieces) <= 1:
        return whole_roof(footprint)
    n = len(pieces)
    axis = [part_axis(p) for p in pieces]
    near = [p.buffer(PART_TOUCH_M, join_style="mitre") for p in pieces]
    touch = {(i, j) for i in range(n) for j in range(n) if i != j and pieces[i].distance(pieces[j]) <= PART_TOUCH_M}
    shared = {(i, j): near[i].intersection(pieces[j].boundary).length for i, j in touch}
    settled = {i for i in range(n) if pieces[i].area >= SMALL_PART_M2}
    while len(settled) < n:
        takes = {}
        for i in set(range(n)) - settled:
            beside = [j for j in settled if (i, j) in touch]
            if beside:
                takes[i] = max(beside, key=lambda j: shared[i, j])
        if not takes:
            break                # small parts beside nothing settled keep their own axis
        for i, j in takes.items():
            axis[i] = axis[j]
        settled |= set(takes)
    group = list(range(n))

    def root(i):
        while group[i] != i:
            i = group[i]
        return i
    for i, j in sorted(touch):
        if axis_difference(axis[i], axis[j]) < PART_MERGE_DEG:
            group[root(i)] = root(j)
    out = []
    for r in sorted({root(i) for i in range(n)}):
        own = [i for i in range(n) if root(i) == r]
        area = np.array([pieces[i].area for i in own])
        ref = axis[own[int(np.argmax(area))]]
        mean = (ref + np.average([(axis[i] - ref + 45) % 90 - 45 for i in own], weights=area)) % 90
        out.append(RoofGroup(shapely.union_all([pieces[i] for i in own]), float(mean), float(facing_from_axis(mean)),
                             len(own)))
    return sorted(out, key=lambda g: -g.area_m2)


def group_areas(groups, gap=0.0):
    """Where each group may put panels (None = anywhere, the only group): its own parts and the LiDAR cells sticking
    out beside them (GROUP_REACH_M), never another group's parts. Panels of two groups stay `gap` apart across the
    joint: the same gap as between two blocks."""
    if len(groups) < 2:
        return [None] * len(groups)
    out = []
    for k, g in enumerate(groups):
        others = shapely.union_all([o.polygon for j, o in enumerate(groups) if j != k])
        area = g.polygon.buffer(GROUP_REACH_M, join_style="mitre").difference(others.buffer(gap / 2, join_style="mitre"))
        if out:      # cells outside every part, within reach of two groups: the larger group's
            area = area.difference(shapely.union_all(out).buffer(gap, join_style="mitre"))
        out.append(area)
    return out


def join_layouts(lays):
    """One Layout from the groups' layouts (in roof_groups order): every panel keeps its own azimuth and knows its
    group; row and block numbers are moved apart so no block joins two groups. The headline azimuth_deg is the group's
    with the most panels."""
    lays = list(lays)
    main = max(lays, key=lambda lay: lay.count)
    panels, cells, azimuths, group_of, block_of, row, blocks = [], [], [], [], [], 0, 0
    for k, lay in enumerate(lays):
        own = lay.cells if lay.cells is not None else [(0, i) for i in range(lay.count)]
        panels += list(lay.panels)
        azimuths += [float(a) for a in lay.panel_azimuths()]
        group_of += [k] * lay.count
        block_of += [b + blocks for b in getattr(lay, "block_of", [])]
        blocks += getattr(lay, "n_blocks", 0)
        if own:
            if len(lays) > 1:    # an even shift: an East-West pair starts on an even row
                low = min(j for j, _ in own)
                own = [(j - low + low % 2 + row, i) for j, i in own]
                row = max(j for j, _ in own) + 4
                row += row % 2
            cells += own
    out = Layout(panels, main.azimuth_deg, main.tilt_deg, main.module, cells, main.orientation_table, azimuths,
                 main.kind, group_of)
    if all(hasattr(lay, "block_of") for lay in lays):
        out.block_of, out.n_blocks = block_of, blocks
    return out


def lay_out_groups(usable, groups, lay, gap, edge_tolerance=EDGE_TOLERANCE_M, seeds=None):
    """Fill every group on its own axis and join them. lay(usable, azimuth, edge tolerance, seeds) -> Layout."""
    lays = []
    for k, (g, area) in enumerate(zip(groups, group_areas(groups, gap))):
        if area is None:
            lays.append(lay(usable, g.azimuth_deg, edge_tolerance, seeds))
            continue
        # the tolerance is for the LiDAR cells' edge, never for the joint with another group
        zone = with_tolerance(usable, edge_tolerance)
        zone = zone.intersection(area) if zone is not None else None
        own = [s for s in seeds or []
               if min(range(len(groups)), key=lambda j: groups[j].polygon.distance(s.centroid)) == k]
        lays.append(lay(zone, g.azimuth_deg, 0, own))
    return join_layouts(lays)


def row_pitch(tilt_deg=TILT_DEG, winter_elevation_deg=WINTER_NOON_ELEVATION_DEG, short_m=PANEL_SHORT_M):
    """Distance from one row to the next, measured on the roof (metres)."""
    t = math.radians(tilt_deg)
    depth = short_m * math.cos(t)
    rise = short_m * math.sin(t)
    return depth + rise / math.tan(math.radians(winter_elevation_deg))


def south_gap(tilt_deg, module=DEFAULT_MODULE):
    """Free roof between two South rows (metres): the row pitch less the row's own depth."""
    return row_pitch(tilt_deg, short_m=module.short_m) - module.short_m * math.cos(math.radians(tilt_deg))


def with_tolerance(usable, tol=EDGE_TOLERANCE_M):
    """The usable area grown by tol (square corners), so a panel edge may cross the good-zone boundary by up to
    tol: the zone is made of 0.5 m LiDAR cells, so a panel turned to the building runs into the cells' staircase
    edge although the real roof is there. ASSUMPTION: tol = half a LiDAR cell (LiDAR resolution tolerance)."""
    if not tol or usable is None or usable.is_empty:
        return usable
    return usable.buffer(tol, join_style="mitre")


def lay_out(usable, footprint, tilt_deg=TILT_DEG, azimuth_deg=None, module=DEFAULT_MODULE,
            edge_tolerance=EDGE_TOLERANCE_M):
    """usable: shapely (multi)polygon of usable roof (EPSG:25831). Returns a Layout.
    edge_tolerance: how far a panel edge may cross the usable boundary (with_tolerance)."""
    if usable is None or usable.is_empty:
        return Layout([], azimuth_deg or 180.0, tilt_deg, module, [])
    az = facing_azimuth(footprint) if azimuth_deg is None else azimuth_deg
    # work in a frame where panels face "down" (south = -v): rotate by (az - 180)
    centre = footprint.centroid
    rot = az - 180.0
    local = affinity.rotate(with_tolerance(usable, edge_tolerance), rot, origin=centre)
    minx, miny, maxx, maxy = local.bounds
    long_m = module.long_m
    depth = module.short_m * math.cos(math.radians(tilt_deg))
    pitch_v = row_pitch(tilt_deg, short_m=module.short_m)
    pitch_u = long_m + GAP_M
    shapely.prepare(local)

    best, best_cells = [], []
    for du in np.arange(0, pitch_u, SHIFT_STEP_M):
        for dv in np.arange(0, pitch_v, SHIFT_STEP_M):
            us = np.arange(minx + du, maxx - long_m + 1e-6, pitch_u)
            vs = np.arange(miny + dv, maxy - depth + 1e-6, pitch_v)
            rects = [box(u, v, u + long_m, v + depth) for v in vs for u in us]
            cells = [(j, i) for j in range(len(vs)) for i in range(len(us))]
            if not rects:
                continue
            ok = shapely.contains(local, rects)
            fits = [r for r, k in zip(rects, ok) if k]
            if len(fits) > len(best):
                best = fits
                best_cells = [c for c, k in zip(cells, ok) if k]
    panels = [affinity.rotate(p, -rot, origin=centre) for p in best]
    return Layout(panels, az, tilt_deg, module, best_cells)


def ew_row_offsets(depth, length, ridge_gap=EW_RIDGE_GAP_M, valley_gap=EW_VALLEY_GAP_M):
    """Start of every E-W half-row across the roof (metres from 0), up to length: pair, gap, pair, gap ...
    The two halves of a pair are ridge_gap apart; valley_gap (the maintenance gap) follows every pair."""
    out, v, k = [], 0.0, 0
    while v + depth <= length + 1e-9:
        out.append(v)
        k += 1
        v += depth + (valley_gap if k % 2 == 0 else ridge_gap)
    return out


def whole_pairs(cells):
    """Number of complete back-to-back pairs in an East-West layout: half-row j even and j + 1 in the same column."""
    have = set(map(tuple, cells))
    return sum(1 for j, i in have if j % 2 == 0 and (j + 1, i) in have)


def _fit_ew(local, depth, long_m, side_gap, ridge_gap, valley_gap, shift_step, blocked=None):
    """Best grid of East-West half-rows inside `local` (a polygon in the frame where the first half faces -v).
    Tries every offset along (du) and across (dv) the rows in steps of shift_step and keeps the one with the
    most whole pairs (then the most panels). blocked: area no panel may touch (in the same frame).
    Returns (boxes, cells)."""
    if local is None or local.is_empty:
        return [], []
    minx, miny, maxx, maxy = local.bounds
    pitch_u = long_m + side_gap
    period_v = 2 * depth + ridge_gap + valley_gap    # one pair and its gaps
    offsets = np.asarray(ew_row_offsets(depth, maxy - miny + period_v, ridge_gap, valley_gap))
    shapely.prepare(local)
    if blocked is not None and not blocked.is_empty:
        shapely.prepare(blocked)
    else:
        blocked = None
    best, best_cells, best_score = [], [], (-1, -1)
    for du in np.arange(0, pitch_u, shift_step):
        us = np.arange(minx + du, maxx - long_m + 1e-6, pitch_u)
        for dv in np.arange(0, period_v, shift_step):
            vs = miny - period_v + dv + offsets
            vs = vs[vs + depth <= maxy + 1e-6]
            if not len(us) or not len(vs):
                continue
            V, U = np.meshgrid(vs, us, indexing="ij")
            rects = shapely.box(U.ravel(), V.ravel(), U.ravel() + long_m, V.ravel() + depth)
            ok = shapely.contains(local, rects)
            if blocked is not None:
                ok &= ~shapely.intersects(blocked, rects)
            if not ok.any():
                continue
            J, I = np.meshgrid(np.arange(len(vs)), np.arange(len(us)), indexing="ij")
            cells = np.column_stack([J.ravel(), I.ravel()])[ok]
            score = (whole_pairs(cells.tolist()), int(ok.sum()))
            if score > best_score:
                best_score, best, best_cells = score, list(rects[ok]), [tuple(int(x) for x in c) for c in cells]
    return best, best_cells


def lay_out_ew(usable, footprint, tilt_deg=EW_TILT_DEG, azimuth_deg=None, module=DEFAULT_MODULE,
               ridge_gap=EW_RIDGE_GAP_M, valley_gap=EW_VALLEY_GAP_M, side_gap=EW_SIDE_GAP_M,
               shift_step=EW_SHIFT_STEP_M, edge_tolerance=EDGE_TOLERANCE_M, seeds=None, seed_gap=SEED_GAP_M):
    """East-West layout: back-to-back pairs (pair, gap, pair, gap ...). Rule for every roof (30 Nov 2026):
    the pair ridge and each panel's long side run PARALLEL to the building's long axis (the longest edge of the
    footprint's minimum rotated rectangle), and the two halves of a pair face perpendicular to it: the first half
    faces azimuth_deg (default: of the two directions square to the long axis, the one closer to south,
    facing_azimuth), the second half the opposite way (azimuth + 180). No gap is left for shade (at 10 deg the
    halves lean against each other); a maintenance gap (valley_gap) follows every pair, side_gap separates panels
    side by side in a row.
    Works in the roof's own frame (long axis along u, the first half facing -v), then rotates back to map
    coordinates. In that frame the grid is fitted to the usable area: every offset along and across the rows
    (steps of shift_step); the fit with the most whole pairs wins (then the most panels). A panel edge may cross
    the usable boundary by edge_tolerance (with_tolerance; half a LiDAR cell).
    seeds: rectangles of panels already installed on this roof (step 02 existing_panels), in map coordinates.
    Real panels prove the space fits, so each seed is filled FIRST with its own grid (fitted to that rectangle
    only), and the rest of the usable area is then filled with one grid, keeping seed_gap from the seed panels.
    General rule for any roof with detected panels; no counts are given, only the rectangles.
    Returns a Layout with kind 'ew' and each panel's real azimuth (used by the yield model).
    Cells: each region (every seed, then the rest) gets its own block of row numbers, starting on an even row
    and 4 rows after the previous region, so the block finder never joins panels of two different grids."""
    az = facing_azimuth(footprint) if azimuth_deg is None else azimuth_deg
    seeds = [s for s in (seeds or []) if s is not None and not s.is_empty]
    if (usable is None or usable.is_empty) and not seeds:
        return Layout([], az, tilt_deg, module, [], azimuths=[], kind="ew")
    centre = footprint.centroid
    depth = module.short_m * math.cos(math.radians(tilt_deg))
    rot = az - 180.0                     # map -> roof frame: the first half's facing direction becomes -v (south)
    to_roof = lambda g: affinity.rotate(g, rot, origin=centre)
    fit = lambda g, blocked=None: _fit_ew(to_roof(with_tolerance(g, edge_tolerance)), depth, module.long_m, side_gap,
                                          ridge_gap, valley_gap, shift_step, blocked)
    rects, cells, base = [], [], 0
    for seed in seeds:
        blocked = shapely.union_all(rects).buffer(seed_gap - 1e-6, join_style="mitre") if rects else None
        r, c = fit(seed, blocked)
        rects += r
        cells += [(j + base, i) for j, i in c]
        if c:
            base += max(j for j, _ in c) + 4
            base += base % 2             # keep even rows facing az
    rest = usable
    if rest is not None and not rest.is_empty:
        blocked = shapely.union_all(rects).buffer(seed_gap - 1e-6, join_style="mitre") if rects else None
        r, c = fit(rest, blocked)
        rects += r
        cells += [(j + base, i) for j, i in c]
    # half-rows alternate: even rows face az (towards -v in the roof frame), odd rows face az + 180;
    # the row index counts from the first possible row, so the pairs stay pairs whatever is cut out
    panels = [affinity.rotate(p, -rot, origin=centre) for p in rects]   # roof frame -> map
    azimuths = [az if j % 2 == 0 else (az + 180.0) % 360 for j, _ in cells]
    return Layout(panels, az, tilt_deg, module, cells, azimuths=azimuths, kind="ew")


# tilts tried for the South option; ASSUMPTION, the range of common ballasted flat-roof racks (7 Dec 2026).
# From 10 deg: below 10 deg rain no longer self-cleans the panels and the model has no soiling loss, so 5 deg would win
# only by packing more rows (ASSUMPTION, 8 Dec 2026)
SOUTH_TILTS_DEG = (10, 15, 20, 25, 30, 35)
SOUTH_TILT_TIE = 0.005     # tilts within 0.5% of the best yearly kWh count as a tie: the lowest of them is kept (7 Dec 2026)


def best_south_tilt(table, tie=SOUTH_TILT_TIE):
    """The South option's tilt from a tilt table [{tilt_deg, yearly_kwh, ...}]: the highest yearly kWh of the kept
    panels (even with fewer panels); tilts within `tie` (0.5%) of the best count as a tie and the lowest is kept."""
    rows = [r for r in table if r.get("yearly_kwh")]
    if not rows:
        return min(r["tilt_deg"] for r in table) if table else None
    best = max(r["yearly_kwh"] for r in rows)
    return min(r["tilt_deg"] for r in rows if r["yearly_kwh"] >= best * (1 - tie))


def south_tilt_table(usable, footprint, kwh_of, module=DEFAULT_MODULE, tilts=SOUTH_TILTS_DEG,
                     edge_tolerance=EDGE_TOLERANCE_M, groups=None):
    """The South option on one roof: rows facing facing_azimuth(footprint) (the building side closest to south, never
    true 180 and never the --orient search), laid out with lay_out at every tilt in `tilts` (the row pitch grows with
    the tilt by itself). kwh_of(layout) -> yearly kWh of its kept panels (the caller's shade and max_shade_loss rules).
    groups (roof_groups): each group's rows on its own axis; one tilt for the whole roof all the same.
    Returns (chosen tilt, {tilt: layout}, table [{tilt_deg, panels, kwp, yearly_kwh}])."""
    groups = groups or whole_roof(footprint)
    lays, table = {}, []
    for t in tilts:
        lay = lay_out_groups(usable, groups, lambda u, az, tol, _: lay_out(u, footprint, t, az, module, tol),
                             south_gap(t, module), edge_tolerance)
        lays[t] = lay
        table.append({"tilt_deg": t, "panels": lay.count, "kwp": round(lay.kwp, 2),
                      "yearly_kwh": round(float(kwh_of(lay))) if lay.count else 0})
    return best_south_tilt(table), lays, table


ORIENT_SPAN_DEG = 45       # --orient search tries the building's axis +/- this much, in steps of ORIENT_STEP_DEG
ORIENT_STEP_DEG = 5


def yield_factor(azimuth_deg, tilt_deg=TILT_DEG):
    """Rough share of the best-orientation (due south) yearly sun a panel gets when it faces
    azimuth_deg. ASSUMPTION: loss = 0.5 x sin(tilt) x (1 - cos(angle away from south)); at 10 degrees of
    tilt and 45 degrees off south that is 2.5%. It only ranks orientations here; the real yield
    comes from step 03's hour-by-hour model once an orientation is chosen."""
    off = math.radians(((azimuth_deg - 180) + 180) % 360 - 180)
    return 1 - 0.5 * math.sin(math.radians(tilt_deg)) * (1 - math.cos(off))


def orientation_table(usable, footprint, tilt_deg=TILT_DEG, module=DEFAULT_MODULE,
                      span=ORIENT_SPAN_DEG, step=ORIENT_STEP_DEG):
    """Lay the panels out at several orientations around the building's own axis (and due south) and
    score each by panels x yield factor. Rows turned a few degrees can fit more panels, but panels
    turned away from south make less, so the score weighs both. Returns the table, best first."""
    base = facing_azimuth(footprint)
    azs = {round((base + off) % 360, 1): off for off in range(-span, span + 1, step)}
    azs.setdefault(180.0, round(180.0 - base))
    rows = []
    for az, off in sorted(azs.items(), key=lambda kv: kv[1]):
        lay = lay_out(usable, footprint, tilt_deg, az, module)
        f = yield_factor(az, tilt_deg)
        rows.append({"azimuth_deg": az, "offset_from_building_deg": off, "panels": lay.count,
                     "yield_factor": round(f, 4), "score": round(lay.count * f, 1),
                     "is_building_axis": off == 0, "is_south": az == 180.0})
    return sorted(rows, key=lambda r: -r["score"])


def lay_out_oriented(usable, footprint, mode="building", tilt_deg=TILT_DEG, module=DEFAULT_MODULE, ew=None,
                     edge_tolerance=EDGE_TOLERANCE_M, seeds=None, groups=None):
    """mode: 'building' = rows along the building edge nearest south (the default since V1),
    'south' = rows facing due south, 'search' = the best of orientation_table(),
    'eastwest' = East-West back-to-back pairs along the building (lay_out_ew, at EW_TILT_DEG).
    ew: keyword arguments for lay_out_ew (valley_gap, side_gap, shift_step).
    edge_tolerance: how far a panel may cross the usable boundary (every mode).
    seeds: existing-panel rectangles filled first with their own grid (East-West only; for the south-row modes
    they are already part of the usable area from step 02).
    groups (roof_groups): 'building' and 'eastwest' lay each group out on its own axis; None = the whole roof on
    facing_azimuth. 'south' and 'search' give the whole roof one direction on purpose, so they ignore the groups."""
    groups = groups or whole_roof(footprint)
    if mode == "eastwest":
        return lay_out_groups(usable, groups, lambda u, az, tol, own: lay_out_ew(
            u, footprint, EW_TILT_DEG, az, module, **(ew or {}), edge_tolerance=tol, seeds=own),
            (ew or {}).get("valley_gap", EW_VALLEY_GAP_M), edge_tolerance, seeds)
    if mode == "building":
        return lay_out_groups(usable, groups, lambda u, az, tol, _: lay_out(u, footprint, tilt_deg, az, module, tol),
                              south_gap(tilt_deg, module), edge_tolerance)
    if mode == "south":
        return lay_out(usable, footprint, tilt_deg, 180.0, module, edge_tolerance)
    if mode != "search":
        raise SystemExit(f"unknown orientation {mode}; choose building, south, search or eastwest")
    if usable is None or usable.is_empty:
        return lay_out(usable, footprint, tilt_deg, None, module)
    table = orientation_table(usable, footprint, tilt_deg, module)
    lay = lay_out(usable, footprint, tilt_deg, table[0]["azimuth_deg"], module)
    lay.orientation_table = table
    return lay
