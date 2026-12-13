"""Block-first panel placement (30 Nov 2026): find blocks, then fill them.

Real rooftop plants are a few tidy rectangles of panels on one shared grid lined up with the building, with
space kept around skylights and plant rooms. So instead of "fill the usable area, then keep the good panels",
this module:

1. works in the roof's own frame: u along the building's long axis (the longest edge of the footprint's
   minimum rotated rectangle), v across it; the first half of an East-West pair (or a south row) faces -v;
2. lays ONE shared lattice of "units" over the whole roof. A unit is one back-to-back East-West pair (2 panels,
   whole pairs only) or one south-row panel slot (whole rows only). The lattice offset is the one that fits the
   most units (tried every `shift_step` metres along and across);
3. repeatedly takes the largest rectangle of free units that satisfies the block rules. Then, for that block
   only, every small shift of its own grid (every `refine_step` metres, up to half a unit each way) is tried:
   the block moves to its own offset when that holds at least `own_offset_gain` more full rows or columns
   (and never fewer). Areas the shared lattice cannot use at all are also tried on other offsets (every
   OWN_OFFSET_STEP_M), with the same gain rule;
4. lets a block take a "tail": up to `tail_rows` extra rows of whole units beyond each end of the rectangle,
   continuing its columns on the same grid and touching it (real plants often fill a leftover end this way);
   the tail belongs to the block (it is not a block of its own);
5. after each block, keeps its gaps free (side gap along, pair/row gap across, or the access path if larger).
6. (13 Dec 2026) the own offsets of step 3 are a local choice: a block on its own offset straddles the shared lattice
   and its gaps block more shared units than it holds, so on some roofs it costs panels overall (CEM Bogatell, 540 W
   Fill the roof: 64 panels with own offsets, 84 without, fewer than Neat blocks' 70). place_blocks therefore also
   places the roof on the shared lattice only and keeps whichever holds more panels (a tie keeps the own offsets).

A building whose wings stand at different angles (10 Dec 2026): place_groups does all of this once per roof group
(layout.roof_groups), each on its own axis, and no block crosses from one group to the next.

Block rules are in metres or m2 (BlockRules), so they mean the same with any panel size in panels.csv. Sunlight
is judged per BLOCK: the block's mean yield (each panel against the 90th-percentile point facing the same way)
must reach min_share, and its mean shade loss must stay under max_shade. A block always holds at least 2 panels.
Walkways: `walkway_m` around plant rooms and other tall obstacles, `skylight_walkway_m` around skylights and other
low obstacles (lower than LOW_OBSTACLE_M); the roof outline (parapets, courtyard walls) gets none.

No site settings: the same code and defaults run on every roof. The defaults of the client options live in
step03_simulate_generation/options.py (make_block_options).
"""
import math
from dataclasses import dataclass, field, replace

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import box

from . import layout as lo

EDGE_BAND_M = 1.0          # non-usable parts more than this inside the roof outline are obstacles (skylights, plant
                           # rooms, stair housings) and get a walkway; parts at the edge (parapets, courtyard walls)
                           # do not. ASSUMPTION
MIN_OBSTACLE_M2 = 1.0      # smaller non-usable specks (LiDAR noise, small vents) get no walkway. ASSUMPTION
LOW_OBSTACLE_M = 1.0       # obstacle parts lower than this above the roof (per LiDAR cell) are skylights / low
                           # glass and get skylight_walkway_m; taller parts (plant rooms, stair housings) get
                           # walkway_m. Per cell, because the LiDAR often merges a skylight with a taller neighbour
                           # (Institut: the three skylights, 0.48-0.59 m, sit in one 69 m2 piece). ASSUMPTION
OWN_OFFSET_STEP_M = 0.5    # other lattice offsets tried for areas the shared lattice misses. ASSUMPTION (speed)
REFINE_STEP_M = 0.05       # per-block shift search step (the same 5 cm as the shared lattice search)


