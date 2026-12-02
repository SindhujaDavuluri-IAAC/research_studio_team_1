"""East-West layout, per-panel azimuths, one-deep rows and per-direction cut-off (offline, made-up roofs)."""
import math
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import box

from step02_pv_capacity import layout as lo
from step03_simulate_generation import options as op
from step03_simulate_generation.energy import plane_of_array

MOD = lo.get_module(540)                                       # 2.279 x 1.134 m
DEPTH = MOD.short_m * math.cos(math.radians(lo.EW_TILT_DEG))   # 1.117 m on the roof


def test_pairs_touch_at_the_ridge_and_a_gap_follows_every_pair():
    off = lo.ew_row_offsets(DEPTH, 10.0)
    assert off[1] - off[0] == pytest.approx(DEPTH + lo.EW_RIDGE_GAP_M)            # halves of a pair: no gap
    assert lo.EW_RIDGE_GAP_M == 0.0
    assert off[2] - off[1] == pytest.approx(DEPTH + lo.EW_VALLEY_GAP_M)           # maintenance gap after the pair
    assert off[3] - off[2] == pytest.approx(DEPTH)                                # next pair: no gap again
    gaps = np.diff(off) - DEPTH
    assert np.allclose(gaps[1::2], lo.EW_VALLEY_GAP_M) and np.allclose(gaps[0::2], 0.0)


def test_panel_count_on_a_made_up_rectangle_matches_a_hand_count():
    # 4 panels along a row: 4 x 2.279 + 3 x 0.02 = 9.176 m; 2 pairs across: 2 x 2.234 + 0.40 = 4.868 m
    along = 4 * MOD.long_m + 3 * lo.EW_SIDE_GAP_M
    across = 4 * DEPTH + lo.EW_VALLEY_GAP_M
    roof = box(0, 0, along + 0.3, across + 0.3)                # 0.3 m spare: the search moves in 0.25 m steps
    lay = lo.lay_out_ew(roof, roof, module=MOD, edge_tolerance=0)
    assert lay.kind == "ew" and lay.count == 16                # hand count: 4 per row x 4 half-rows
    az = np.array(lay.azimuths)
    assert lay.azimuth_deg == pytest.approx(180.0)             # long edge east-west: halves face south and north
    assert sorted(set(np.round(az, 1))) == [0.0, 180.0] and (az == 180.0).sum() == 8
    # south rows with shade gaps fit fewer on the same roof
    assert lo.lay_out(roof, roof, module=MOD).count < lay.count


def test_both_halves_use_their_own_azimuth_in_the_yield():
    weather = SimpleNamespace(dni=np.array([700.0, 700.0]), dhi=np.array([100.0, 100.0]), ghi=np.array([500.0, 500.0]))
    elev, sun_az = np.array([30.0, 30.0]), np.array([100.0, 260.0])                  # morning sun east, afternoon west
    poa = plane_of_array(weather, elev, sun_az, np.ones((2, 2)), np.ones(2), 10.0, [90.0, 270.0])
    assert poa.shape == (2, 2)
    assert poa[0, 0] > poa[1, 0] and poa[1, 1] > poa[0, 1]     # the east half wins in the morning, the west half after
    one = plane_of_array(weather, elev, sun_az, np.ones((2, 2)), np.ones(2), 10.0, 90.0)
    assert np.allclose(one[0], poa[0])                         # a single azimuth still works as before


def test_one_deep_rows_count_as_blocks_only_when_asked():
    cells = [(0, i) for i in range(5)]                          # a single row of 5 good panels
    kwh = np.full(5, 700.0)
    neat = next(o for o in op.OPTIONS if o["id"] == "neat")
    assert op.classify(cells, kwh, neat, MOD.area_m2)[0].sum() == 0
    assert op.classify(cells, kwh, neat, MOD.area_m2, one_deep_min=4)[0].sum() == 5
    assert op.classify(cells[:3], kwh[:3], neat, MOD.area_m2, one_deep_min=4)[0].sum() == 0   # 3 < 4


def test_each_ew_half_is_judged_against_its_own_direction():
    cells = [(j, i) for j in range(2) for i in range(4)]      # one pair, 4 long
    kwh = np.array([760.0] * 4 + [690.0] * 4)                 # the half facing away makes 9% less
    az = [218.5] * 4 + [38.5] * 4
    strict = op.make_options(neat_min_share=0.93)[1]         # a 93% cut-off (legacy neat rule, stricter)
    assert op.classify(cells, kwh, strict, MOD.area_m2)[0].sum() == 0               # one roof-wide p90: weak half
    assert op.classify(cells, kwh, strict, MOD.area_m2, azimuths=az)[0].sum() == 8  # per direction: a 2 x 4 block


