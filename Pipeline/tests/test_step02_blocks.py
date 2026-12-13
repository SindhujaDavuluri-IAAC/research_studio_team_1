"""Block-first placement (step02_pv_capacity/blocks.py), offline on made-up roofs (30 Nov 2026)."""
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
from shapely import affinity
from shapely.geometry import box

from step02_pv_capacity import blocks as bk
from step02_pv_capacity import layout as lo

M540 = lo.get_module(540)        # 2.279 x 1.134 m
M420 = lo.get_module(420)        # 1.722 x 1.134 m
D = M540.short_m * math.cos(math.radians(lo.EW_TILT_DEG))   # 1.117 m: one half on the roof
PAIR = 2 * D                                                 # 2.234 m


def _place(usable, rules=bk.BlockRules(), module=M540, kind="ew", footprint=None, **kw):
    fp = footprint if footprint is not None else usable
    pl = bk.place_blocks(usable, fp, module, kind, rules, edge_tolerance=kw.pop("edge_tolerance", 0), **kw)
    return pl, bk.to_layout(pl, module)


def test_no_lone_half_rows_and_never_single_panels():
    # an L-shaped roof with a ragged edge: every East-West unit is a whole pair facing both ways
    roof = box(0, 0, 20, 9).union(box(0, 9, 7.3, 15.5))
    pl, lay = _place(roof)
    assert lay.count and lay.count % 2 == 0
    rows_by_col = Counter((j // 2, i, j % 2) for j, i in lay.cells)
    for (pair, col, half), n in rows_by_col.items():
        assert (pair, col, 1 - half) in rows_by_col                 # the other half of the pair is there too
    az = np.asarray(lay.panel_azimuths())
    assert (az == lay.azimuth_deg).sum() == (az != lay.azimuth_deg).sum()
    assert all(Counter(lay.block_of)[b] >= 2 for b in set(lay.block_of))   # no block of a single panel
    # south rows: whole rows, at least 2 panels per block
    pl, south = _place(roof, kind="south")
    assert south.kind == "south" and all(Counter(south.block_of)[b] >= 2 for b in set(south.block_of))


def test_blocks_share_one_grid():
    # two separate roof areas: both blocks sit on the same lattice (same row lines and column lines)
    roof = box(0, 0, 12, 6).union(box(16, 0.4, 28, 6.4))
    pl, lay = _place(roof, bk.BlockRules(own_offset_gain=None))
    assert lay.n_blocks == 2 and all(b["shared"] for b in pl.blocks)
    g = pl.grids[0]
    lat = pl.lattice
    v0 = {round((b["v0"] - g.V[0, 0]) / lat.period_v, 6) % 1 for b in pl.blocks}
    u0 = {round((b["u0"] - g.U[0, 0]) / lat.pitch_u, 6) % 1 for b in pl.blocks}
    assert v0 <= {0.0, 1.0} and u0 <= {0.0, 1.0}                     # every block starts on a lattice line


def test_own_offset_only_when_it_gains_a_full_row_or_column():
    # area a holds exactly 3 pairs (7.502 m) from v = 0, which fixes the shared grid. Area b starts 1.2 m higher with
    # 0.35 m spare: on the shared grid (rows at 2.634 and 5.268 m) it gets 2 pairs; on its own offset (tried every
    # 0.5 m: 1.5 m fits) it gets 3. With gain 1 it takes its own offset; with gain 5 it must stay on the shared grid.
    a = box(0, 0, 12, 3 * PAIR + 2 * 0.40)
    b = box(16, 1.2, 28, 1.2 + 3 * PAIR + 2 * 0.40 + 0.35)
    fp = box(-1, -1, 29, 11)                                 # building axis = x
    pl1, l1 = _place(a.union(b), bk.BlockRules(own_offset_gain=1), footprint=fp)
    pl5, l5 = _place(a.union(b), bk.BlockRules(own_offset_gain=5), footprint=fp)
    assert any(not b_["shared"] for b_ in pl1.blocks) and l1.count > l5.count
    assert all(b_["shared"] for b_ in pl5.blocks)


def test_block_rules_in_metres_mean_the_same_for_420_and_540():
    # a 6.0 m minimum length: 3 panels of 420 W (3 x 1.722 + 2 x 0.02 = 5.21 m) is too short, 4 (6.95 m) is enough;
    # 2 panels of 540 W (4.58 m) too short, 3 (6.88 m) enough. Both blocks end up at least 6.0 m long.
    rules = bk.BlockRules(min_length_m=6.0)
    for m, n_min in ((M420, 4), (M540, 3)):
        lat = bk.make_lattice("ew", m, lo.EW_TILT_DEG)
        assert bk.cells_needed(lat, m, rules)[1] == n_min
    strip = box(0, 0, 6.5, PAIR + 0.01)         # 6.5 m: holds 3 x 420 W (5.21 m) and 2 x 540 W (4.58 m), not more
    assert _place(strip, rules, M420)[1].count == 0 and _place(strip, rules, M540)[1].count == 0
    wide = box(0, 0, 7.2, PAIR + 0.01)
    for m in (M420, M540):
        lay = _place(wide, rules, m)[1]
        u = [affinity.rotate(p, 0).bounds for p in lay.panels]
        assert lay.count and max(b[2] for b in u) - min(b[0] for b in u) >= 6.0
    # the area rule counts m2 of panel surface: 20 m2 = 8 panels of 540 W (2.58 m2) or 11 of 420 W (1.95 m2)
    area = bk.BlockRules(min_area_m2=20.0)
    assert bk.cells_needed(bk.make_lattice("ew", M540, 10), M540, area)[2] * 2 == 8
    assert bk.cells_needed(bk.make_lattice("ew", M420, 10), M420, area)[2] * 2 == 12   # 6 pairs: 11 rounds up to whole pairs


def test_walkway_keeps_space_around_an_obstacle():
    roof = box(0, 0, 30, 20)
    usable = roof.difference(box(13, 8, 17, 12))              # a 4 x 4 m plant room in the middle
    _, lay0 = _place(usable, bk.BlockRules(), footprint=roof)
    _, lay1 = _place(usable, bk.BlockRules(walkway_m=1.0), footprint=roof)
    room = box(13, 8, 17, 12)
    assert min(p.distance(room) for p in lay1.panels) >= 1.0 - 1e-6
    assert min(p.distance(room) for p in lay0.panels) < 1.0 and lay1.count < lay0.count


def test_target_kwp_stops_at_the_cap():
    roof = box(0, 0, 30, 20)
    _, full = _place(roof)
    pl, capped = _place(roof, target_kwp=10.0)
    assert full.kwp > 10.0 and capped.kwp <= 10.0 + 1e-9
    assert capped.kwp > 10.0 - 2 * M540.wp / 1000 * 3          # within a few pairs of the cap, whole pairs only
    assert capped.count % 2 == 0


def test_the_layout_ignores_the_reference_file():
    # the answer key is for scoring only: no layout module mentions it, and placement takes no reference input
    root = Path(__file__).resolve().parents[1]
    for f in ("step02_pv_capacity/blocks.py", "step02_pv_capacity/layout.py", "step03_simulate_generation/shade_yield.py",
              "step03_simulate_generation/options.py", "step03_simulate_generation/yield_field.py"):
        text = (root / f).read_text(encoding="utf-8")
        assert "real_blocks_reference" not in text and "reference.geojson" not in text, f
    import inspect
    assert "reference" not in inspect.signature(bk.place_blocks).parameters
    from step03_simulate_generation.shade_yield import shade_yield
    assert inspect.signature(shade_yield).parameters["existing_panels"].default is None   # seeding off by default


def test_a_block_takes_its_own_small_shift_when_it_gains_a_column():
    # area a fixes the shared grid (its columns start at u = 0). Area b is 4 panels long + 6 cm (4 x 2.279 + 3 x 0.02
    # = 9.176 m) but starts 0.14 m off the shared columns, so on the shared grid it holds only 3 panels along. The
    # per-block shift search (every 5 cm) finds the 4th column: hand count 4 along x 2 pairs = 16 panels.
    L4 = 4 * M540.long_m + 3 * lo.EW_SIDE_GAP_M
    a = box(0, 0, 4 * M540.long_m + 3 * 0.02, 3 * PAIR + 2 * 0.40)          # 4 x 3 pairs, sets the grid
    b_u0 = 2 * (M540.long_m + 0.02) + 0.14 + 20.0                            # 0.14 m off a shared column, far away
    b = box(b_u0, 0, b_u0 + L4 + 0.06, 2 * PAIR + 0.40)                     # 6 cm spare: more than one 5 cm step
    fp = box(-1, -1, 45, 10)
    pl, lay = _place(a.union(b), bk.BlockRules(own_offset_gain=1), footprint=fp)
    sizes = sorted(Counter(lay.block_of).values())
    assert sizes == [16, 24]                                                  # 4 x 2 pairs and 4 x 3 pairs
    pl0, lay0 = _place(a.union(b), bk.BlockRules(own_offset_gain=None), footprint=fp)
    assert sorted(Counter(lay0.block_of).values()) == [12, 24]                # without the shift: 3 x 2 pairs


def test_skylights_and_plant_rooms_get_separate_walkways():
    roof = box(0, 0, 30, 20)
    sky, room = box(5, 8, 8, 12), box(20, 8, 24, 12)
    usable = roof.difference(sky).difference(room)
    tall = room.buffer(0.01)                                                  # LiDAR cells >= 1 m: only the plant room
    rules = bk.BlockRules(walkway_m=0.6, skylight_walkway_m=0.0)
    pl = bk.place_blocks(usable, roof, M540, "ew", rules, edge_tolerance=0, tall_cells=tall)
    lay = bk.to_layout(pl, M540)
    assert min(p.distance(room) for p in lay.panels) >= 0.6 - 1e-6
    assert min(p.distance(sky) for p in lay.panels) < 0.6                     # no walkway at the skylight
    pl3 = bk.place_blocks(usable, roof, M540, "ew", bk.BlockRules(walkway_m=0.6, skylight_walkway_m=0.3),
                          edge_tolerance=0, tall_cells=tall)
    assert min(p.distance(sky) for p in bk.to_layout(pl3, M540).panels) >= 0.3 - 1e-6


def test_min_length_is_two_panels_or_the_metres_whichever_is_shorter():
    # 4.5 m or 2 panels: 540 W needs 2 panels (4.58 m); 420 W also 2 panels (3.46 m < 4.5 m), not 3
    rules = bk.BlockRules(min_length_m=4.5, min_length_panels=2)
    for m in (M420, M540):
        assert bk.cells_needed(bk.make_lattice("ew", m, 10), m, rules)[1] == 2
    metres_only = bk.BlockRules(min_length_m=4.5)
    assert bk.cells_needed(bk.make_lattice("ew", M420, 10), M420, metres_only)[1] == 3
    strip = box(0, 0, 3.6, 3 * PAIR + 2 * 0.40)                               # 2 panels of 420 W wide, 3 pairs deep
    assert _place(strip, rules, M420)[1].count == 12 and _place(strip, metres_only, M420)[1].count == 0


def test_a_block_takes_a_tail_of_whole_pairs():
    # a 2-column strip of 5 pairs, plus room for one more pair at the end of the left column only (like the CEP9 NW
    # strip). With tail_rows 1 the block takes it (2 x 5 + 1 = 11 pairs = 22 panels, ONE block); without, 20.
    w2 = 2 * M540.long_m + lo.EW_SIDE_GAP_M
    deep5 = 5 * PAIR + 4 * 0.40
    strip = box(0, 0, w2, deep5).union(box(0, deep5, M540.long_m, deep5 + 0.40 + PAIR))
    rules = bk.BlockRules(min_area_m2=20.0, tail_rows=1)
    pl, lay = _place(strip, rules)
    assert lay.count == 22 and lay.n_blocks == 1 and len(pl.blocks[0]["tail"]) == 1
    assert _place(strip, bk.BlockRules(min_area_m2=20.0))[1].count == 20
    # the tail is whole pairs and continues a column of the block
    j, i = pl.blocks[0]["tail"][0]
    assert j in (-1, pl.blocks[0]["rows"]) and 0 <= i < pl.blocks[0]["cols"]


@pytest.mark.parametrize("roof", [box(0, 0, 20, 9).union(box(0, 9, 7.3, 15.5)),
                                  box(0, 0, 24, 14).difference(box(9.3, 4.1, 11.9, 7.7)),
                                  box(0, 0, 17, 11).union(affinity.rotate(box(17, 0, 26, 6), 4, origin=(17, 0)))])
@pytest.mark.parametrize("module", [M540, M420])
def test_own_offsets_never_cost_panels_overall(roof, module):
    """13 Dec 2026: a block on its own offset may cost panels elsewhere (CEM Bogatell 540 W Fill: 64 panels, 84 on the
    shared lattice only, fewer than Neat's 70). place_blocks keeps whichever of the two placements holds more panels,
    and a tie keeps the own offsets."""
    rules = bk.BlockRules(max_shade=0.4)                       # Fill the roof (options.FILL_RULES)
    count = lambda pl: sum(b["units"] for b in pl.blocks)
    kw = dict(edge_tolerance=0)
    own = bk._place_blocks(roof, roof, module, "ew", rules, **kw)
    shared = bk._place_blocks(roof, roof, module, "ew", bk.BlockRules(max_shade=0.4, own_offset_gain=None), **kw)
    got = bk.place_blocks(roof, roof, module, "ew", rules, **kw)
    assert count(got) == max(count(own), count(shared))
    if count(own) >= count(shared):
        assert [b["u0"] for b in got.blocks] == [b["u0"] for b in own.blocks]