@dataclass(frozen=True)
class BlockRules:
    """What makes a valid block. Lengths in metres, area in m2 of panel surface (so the same for 420 and 540 W)."""
    min_area_m2: float = 0.0        # panel surface in the block (tail included)
    min_depth_m: float = 0.0        # across the rows (an East-West pair is 2 x 1.117 = 2.234 m deep)
    min_length_m: float = 0.0       # along the rows ...
    min_length_panels: int = None   # ... or at least this many panels along, whichever is SHORTER (None = metres only)
    walkway_m: float = 0.0          # kept free around plant rooms and other tall obstacles
    skylight_walkway_m: float = None  # kept free around skylights / low obstacles (None = same as walkway_m)
    access_path_m: float = 0.0      # kept free around every block (0 = only the normal gaps)
    min_share: float = None         # block mean yield >= this x the roof's 90th-percentile panel (None = no cut)
    max_shade: float = None         # block mean shade loss <= this (None = no limit)
    own_offset_gain: int = 1        # rows or columns a block must gain to leave the shared grid (None = never)
    tail_rows: int = 0              # extra rows of whole units a block may take beyond each end (0 = none)


@dataclass(frozen=True)
class Lattice:
    kind: str            # "ew" (back-to-back pairs) or "south" (rows facing one way, spaced for winter sun)
    long_m: float        # panel length along the row
    half_m: float        # one panel's depth on the roof (short side x cos tilt)
    unit_m: float        # one unit's depth: an EW pair = 2 halves, a south row = 1 panel
    period_v: float      # unit depth + gap across the rows (EW pair gap, or south row pitch)
    pitch_u: float       # panel length + side gap
    panels_per_unit: int

    @property
    def side_gap(self):
        return self.pitch_u - self.long_m

    @property
    def row_gap(self):
        return self.period_v - self.unit_m


def make_lattice(kind, module, tilt_deg, pair_gap=lo.EW_VALLEY_GAP_M, side_gap=None):
    """The unit lattice for a panel module. kind 'ew': units are whole back-to-back pairs with pair_gap after each;
    kind 'south': units are single panels in rows spaced by layout.row_pitch (no shade at 25 deg sun)."""
    half = module.short_m * math.cos(math.radians(tilt_deg))
    if kind == "ew":
        sg = lo.EW_SIDE_GAP_M if side_gap is None else side_gap
        return Lattice("ew", module.long_m, half, 2 * half, 2 * half + pair_gap, module.long_m + sg, 2)
    sg = lo.GAP_M if side_gap is None else side_gap
    return Lattice("south", module.long_m, half, half, lo.row_pitch(tilt_deg, short_m=module.short_m),
                   module.long_m + sg, 1)


def cells_needed(lat, module, rules):
    """(min rows of units, min columns, min units) from the rules; never fewer than 2 panels.
    Length: min_length_m, or min_length_panels panels if that is shorter."""
    min_cols = max(1, math.ceil((rules.min_length_m + lat.side_gap) / lat.pitch_u - 1e-9))
    if rules.min_length_panels:
        min_cols = min(min_cols, rules.min_length_panels)
    min_rows = max(1, math.ceil((rules.min_depth_m + lat.row_gap) / lat.period_v - 1e-9))
    min_units = max(1, math.ceil(rules.min_area_m2 / (lat.panels_per_unit * module.area_m2) - 1e-9),
                    math.ceil(2 / lat.panels_per_unit))
    return min_rows, min_cols, min_units


@dataclass
class Grid:
    """Units of one lattice offset, in the roof frame: unit (j, i) spans u in [U, U + long], v in [V, V + unit]."""
    du: float
    dv: float
    U: np.ndarray
    V: np.ndarray
    fit: np.ndarray
    share: np.ndarray = None
    loss: np.ndarray = None
    free: np.ndarray = None


@dataclass
class Placement:
    """Result in the roof frame. blocks: dicts with u0, v0 (first unit), rows, cols, tail [(j, i), ...] (units
    beyond the rectangle, j < 0 or j >= rows), shared (on the shared lattice), share (mean yield / p90)."""
    lattice: Lattice
    grids: list
    blocks: list
    rot: float
    centre: tuple
    az: float
    stats: dict = field(default_factory=dict)