def test_the_case_file_sets_the_layout_default():
    from step03_simulate_generation.shade_yield import case_layout_defaults
    assert case_layout_defaults("cep9") == {"orient": "eastwest", "one_deep_rows": 4}
    assert case_layout_defaults("a160") == {}


# ---- general packing rules of 30 Nov 2026 -------------------------------------------------------------

def _rows_across(lay):
    """Distinct start positions of the half-rows across the roof (local v = y here: the halves face 180/0)."""
    return sorted({round(p.bounds[1], 3) for p in lay.panels})


def test_ew_pair_has_no_inner_gap_and_the_pair_gap_is_a_parameter():
    assert lo.EW_RIDGE_GAP_M == 0.0 and lo.EW_VALLEY_GAP_M == 0.40 and lo.EW_SIDE_GAP_M == 0.02
    roof = box(0, 0, 2 * MOD.long_m + 0.5, 4 * DEPTH + 0.60 + 0.01)   # 2 pairs with a 0.60 m gap, 1 cm spare
    for gap in (0.40, 0.60):
        lay = lo.lay_out_ew(roof, roof, module=MOD, edge_tolerance=0, valley_gap=gap)
        v = np.diff(_rows_across(lay))
        assert lay.count == 8                                          # 2 per row x 4 half-rows
        assert v[0] == pytest.approx(DEPTH, abs=1e-3)                  # halves of a pair touch: no inner gap
        assert v[1] == pytest.approx(DEPTH + gap, abs=1e-3)            # the pair gap is the parameter
        assert v[2] == pytest.approx(DEPTH, abs=1e-3)
    # a 0.80 m gap no longer fits two pairs on this roof: 1 whole pair (4 panels) + a lone half-row (2) is left
    wide = lo.lay_out_ew(roof, roof, module=MOD, edge_tolerance=0, valley_gap=0.80)
    assert wide.count == 6 and lo.whole_pairs(wide.cells) == 2


def test_side_gap_is_a_parameter():
    roof = box(0, 0, 4 * MOD.long_m + 3 * 0.02 + 0.01, 2 * DEPTH + 0.01)   # 4 panels at 2 cm, not at 5 cm
    assert lo.lay_out_ew(roof, roof, module=MOD, edge_tolerance=0).count == 8
    assert lo.lay_out_ew(roof, roof, module=MOD, side_gap=0.05, edge_tolerance=0).count == 6


def test_a_column_of_whole_pairs_is_kept_by_the_neat_rule():
    neat = next(o for o in op.OPTIONS if o["id"] == "neat")
    cells = [(j, 0) for j in range(10)]                     # 1 panel along the row x 5 back-to-back pairs
    kwh = np.full(10, 700.0)
    az = [219.0 if j % 2 == 0 else 39.0 for j in range(10)]
    assert op.classify(cells, kwh, neat, MOD.area_m2, azimuths=az)[0].sum() == 10    # East-West: a pair is 2 wide
    assert op.classify(cells, kwh, neat, MOD.area_m2)[0].sum() == 0                  # south rows: still a 1-wide strip
    # a 2 x 10 strip (2 along x 5 pairs) is kept too, and no lone half: rows 1-4 = half, pair, half -> only the pair
    two = [(j, i) for j in range(10) for i in range(2)]
    assert op.classify(two, np.full(20, 700.0), neat, MOD.area_m2,
                       azimuths=[219.0 if j % 2 == 0 else 39.0 for j, _ in two])[0].sum() == 20
    odd = [(j, 0) for j in range(1, 5)]
    keep = op.classify(odd, np.full(4, 700.0), neat, MOD.area_m2, azimuths=[39.0, 219.0, 39.0, 219.0])[0]
    assert keep.sum() == 0                                  # 1 pair (2 panels, 5.2 m2) < the 2 x 2 minimum of 4 panels


