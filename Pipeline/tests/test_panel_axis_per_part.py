"""One panel axis per building part (10 Dec 2026): each group of panels is square to the part it sits on.

Invented roofs in metres; no internet and no data files.
"""
import json
import math

import numpy as np
import pytest
import shapely
from shapely import affinity
from shapely.geometry import box

from step01_select_host import catastro
from step02_pv_capacity import blocks as bk
from step02_pv_capacity import layout as lo
from step03_simulate_generation import options as op
from step03_simulate_generation import shade_yield as sy
from step09_publish_report.export_owner_data import owner_map

M540 = lo.CATALOGUE["cep9_540"]
WEST = box(0, 0, 20, 12)


def wing(deg):
    """A 20 x 12 m rectangle joined to WEST's east end at its lower corner and turned `deg` anticlockwise about it."""
    return affinity.rotate(box(20, 0, 40, 12), deg, origin=(20, 0)).difference(WEST)


def bearing(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360


def long_edge(panel):
    """Bearing of a panel's long side, mod 180."""
    c = list(panel.exterior.coords)
    sides = sorted(((math.dist(c[i], c[i + 1]), bearing(c[i], c[i + 1])) for i in range(4)), reverse=True)
    return sides[0][1] % 180


def off(a, b, turn=180):
    return abs((a - b + turn / 2) % turn - turn / 2)


def place(usable, footprint, groups, kind="ew", rules=bk.BlockRules(), **kw):
    pls = bk.place_groups(usable, footprint, M540, groups, kind, rules, **kw)
    return lo.join_layouts([bk.to_layout(p, M540) for p in pls])


@pytest.mark.parametrize("kind", ["ew", "south"])
def test_every_block_is_parallel_to_its_own_part(kind):
    parts = [WEST, wing(8)]
    roof = shapely.union_all(parts)
    groups = lo.roof_groups(parts, roof)
    assert len(groups) == 2
    assert off(groups[0].axis_deg, groups[1].axis_deg, 90) == pytest.approx(8, abs=0.01)
    lay = place(roof, roof, groups, kind)
    blocks = {}
    for panel, block, group in zip(lay.panels, lay.block_of, lay.group_of):
        blocks.setdefault(block, []).append((panel, group))
    assert len({g for b in blocks.values() for _, g in b}) == 2          # both parts carry panels
    for b in blocks.values():
        assert len({g for _, g in b}) == 1                                # no block belongs to both groups
        side = 90 if b[0][1] == [i for i, g in enumerate(groups) if g.polygon.intersects(WEST.centroid)][0] else 82
        assert all(off(long_edge(p), side) < 0.5 for p, _ in b)           # WEST's long side runs east, the wing's 8 deg off
    for part, other in ((parts[0], parts[1]), (parts[1], parts[0])):      # no panel crosses the joint
        assert all(p.intersection(other).area < 1e-6 for p in lay.panels if part.contains(p.centroid))
    # blocks of the two parts stay apart by the gap kept between two blocks of one part
    sides = [shapely.union_all([p for p, g in zip(lay.panels, lay.group_of) if g == k]) for k in (0, 1)]
    gap = lo.EW_VALLEY_GAP_M if kind == "ew" else lo.south_gap(lo.TILT_DEG, M540)
    assert sides[0].distance(sides[1]) >= gap - 1e-6


def test_fill_path_follows_the_parts_too():
    parts = [WEST, wing(8)]
    roof = shapely.union_all(parts)
    for mode in ("eastwest", "building"):
        lay = lo.lay_out_oriented(roof, roof, mode, module=M540, groups=lo.roof_groups(parts, roof))
        assert {round(off(long_edge(p), 90)) for p in lay.panels} == {0, 8}
        assert not any(p.intersection(parts[0]).area > 1e-6 and p.intersection(parts[1]).area > 1e-6 for p in lay.panels)
        # rows of the two groups are numbered apart, so the block finder never joins them
        rows = [{j for (j, _), g in zip(lay.cells, lay.group_of) if g == k} for k in (0, 1)]
        assert max(rows[0]) + 1 < min(rows[1])
        if mode == "eastwest":          # even rows still start the pairs
            facing = [g.azimuth_deg for g in lo.roof_groups(parts, roof)]
            assert all((j % 2 == 0) == (off(a, facing[g], 360) < 1)
                       for (j, _), g, a in zip(lay.cells, lay.group_of, lay.azimuths))


def test_parts_two_degrees_apart_are_one_group():
    parts = [WEST, wing(2)]
    groups = lo.roof_groups(parts, shapely.union_all(parts))
    assert [g.parts for g in groups] == [2]
    w = parts[1].area / (parts[0].area + parts[1].area)     # the area-weighted axis, about 1 deg
    assert off(groups[0].axis_deg, 90 - 2 * w, 90) < 0.25


def test_parts_that_do_not_touch_stay_apart():
    far = affinity.translate(WEST, 60, 0)
    groups = lo.roof_groups([WEST, far], shapely.union_all([WEST, far]))
    assert [g.parts for g in groups] == [1, 1]


def test_small_part_takes_its_neighbours_axis():
    small = affinity.rotate(box(20, 0, 25, 4), 20, origin=(20, 0)).difference(WEST)
    assert small.area < lo.SMALL_PART_M2
    groups = lo.roof_groups([WEST, small], shapely.union_all([WEST, small]))
    assert len(groups) == 1 and off(groups[0].axis_deg, 0, 90) < 1e-6
    # between two large parts: the one it shares the longer wall with
    up = affinity.rotate(box(0, 12, 20, 24), 10, origin=(0, 12)).difference(WEST)
    tile = box(-5, 6, 0, 10)            # 4 m of wall along WEST, none along `up`
    groups = lo.roof_groups([WEST, up, tile], shapely.union_all([WEST, up, tile]))
    home = next(g for g in groups if g.polygon.covers(tile.centroid))
    assert home.polygon.covers(WEST.centroid)


@pytest.mark.parametrize("deg", [0, 17, 45])
@pytest.mark.parametrize("parts", [[], "one"])
def test_single_part_roof_is_exactly_as_before(deg, parts):
    roof = affinity.rotate(box(0, 0, 18, 9), deg, origin=(0, 0))
    usable = roof.difference(roof.centroid.buffer(1))       # something to lay the panels around
    groups = lo.roof_groups([roof] if parts else [], roof)
    assert len(groups) == 1 and groups[0].azimuth_deg == lo.facing_azimuth(roof)
    for kind, rules in (("ew", bk.BlockRules()), ("south", bk.BlockRules()), ("ew", op.NEAT_RULES)):
        old = bk.to_layout(bk.place_blocks(usable, roof, M540, kind, rules), M540)       # as step 03 did until 10 Dec
        new = place(usable, roof, groups, kind, rules)
        assert new.count == old.count > 0 and new.azimuth_deg == old.azimuth_deg == lo.facing_azimuth(roof)
        assert [p.wkt for p in new.panels] == [p.wkt for p in old.panels]
        assert new.cells == old.cells and new.block_of == old.block_of and new.n_blocks == old.n_blocks
    old = lo.lay_out_ew(usable, roof, module=M540)
    new = lo.lay_out_oriented(usable, roof, "eastwest", module=M540, groups=groups)
    assert [p.wkt for p in new.panels] == [p.wkt for p in old.panels]


def test_south_layout_has_an_azimuth_for_every_panel():
    parts = [WEST, wing(8)]
    roof = shapely.union_all(parts)
    groups = lo.roof_groups(parts, roof)
    lay = place(roof, roof, groups, "south")
    assert lay.kind == "south" and len(lay.azimuths) == lay.count
    assert [groups[g].azimuth_deg for g in lay.group_of] == pytest.approx(list(lay.panel_azimuths()))
    assert len(set(lay.azimuths)) == 2
    counts = [lay.group_of.count(k) for k in (0, 1)]
    assert lay.azimuth_deg == groups[int(np.argmax(counts))].azimuth_deg      # headline: the group with most panels
    assert lay.subset(np.arange(lay.count) % 2 == 0).azimuths == lay.azimuths[::2]
    # the South tilt search: one tilt for the roof, every group on its own axis
    tilt, lays, _ = lo.south_tilt_table(roof, roof, lambda lay: lay.count, M540, (10, 20), groups=groups)
    assert tilt == 10 and all(len(set(x.azimuths)) == 2 for x in lays.values())


def test_south_rows_are_judged_by_direction_but_never_as_east_west_pairs():
    """A column of two South panels is not a back-to-back pair; weak panels are weak against their own direction."""
    cells = [(0, 0), (1, 0)] + [(10, c) for c in range(8)] + [(11, c) for c in range(8)]
    az = [180.0] * 2 + [100.0] * 16
    kwh = [1000.0] * 2 + [500.0] * 16
    keep, _, weak = op.all_options(cells, kwh, M540.area_m2, None, az, pairs=False)["neat"]
    assert not weak.any() and keep[2:].all() and not keep[:2].any()


def test_target_kwp_caps_the_roof_not_each_group():
    parts = [WEST, wing(8)]
    roof = shapely.union_all(parts)
    groups = lo.roof_groups(parts, roof)
    facing = groups[1].azimuth_deg
    # the second group is the sunny one: it must be kept whole before the other gets anything
    values = lambda az: (lambda x, y, a: (np.full(len(x), 1.0 if off(az, facing, 180) < 1 else 0.8), np.zeros(len(x))))
    full = place(roof, roof, groups, values=values)
    sunny = full.group_of.count(1)
    target = (sunny + 8) * M540.wp / 1000
    lay = place(roof, roof, groups, values=values, target_kwp=target)
    assert lay.group_of.count(1) == sunny and 0 < lay.group_of.count(0) <= 8
    assert lay.kwp <= target + 1e-9


def test_obstacles_are_found_on_the_whole_roof():
    """The other group's roof is not an obstacle, so no walkway is cut along the joint."""
    parts = [WEST, wing(8)]
    roof = shapely.union_all(parts)
    groups = lo.roof_groups(parts, roof)
    assert place(roof, roof, groups, rules=bk.BlockRules(walkway_m=3.0)).count == place(roof, roof, groups).count


def test_parts_are_cached_and_a_missing_reply_gives_one_axis(tmp_path, monkeypatch, capsys):
    x, y = 433000, 4583000
    here = lambda g: affinity.translate(g, x, y)
    fp = here(box(0, 0, 40, 12))
    rows = [{"id": "p1", "floors_above_ground": 3, "footprint": here(box(-5, 0, 20, 12))},
            {"id": "p2", "floors_above_ground": 1, "footprint": here(box(20, 0, 60, 12))},
            {"id": "p3", "floors_above_ground": 0, "footprint": here(box(39.95, 12, 41, 30))}]   # outside the roof
    calls = []
    monkeypatch.setattr(catastro, "buildings_for_refcat", lambda ref: calls.append(ref) or ([], rows))
    out = str(tmp_path / "roof")
    first = sy.roof_parts("REF", fp, out)
    assert [p.area for p in first] == pytest.approx([240, 240])       # cut to the footprint
    assert all(f["properties"]["refcat"] == "REF"
               for f in json.loads((tmp_path / "roof_parts.geojson").read_text(encoding="utf-8"))["features"])

    def down(ref):
        calls.append(ref)
        raise catastro.CatastroError("no answer")
    monkeypatch.setattr(catastro, "buildings_for_refcat", down)
    assert [p.area for p in sy.roof_parts("REF", fp, out)] == pytest.approx([240, 240]) and calls == ["REF"]  # the file
    assert sy.roof_parts("OTHER", fp, out) == []                      # another building's file is not used
    assert "WARNING: no Catastro parts for OTHER, one panel axis for the whole roof" in capsys.readouterr().out
    assert lo.roof_groups([], fp)[0].azimuth_deg == lo.facing_azimuth(fp)


def test_catastro_in_degrees_is_reprojected():
    from pyproj import Transformer
    back = Transformer.from_crs("EPSG:25831", "EPSG:4326", always_xy=True).transform
    part = affinity.translate(WEST, 433000, 4583000)
    lonlat = shapely.transform(part, lambda c: np.column_stack(back(c[:, 0], c[:, 1])))
    latlon = shapely.transform(lonlat, lambda c: c[:, ::-1])
    assert sy.to_utm(part) is part
    for g in (lonlat, latlon):
        assert sy.to_utm(g).symmetric_difference(part).area < 0.1


def test_yield_json_lists_the_parts():
    parts = [WEST, wing(8)]
    roof = shapely.union_all(parts)
    groups = lo.roof_groups(parts, roof)
    lay = place(roof, roof, groups)
    rows = sy.parts_summary(groups, lay)
    assert [set(r) for r in rows] == [{"group", "axis_deg", "facing_az_deg", "area_m2", "panels"}] * 2
    assert sum(r["panels"] for r in rows) == lay.count and all(r["panels"] for r in rows)


def test_website_names_the_halves_by_their_own_direction():
    """Two wings whose pairs start on opposite sides: 'half' 0 is the east-facing one on both."""
    c = [[433000, 4583000], [433002, 4583000], [433002, 4583001], [433000, 4583001]]
    v = {"panel_wp": 540, "option": "neat", "name": "Neat blocks", "panels": 4, "kwp": 2.16, "yearly_kwh": 1,
         "panel_list": [{"c": c, "k": 1, "az": az} for az in (135.4, 315.4, 217.3, 37.3)]}
    half = lambda m: [f["properties"]["half"] for f in m["layouts"]["540_neat"]["geojson"]["features"]]
    assert half(owner_map({"azimuth_deg": 135.4, "variants": [v]})) == [0, 1, 1, 0]
    for p in v["panel_list"]:
        del p["az"]                      # one axis: as before
    assert half(owner_map({"azimuth_deg": 135.4, "variants": [v]})) == [0, 1, 0, 1]