class _Ctx:
    """Everything the search needs for one roof and one rule set."""

    def __init__(self, lat, local, rules, values, rot, centre, az):
        self.lat, self.local, self.rules, self.values = lat, local, rules, values
        self.rot, self.centre, self.az = rot, centre, az
        self.placed = []          # grown boxes (u0, v0, u1, v1) of everything placed: nothing else may overlap them
        self.gap_u = max(lat.side_gap, rules.access_path_m) - 1e-6
        self.gap_v = max(lat.row_gap, rules.access_path_m) - 1e-6

    def unit_values(self, U, V):
        """(share, loss) arrays for units with left/bottom edges U, V (any shape)."""
        if self.values is None:
            return np.ones(np.shape(U)), np.zeros(np.shape(U))
        lat = self.lat
        th = math.radians(-self.rot)
        cx, cy = self.centre
        halves = range(2) if lat.kind == "ew" else range(1)
        share = np.zeros(np.shape(U))
        loss = np.zeros(np.shape(U))
        for h in halves:
            u = np.asarray(U) + lat.long_m / 2
            v = np.asarray(V) + lat.half_m * (h + 0.5)
            x = cx + (u - cx) * math.cos(th) - (v - cy) * math.sin(th)
            y = cy + (u - cx) * math.sin(th) + (v - cy) * math.cos(th)
            s, l_ = self.values(x.ravel(), y.ravel(), self.az if h == 0 else (self.az + 180.0) % 360)
            share += s.reshape(np.shape(U))
            loss += l_.reshape(np.shape(U))
        n = len(halves)
        return share / n, loss / n

    def fits(self, U, V):
        """bool array: unit inside the zone and clear of everything placed."""
        lat = self.lat
        U, V = np.asarray(U, float), np.asarray(V, float)
        ok = shapely.contains(self.local, shapely.box(U.ravel(), V.ravel(), U.ravel() + lat.long_m,
                                                      V.ravel() + lat.unit_m)).reshape(U.shape)
        for e in self.placed:
            ok &= ~((U < e[2]) & (U + lat.long_m > e[0]) & (V < e[3]) & (V + lat.unit_m > e[1]))
        return ok

    def ok_sun(self, share, loss):
        r = self.rules
        return ((r.min_share is None or share >= r.min_share - 1e-9) and
                (r.max_shade is None or loss <= r.max_shade + 1e-9))


def _grid(lat, local, du, dv):
    minx, miny, maxx, maxy = local.bounds
    us = np.arange(minx + du, maxx - lat.long_m + 1e-6, lat.pitch_u)
    vs = np.arange(miny + dv, maxy - lat.unit_m + 1e-6, lat.period_v)
    if not len(us) or not len(vs):
        return None
    V, U = np.meshgrid(vs, us, indexing="ij")
    rects = shapely.box(U.ravel(), V.ravel(), U.ravel() + lat.long_m, V.ravel() + lat.unit_m)
    fit = shapely.contains(local, rects).reshape(U.shape)
    return Grid(du, dv, U, V, fit)


def _best_rect(free, share, loss, min_rows, min_cols, min_units, ctx):
    """Largest all-free rectangle (rows x columns of units) meeting the size rules and the block sunlight rules.
    Each maximal run of free columns for a row range is checked; when its sunlight fails it is trimmed from the
    weaker end. Returns (j0, j1, i0, i1, mean share) or None."""
    R, C = free.shape
    share_c = np.pad(np.cumsum(np.cumsum(share, 0), 1), ((1, 0), (1, 0)))
    loss_c = np.pad(np.cumsum(np.cumsum(loss, 0), 1), ((1, 0), (1, 0)))
    total = lambda P, j0, j1, i0, i1: P[j1, i1] - P[j0, i1] - P[j1, i0] + P[j0, i0]
    best, best_key = None, None
    for j0 in range(R):
        run = np.ones(C, bool)
        for j1 in range(j0, R):
            run &= free[j1]
            if not run.any():
                break
            h = j1 - j0 + 1
            if h < min_rows:
                continue
            edges = np.flatnonzero(np.diff(np.concatenate([[0], run.astype(np.int8), [0]])))
            for i0, i1 in zip(edges[0::2], edges[1::2]):
                while i1 - i0 >= min_cols and h * (i1 - i0) >= min_units:
                    n = h * (i1 - i0)
                    if best_key is not None and n < best_key[0]:
                        break
                    s = total(share_c, j0, j1 + 1, i0, i1) / n
                    if ctx.ok_sun(s, total(loss_c, j0, j1 + 1, i0, i1) / n):
                        key = (n, s)
                        if best_key is None or key > best_key:
                            best, best_key = (j0, j1 + 1, i0, i1, s), key
                        break
                    if total(share_c, j0, j1 + 1, i0, i0 + 1) <= total(share_c, j0, j1 + 1, i1 - 1, i1):
                        i0 += 1
                    else:
                        i1 -= 1
    return best