def test_with_setback_0_a_panel_can_touch_the_good_zone_edge():
    from step02_pv_capacity.lidar_roof import usable_mask
    roof = np.zeros((20, 20), bool)
    roof[2:18, 2:18] = True
    u = usable_mask(roof, roof.copy(), np.zeros_like(roof), res=0.5)          # defaults: setback 0, clearance 0
    assert u[2, 2] and u[17, 17] and u.sum() == roof.sum()                    # the edge cells are usable
    assert not usable_mask(roof, roof.copy(), np.zeros_like(roof), res=0.5, edge_setback=1.0)[2, 2]
    # and the layout puts a panel flush against the zone's edge
    zone = box(0, 0, 3 * MOD.long_m + 2 * 0.02, 2 * DEPTH)                    # exactly 3 along x 1 pair, no spare
    lay = lo.lay_out_ew(zone, zone, module=MOD, edge_tolerance=0)
    assert lay.count == 6
    minx, miny, maxx, maxy = np.array([p.bounds for p in lay.panels]).T
    assert minx.min() == pytest.approx(0, abs=1e-6) and maxy.max() == pytest.approx(zone.bounds[3], abs=1e-6)


def test_offset_search_finds_an_extra_row_on_a_made_up_rectangle():
    # Hand count. Main rectangle: 3 panels along (3 x 2.279 + 2 x 0.02 = 6.877 m) x 3 pairs across
    # (3 x 2.234 + 2 x 0.40 = 7.501 m), plus 3 cm spare, starting 0.13 m above a small 0.5 x 0.2 m sliver
    # that sets the bottom of the zone's bounding box. The pairs only fit when the grid starts between
    # 0.13 and 0.16 m: 0.05 m steps find 0.15 (3 pairs x 3 = 18 panels); 0.25 m steps (the old search)
    # only try 0 and 0.25 and lose a half-row.
    w = 3 * MOD.long_m + 2 * 0.02 + 0.03
    h = 3 * 2 * DEPTH + 2 * 0.40 + 0.03
    zone = box(0, 0.13, w, 0.13 + h).union(box(6.0, 0.0, 6.5, 0.2))
    new = lo.lay_out_ew(zone, zone, module=MOD, edge_tolerance=0)
    old = lo.lay_out_ew(zone, zone, module=MOD, shift_step=0.25, edge_tolerance=0)
    assert new.count == 18 and lo.whole_pairs(new.cells) == 9
    assert old.count == 15 and lo.whole_pairs(old.cells) == 6               # 2 pairs + 1 half-row per column


def test_rotated_roof_panels_run_parallel_to_its_long_edge():
    # a 30 x 12 m rectangle roof turned 35 deg anticlockwise: its long edge points 35 deg from map east,
    # i.e. azimuth 90 - 35 = 55 deg (and 235). The halves must face square to it: 145 and 325 deg
    # (145 is the one closer to south), never 90/270 or the long-edge direction.
    from shapely import affinity
    roof = affinity.rotate(box(0, 0, 30, 12), 35, origin=(0, 0))
    lay = lo.lay_out_ew(roof, roof, module=MOD, edge_tolerance=0)
    assert lay.kind == "ew"
    for p in lay.panels:
        ring = np.asarray(p.exterior.coords)[:5]
        edges = np.diff(ring, axis=0)
        lengths = np.hypot(edges[:, 0], edges[:, 1])
        long_edge = edges[np.argmax(lengths)]
        angle = math.degrees(math.atan2(long_edge[1], long_edge[0])) % 180
        assert angle == pytest.approx(35.0, abs=0.01)                       # long side parallel to the roof's long edge
        assert lengths.max() == pytest.approx(MOD.long_m, abs=1e-6)
    az = np.round(lay.panel_azimuths(), 3)
    assert set(az) == {145.0, 325.0}                                       # each half faces square to the long axis
    # hand count: 13 panels along the 30 m (13 x 2.279 + 12 x 0.02 = 29.87 m); across the 12 m, 4 pairs + 1 lone
    # half-row (4 x 2.234 + 4 x 0.40 + 1.117 = 11.65 m) = 9 half-rows: 5 facing 145 deg, 4 facing 325 deg
    assert lay.count == 117 and lo.whole_pairs(lay.cells) == 52
    assert (az == 145.0).sum() == 65 and (az == 325.0).sum() == 52
    assert lay.azimuth_deg == pytest.approx(145.0)
    # and the yield model gets those real azimuths, not 90/270
    weather = SimpleNamespace(dni=np.array([800.0]), dhi=np.array([100.0]), ghi=np.array([600.0]))
    poa = plane_of_array(weather, np.array([40.0]), np.array([145.0]), np.ones((lay.count, 1)), np.ones(lay.count),
                         lay.tilt_deg, lay.panel_azimuths())
    assert poa[az == 145.0, 0].min() > poa[az == 325.0, 0].max()           # sun from 145 deg: that half gets more


# ---- real panels prove the space: edge tolerance and existing-panel rectangles (30 Nov 2026) --------------