def _refine(ctx, u0, v0, rows, cols, need):
    """Try every shift of this block's own grid (every REFINE_STEP_M, up to half a unit each way) around the block.
    Returns (u0, v0, rows, cols, share) of the biggest rectangle that keeps at least `rows` and `cols` and gains
    at least own_offset_gain full rows or columns, or None."""
    lat, gain = ctx.lat, ctx.rules.own_offset_gain
    if gain is None:
        return None
    min_rows, min_cols, min_units = need
    pad = gain + 1
    i = np.arange(-pad, cols + pad)
    j = np.arange(-pad, rows + pad)
    # every 5 cm each way, always including "no shift" on each axis (so a shift along only one axis is tried exactly)
    su = np.unique(np.concatenate([np.arange(-lat.pitch_u / 2, lat.pitch_u / 2 + 1e-9, REFINE_STEP_M), [0.0]]))
    sv = np.unique(np.concatenate([np.arange(-lat.period_v / 2, lat.period_v / 2 + 1e-9, REFINE_STEP_M), [0.0]]))
    SU, SV = [a.ravel() for a in np.meshgrid(su, sv, indexing="ij")]
    # every unit of every shift at once: (shifts, rows, cols)
    V0, U0 = np.meshgrid(j * lat.period_v, i * lat.pitch_u, indexing="ij")
    U_all = u0 + SU[:, None, None] + U0[None]
    V_all = v0 + SV[:, None, None] + V0[None]
    free_all = ctx.fits(U_all, V_all)
    enough = free_all.reshape(len(SU), -1).sum(axis=1) >= rows * cols + gain * min(rows, cols)
    best = None
    for s in np.flatnonzero(enough):
        U, V, free = U_all[s], V_all[s], free_all[s]
        share, loss = ctx.unit_values(U, V)
        c = _best_rect(free, share, loss, max(min_rows, rows), max(min_cols, cols), min_units, ctx)
        if not c:
            continue
        r_, c_ = c[1] - c[0], c[3] - c[2]
        if (r_ - rows >= gain or c_ - cols >= gain) and (best is None or r_ * c_ > best[2] * best[3]):
            best = (float(U[c[0], c[2]]), float(V[c[0], c[2]]), r_, c_, c[4])
    return best


def _tail(ctx, b):
    """Units continuing the block's columns beyond each end, on the same grid, touching it: up to tail_rows rows."""
    lat, t = ctx.lat, ctx.rules.tail_rows
    out = []
    if not t:
        return out
    for side in (1, -1):
        reach = {i: True for i in range(b["cols"])}
        for k in range(1, t + 1):
            j = b["rows"] - 1 + k if side == 1 else -k
            cand = [i for i in range(b["cols"]) if reach[i]]
            if not cand:
                break
            U = np.array([b["u0"] + i * lat.pitch_u for i in cand])
            V = np.full(len(cand), b["v0"] + j * lat.period_v)
            ok = ctx.fits(U, V)
            s, l_ = ctx.unit_values(U, V)
            for i, good, si, li in zip(cand, ok, s, l_):
                if good and ctx.ok_sun(si, li):
                    out.append((j, i))
                else:
                    reach[i] = False
    return out


def _units_of(b):
    return b["rows"] * b["cols"] + len(b["tail"])


def _unit_boxes(lat, b):
    """(u0, v0, u1, v1) of the rectangle and of each tail unit."""
    rect = (b["u0"], b["v0"], b["u0"] + (b["cols"] - 1) * lat.pitch_u + lat.long_m,
            b["v0"] + (b["rows"] - 1) * lat.period_v + lat.unit_m)
    tails = [(b["u0"] + i * lat.pitch_u, b["v0"] + j * lat.period_v,
              b["u0"] + i * lat.pitch_u + lat.long_m, b["v0"] + j * lat.period_v + lat.unit_m) for j, i in b["tail"]]
    return [rect] + tails


def obstacles(usable, footprint, edge_band=EDGE_BAND_M, min_area=MIN_OBSTACLE_M2):
    """Non-usable parts more than edge_band inside the roof outline, larger than min_area: skylights, plant rooms,
    stair housings. Parapets and courtyard walls (at the outline) are not obstacles. A list of polygons."""
    inner = footprint.buffer(-edge_band)
    if inner.is_empty:
        return []
    rest = inner.difference(usable) if usable is not None else inner
    return [p for p in getattr(rest, "geoms", [rest]) if p.area >= min_area]


def place_blocks(usable, footprint, module, lattice_kind="ew", rules=BlockRules(), tilt_deg=None, azimuth_deg=None,
                 pair_gap=lo.EW_VALLEY_GAP_M, side_gap=None, edge_tolerance=lo.EDGE_TOLERANCE_M,
                 shift_step=lo.EW_SHIFT_STEP_M, own_offset_step=OWN_OFFSET_STEP_M, values=None, target_kwp=None,
                 tall_cells=None, area=None):
    """Block-first placement (_place_blocks), keeping own offsets only where they do not cost panels overall (step 6 of
    the module docstring, 13 Dec 2026): with own_offset_gain set, the roof is also placed on the shared lattice only,
    and the placement with more panels is returned (a tie keeps the own offsets). Arguments as _place_blocks."""
    kw = dict(pair_gap=pair_gap, side_gap=side_gap, edge_tolerance=edge_tolerance, shift_step=shift_step,
              own_offset_step=own_offset_step, values=values, target_kwp=target_kwp, tall_cells=tall_cells, area=area)
    pl = _place_blocks(usable, footprint, module, lattice_kind, rules, tilt_deg, azimuth_deg, **kw)
    if rules.own_offset_gain is None:
        return pl
    shared = _place_blocks(usable, footprint, module, lattice_kind, replace(rules, own_offset_gain=None), tilt_deg,
                           azimuth_deg, **kw)
    units = lambda p: sum(b["units"] for b in p.blocks)
    return shared if units(shared) > units(pl) else pl