def _raster_zone(shape_):
    """The good zone as step 02 builds it: 0.5 m LiDAR cells whose centre is on the roof, joined by their EDGES."""
    from step02_pv_capacity.grid import Grid
    g = Grid.around(shape_, 0.5)
    return g.cells_to_polygon(g.mask(shape_))


def test_a_strip_exactly_two_540w_pairs_wide_gets_two_pairs():
    # hand count: across, 2 pairs = 4 x 1.117 + 0.40 = 4.868 m exactly; along 12 m, 5 panels (5 x 2.279 + 4 x 0.02
    # = 11.475 m) -> 4 half-rows x 5 = 20 panels. The strip is turned 35 deg, so its LiDAR cells form a staircase.
    from shapely import affinity
    width = 4 * DEPTH + lo.EW_VALLEY_GAP_M
    strip = affinity.rotate(box(0, 0, 12.0, width), 35, origin=(0, 0))
    zone = _raster_zone(strip)
    lay = lo.lay_out_ew(zone, strip, module=MOD)                       # default: half-cell tolerance
    assert lo.EDGE_TOLERANCE_M == pytest.approx(0.25)
    assert lay.count == 20 and lo.whole_pairs(lay.cells) == 10 and len({j for j, _ in lay.cells}) == 4
    strict = lo.lay_out_ew(zone, strip, module=MOD, edge_tolerance=0)   # panels fully inside the cells
    assert strict.count == 14 and len({j for j, _ in strict.cells}) == 3   # the staircase costs a half-row


def test_existing_panel_rectangles_are_usable():
    from shapely import affinity
    from step02_pv_capacity.read_roof import merge_existing
    # step 02: the rectangles are merged into the good zone (roof treated as empty)
    good = box(0, 0, 10, 10)
    real = [[[12, 0], [20, 0], [20, 3], [12, 3], [12, 0]]]
    merged = merge_existing(good, real)
    assert merged.area == pytest.approx(100 + 24) and merged.contains(box(12.1, 0.1, 19.9, 2.9))
    assert merge_existing(None, real).area == pytest.approx(24)
    # step 03: a real rectangle exactly 3 x 540 W along and 1 pair across (6.877 x 2.234 m), turned 35 deg, NOT in
    # the LiDAR zone at all (e.g. the tilted panels read as rough): seeding fills it with its own grid -> 6 panels.
    rect = affinity.rotate(box(0, 0, 3 * MOD.long_m + 2 * lo.EW_SIDE_GAP_M, 2 * DEPTH), 35, origin=(0, 0))
    footprint = affinity.rotate(box(-5, -5, 25, 15), 35, origin=(0, 0))
    lay = lo.lay_out_ew(None, footprint, module=MOD, seeds=[rect])
    assert lay.count == 6 and lo.whole_pairs(lay.cells) == 3
    assert all(rect.buffer(lo.EDGE_TOLERANCE_M + 1e-6, join_style="mitre").contains(p) for p in lay.panels)
    # with a zone around it as well, the seed is filled first and the rest keeps the 0.40 m gap from it
    zone = affinity.rotate(box(-3, -3, 12, 6), 35, origin=(0, 0))
    both = lo.lay_out_ew(zone, footprint, module=MOD, seeds=[rect])
    seed_panels = [p for p in both.panels if rect.buffer(lo.EDGE_TOLERANCE_M + 1e-6, join_style="mitre").contains(p)]
    assert len(seed_panels) == 6
    others = [p for p in both.panels if p not in seed_panels]
    assert others and min(p.distance(q) for p in others for q in seed_panels) >= lo.SEED_GAP_M - 1e-3
    # the seed's rows and the rest's rows never share a row number (no block across two grids)
    rows_seed = {j for (j, _), p in zip(both.cells, both.panels) if p in seed_panels}
    rows_rest = {j for (j, _), p in zip(both.cells, both.panels) if p not in seed_panels}
    assert not rows_seed & rows_rest and min(rows_rest) % 2 == 0


def test_step03_finds_the_existing_rectangles_next_to_the_usable_file(tmp_path):
    import json
    from step03_simulate_generation.shade_yield import existing_rectangles
    stem = tmp_path / "roof"
    fc = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {},
          "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [4, 0], [4, 2], [0, 2], [0, 0]]]}}]}
    (tmp_path / "roof_existing_panels.geojson").write_text(json.dumps(fc))
    for state, n in (("empty", 1), ("existing", 0)):
        (tmp_path / "roof.json").write_text(json.dumps({"roof": {"roof_state": state}}))
        assert len(existing_rectangles(f"{stem}_usable.geojson")) == n   # kept panels are not usable space