def _place_blocks(usable, footprint, module, lattice_kind="ew", rules=BlockRules(), tilt_deg=None, azimuth_deg=None,
                  pair_gap=lo.EW_VALLEY_GAP_M, side_gap=None, edge_tolerance=lo.EDGE_TOLERANCE_M,
                  shift_step=lo.EW_SHIFT_STEP_M, own_offset_step=OWN_OFFSET_STEP_M, values=None, target_kwp=None,
                  tall_cells=None, area=None):
    """Block-first placement on one roof. usable, footprint: shapely polygons in EPSG:25831.
    values(x, y, az) -> (share, loss) arrays: each panel's yield / p90 of its direction and its shade loss
    (step03_simulate_generation.yield_field); None = every panel 1.0 and 0.0 (no sunlight rules).
    tall_cells: polygon of the LiDAR cells at least LOW_OBSTACLE_M above the roof (step 03 builds it): obstacle parts
    inside it get walkway_m (plant rooms), the rest skylight_walkway_m (skylights, low glass). None = all tall.
    target_kwp: keep the sunniest blocks first and stop at this peak power (whole pairs/rows only).
    area: place panels only in here (one roof group, place_groups); None = the whole usable roof. Obstacles are always
    found on the whole roof, so the rest of the roof is never mistaken for one.
    Returns a Placement; to_layout() turns it into a layout.Layout."""
    tilt = (lo.EW_TILT_DEG if lattice_kind == "ew" else lo.TILT_DEG) if tilt_deg is None else tilt_deg
    lat = make_lattice(lattice_kind, module, tilt, pair_gap, side_gap)
    az = lo.facing_azimuth(footprint) if azimuth_deg is None else azimuth_deg
    centre = (footprint.centroid.x, footprint.centroid.y)
    rot = az - 180.0
    empty = Placement(lat, [], [], rot, centre, az, {"candidates": 0, "weak": 0, "loose": 0, "blocks": 0})
    if usable is None or usable.is_empty:
        return empty
    zone = lo.with_tolerance(usable, edge_tolerance)
    sky_w = rules.walkway_m if rules.skylight_walkway_m is None else rules.skylight_walkway_m
    cut = []
    for ob in obstacles(usable, footprint):
        tall = ob if tall_cells is None else ob.intersection(tall_cells)
        low = None if tall_cells is None else ob.difference(tall_cells)
        for part, w in ((tall, rules.walkway_m), (low, sky_w)):
            if part is not None and not part.is_empty and w > 0:
                cut.append(part.buffer(w, join_style="mitre"))
    if cut:
        zone = zone.difference(shapely.union_all(cut))
    if area is not None:
        zone = zone.intersection(area)
    local = affinity.rotate(zone, rot, origin=centre)
    if local.is_empty:
        return empty
    shapely.prepare(local)
    ctx = _Ctx(lat, local, rules, values, rot, centre, az)
    # 1. the shared lattice: the offset that fits the most units
    best = None
    for du in np.arange(0, lat.pitch_u, shift_step):
        for dv in np.arange(0, lat.period_v, shift_step):
            g = _grid(lat, local, du, dv)
            if g is not None and (best is None or g.fit.sum() > best.fit.sum()):
                best = g
    if best is None:
        return empty
    grids = [best]
    if rules.own_offset_gain is not None:
        for du in np.arange(0, lat.pitch_u, own_offset_step):
            for dv in np.arange(0, lat.period_v, own_offset_step):
                if abs(du - best.du) < 1e-6 and abs(dv - best.dv) < 1e-6:
                    continue
                g = _grid(lat, local, du, dv)
                if g is not None and g.fit.any():
                    grids.append(g)
    for g in grids:
        g.share, g.loss = ctx.unit_values(g.U, g.V)
        g.free = g.fit.copy()
    need = cells_needed(lat, module, rules)
    blocks = []
    while True:
        cand = _best_rect(grids[0].free, grids[0].share, grids[0].loss, *need, ctx)
        pick = (0, cand) if cand else None
        if rules.own_offset_gain is not None:
            # areas the shared lattice uses badly: another coarse offset, only if it gains rows or columns there
            for k, g in enumerate(grids[1:], 1):
                c = _best_rect(g.free, g.share, g.loss, *need, ctx)
                if not c or (pick and (c[1] - c[0]) * (c[3] - c[2]) <= (pick[1][1] - pick[1][0]) * (pick[1][3] - pick[1][2])):
                    continue
                e = (g.U[c[0], c[2]], g.V[c[0], c[2]], g.U[c[0], c[3] - 1] + lat.long_m, g.V[c[1] - 1, c[2]] + lat.unit_m)
                g0 = grids[0]
                on_spot = g0.free & (g0.U < e[2]) & (g0.U + lat.long_m > e[0]) & (g0.V < e[3]) & (g0.V + lat.unit_m > e[1])
                local_best = _best_rect(on_spot, g0.share, g0.loss, *need, ctx)
                gr = (c[1] - c[0]) - (local_best[1] - local_best[0] if local_best else 0)
                gc = (c[3] - c[2]) - (local_best[3] - local_best[2] if local_best else 0)
                if local_best is None or max(gr, gc) >= rules.own_offset_gain:
                    pick = (k, c)
        if pick is None:
            break
        k, c = pick
        g = grids[k]
        b = {"u0": float(g.U[c[0], c[2]]), "v0": float(g.V[c[0], c[2]]), "rows": c[1] - c[0], "cols": c[3] - c[2],
             "share": float(c[4]), "tail": []}
        # 2. this block's own small shift, if it gains a full row or column
        r = _refine(ctx, b["u0"], b["v0"], b["rows"], b["cols"], need)
        if r:
            b.update(u0=r[0], v0=r[1], rows=r[2], cols=r[3], share=float(r[4]))
        # 3. tail: whole units continuing its columns
        b["tail"] = _tail(ctx, b)
        b["units"] = _units_of(b)
        g0 = grids[0]
        b["shared"] = (abs(((b["u0"] - g0.U[0, 0]) / lat.pitch_u + 0.5) % 1 - 0.5) < 1e-3 and
                       abs(((b["v0"] - g0.V[0, 0]) / lat.period_v + 0.5) % 1 - 0.5) < 1e-3)
        blocks.append(b)
        for e in _unit_boxes(lat, b):
            grown = (e[0] - ctx.gap_u, e[1] - ctx.gap_v, e[2] + ctx.gap_u, e[3] + ctx.gap_v)
            ctx.placed.append(grown)
            for gg in grids:
                gg.free &= ~((gg.U < grown[2]) & (gg.U + lat.long_m > grown[0]) &
                             (gg.V < grown[3]) & (gg.V + lat.unit_m > grown[1]))
    pl = Placement(lat, grids, blocks, rot, centre, az, {})
    if target_kwp is not None:
        cap_blocks(pl, module, target_kwp, *need)
    pl.stats = _stats(pl, rules)
    return pl


def _stats(pl, rules):
    """The "how this layout was made" funnel: the shared lattice's units that fit, and why the unplaced ones went."""
    lat, g0 = pl.lattice, pl.grids[0]
    covered = np.zeros(g0.fit.shape, bool)
    for b in pl.blocks:
        for e in _unit_boxes(lat, b):
            covered |= (g0.U < e[2]) & (g0.U + lat.long_m > e[0]) & (g0.V < e[3]) & (g0.V + lat.unit_m > e[1])
    rest = g0.fit & ~covered
    weak = rest & (((g0.share < rules.min_share) if rules.min_share is not None else False) |
                   ((g0.loss > rules.max_shade) if rules.max_shade is not None else False))
    ppu = lat.panels_per_unit
    return {"candidates": int(g0.fit.sum()) * ppu, "weak": int(np.sum(weak)) * ppu,
            "loose": int(np.sum(rest & ~weak)) * ppu, "blocks": len(pl.blocks),
            "own_offset_blocks": sum(not b["shared"] for b in pl.blocks),
            "tail_units": sum(len(b["tail"]) for b in pl.blocks)}


def place_groups(usable, footprint, module, groups, lattice_kind="ew", rules=BlockRules(), tilt_deg=None, values=None,
                 target_kwp=None, pair_gap=lo.EW_VALLEY_GAP_M, side_gap=None, **kw):
    """place_blocks once per roof group (layout.roof_groups), each on the group's own azimuth -> [Placement, ...].
    values(azimuth) -> that direction's sunlight field (None = no sunlight rules). Panels of two groups stay the lattice's
    row gap apart. target_kwp caps the roof, not each group: every group is placed in full, then the sunniest blocks of
    all of them are kept (cap_blocks). Join with layout.join_layouts(to_layout(p) for p in ...)."""
    tilt = (lo.EW_TILT_DEG if lattice_kind == "ew" else lo.TILT_DEG) if tilt_deg is None else tilt_deg
    lat = make_lattice(lattice_kind, module, tilt, pair_gap, side_gap)
    pls = [place_blocks(usable, footprint, module, lattice_kind, rules, tilt, g.azimuth_deg, pair_gap, side_gap,
                        values=values(g.azimuth_deg) if values else None, area=area, **kw)
           for g, area in zip(groups, lo.group_areas(groups, lat.row_gap))]
    if target_kwp is not None:
        every = Placement(lat, [], [{**b, "group": k} for k, pl in enumerate(pls) for b in pl.blocks], 0.0, (0, 0), 0.0)
        cap_blocks(every, module, target_kwp, *cells_needed(lat, module, rules))
        for k, pl in enumerate(pls):
            pl.blocks = [b for b in every.blocks if b["group"] == k]
            if pl.grids:
                pl.stats = _stats(pl, rules)
    return pls


def cap_blocks(pl, module, target_kwp, min_rows=1, min_cols=1, min_units=1):
    """Keep the sunniest blocks first and stop at target_kwp. A block that would pass the target loses its tail,
    then whole columns, then whole rows, while it still meets the block rules; otherwise it is skipped."""
    per_unit_kw = pl.lattice.panels_per_unit * module.wp / 1000
    left = target_kwp + 1e-9
    kept = []
    for b in sorted(pl.blocks, key=lambda b: (-b["share"], -b["units"])):
        if b["units"] * per_unit_kw <= left:
            kept.append(b)
            left -= b["units"] * per_unit_kw
            continue
        rows, cols = b["rows"], b["cols"]
        fit_cols = int(left // (rows * per_unit_kw))
        if fit_cols >= min_cols and rows * fit_cols >= min_units:
            kept.append({**b, "cols": fit_cols, "tail": [], "units": rows * fit_cols})
            left -= rows * fit_cols * per_unit_kw
            continue
        fit_rows = int(left // (cols * per_unit_kw))
        if fit_rows >= min_rows and fit_rows * cols >= min_units:
            kept.append({**b, "rows": fit_rows, "tail": [], "units": fit_rows * cols})
            left -= fit_rows * cols * per_unit_kw
    pl.blocks = kept
    return pl


def to_layout(pl, module, tilt_deg=None):
    """A layout.Layout of the placed panels: per-panel azimuths (EW halves face az and az + 180; South all az), cells (shared-grid
    blocks on the shared lattice's row/column numbers; own-offset blocks after them, so no block ever joins two
    grids), block_of = the block number of every panel."""
    lat = pl.lattice
    tilt = (lo.EW_TILT_DEG if lat.kind == "ew" else lo.TILT_DEG) if tilt_deg is None else tilt_deg
    panels, cells, azs, block_of = [], [], [], []
    g0 = pl.grids[0] if pl.grids else None
    ppu = lat.panels_per_unit
    base = ((g0.U.shape[0] + 4) * ppu) if g0 is not None else 0
    for n, b in enumerate(pl.blocks):
        if b["shared"] and g0 is not None:
            r0 = int(round((b["v0"] - g0.V[0, 0]) / lat.period_v))
            c0 = int(round((b["u0"] - g0.U[0, 0]) / lat.pitch_u))
            row_base = 0
        else:
            r0, c0, row_base = 0, 0, base
            base += (b["rows"] + 2 * (pl_tail_rows(b) + 2)) * ppu
        units = [(j, i) for j in range(b["rows"]) for i in range(b["cols"])] + list(b["tail"])
        lowest = min(j for j, _ in units)
        for j, i in units:
            u, v = b["u0"] + i * lat.pitch_u, b["v0"] + j * lat.period_v
            for h in range(ppu):
                p = box(u, v + h * lat.half_m, u + lat.long_m, v + (h + 1) * lat.half_m)
                panels.append(affinity.rotate(p, -pl.rot, origin=pl.centre))
                jj = (r0 + j) if b["shared"] else (j - lowest)
                cells.append((row_base + jj * ppu + h, c0 + i))
                azs.append(pl.az if h == 0 else (pl.az + 180.0) % 360)
                block_of.append(n)
    kind = "ew" if lat.kind == "ew" else "south"
    lay = lo.Layout(panels, pl.az, tilt, module, cells, azimuths=azs, kind=kind)
    lay.block_of = block_of
    lay.n_blocks = len(pl.blocks)
    return lay


def pl_tail_rows(b):
    return max([0] + [abs(j) if j < 0 else j - b["rows"] + 1 for j, _ in b["tail"]])
