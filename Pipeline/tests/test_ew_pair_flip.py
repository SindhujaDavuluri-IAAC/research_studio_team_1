"""Both ways of turning each roof group's panels are tested and the one with more energy is kept (11 Dec 2026).

Invented roofs in metres under an open sky, and the PVGIS typical year in data/weather; no internet.
"""
import json

import numpy as np
import pytest
import shapely
from shapely import affinity
from shapely.geometry import MultiPolygon, box, mapping

from step02_pv_capacity import blocks as bk
from step02_pv_capacity import layout as lo
from step02_pv_capacity import roof_source as rs
from step03_simulate_generation import options as op
from step03_simulate_generation import shade_yield as sy
from step03_simulate_generation.energy import yield_for_layout
from step03_simulate_generation.weather import DEFAULT_PATH, load_tmy

M540 = lo.CATALOGUE["cep9_540"]
LAT, LON = 41.4, 2.19
YEAR = load_tmy(DEFAULT_PATH)


def slab(length, depth, bearing, at=(0, 0)):
    """A length x depth m rectangle centred on `at`, its long side running along the compass bearing."""
    return affinity.translate(affinity.rotate(box(-length / 2, -depth / 2, length / 2, depth / 2), 90 - bearing, origin=(0, 0)), *at)


def beside(big, small):
    """small moved east until it stands 2 m clear of big: two roof groups that do not touch, too far apart for the strip
    of roof the larger one may also use (layout.GROUP_REACH_M) to cut the small one's corner off."""
    while big.distance(small) < 2:
        small = affinity.translate(small, 0.1, 0)
    return small


def off(a, b, turn=180):
    return abs((a - b + turn / 2) % turn - turn / 2)


def panels_by_group(usable, groups, kind="ew", rules=op.NEAT_RULES):
    pls = bk.place_groups(usable, usable, M540, groups, kind, rules)
    return lo.join_layouts([bk.to_layout(p, M540) for p in pls])


def measure(usable, kind="ew"):
    """What choose_facings asks step 03 for: every group's panels and yearly kWh, 540 W neat, here under an open sky."""
    def of(groups):
        lay = panels_by_group(usable, groups, kind)
        kwh = yield_for_layout(lay, np.zeros((lay.count, 36)), YEAR, LAT, LON)[0]
        return [(lay.group_of.count(k), sum(e for e, g in zip(kwh, lay.group_of) if g == k)) for k in range(len(groups))]
    return of


# ---- the two directions -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["ew", "south"])
@pytest.mark.parametrize("axis", [0, 0.8, 30, 44, 46.1, 89.6])
def test_candidates_are_square_to_the_edges_and_never_face_north(kind, axis):
    a, b = lo.facing_candidates(axis, kind)
    assert a == lo.facing_from_axis(axis)                           # the direction used until 11 Dec comes first
    assert off(a, b) == pytest.approx(90)                           # and the other is a quarter turn from it
    assert all(off(x, axis, 90) < 1e-9 and abs(x - 180) <= 90 for x in (a, b))


def test_south_candidates_for_a_45_degree_axis():
    assert sorted(lo.facing_candidates(45, "south")) == [135, 225]   # never 315 or 45


def test_unknown_kind_is_refused():
    with pytest.raises(ValueError):
        lo.facing_candidates(45, "north")


# ---- the choice ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("bearing, along", [(45, 135), (135, 225)])
def test_strip_takes_the_rows_that_run_along_it(bearing, along):
    """40 x 8 m at 45 deg: both directions are equally close to south, but only one puts the rows along the strip."""
    strip = slab(40, 8, bearing)
    group = lo.RoofGroup(strip, 45.0, 135.0)
    got, facings = sy.choose_facings([group], "ew", measure(strip))
    tested = {t["az"]: t for t in facings[0]["facing_tested"]}
    assert set(tested) == {135.0, 225.0}
    across = 360 - along
    assert tested[along]["panels"] > tested[across]["panels"]
    assert tested[along]["kwh"] > tested[across]["kwh"] * (1 + sy.FACING_TIE)
    assert got[0].azimuth_deg == facings[0]["facing_chosen"] == along and facings[0]["reason"] == "more kWh"


def test_square_beside_a_large_part_runs_the_same_way():
    """Axes of 44 and 46 deg: "closest to south" turned their panels 90 deg from each other. The square makes as much
    energy either way, so it follows the large part."""
    large = slab(40, 16, 46)
    square = beside(large, slab(12, 12, 44, (25, 0)))
    roof = shapely.union_all([large, square])
    groups = lo.roof_groups([square, large], roof)
    assert [round(g.axis_deg) for g in groups] == [46, 44]              # largest first
    assert off(groups[0].azimuth_deg, groups[1].azimuth_deg) == pytest.approx(88, abs=0.1)        # the bug
    got, facings = sy.choose_facings(groups, "ew", measure(roof))
    a, b = (t["kwh"] for t in facings[1]["facing_tested"])
    assert a > 0 and abs(a - b) <= sy.FACING_TIE * max(a, b)
    assert facings[1]["reason"] == "tie: matches largest group"
    assert off(got[0].azimuth_deg, got[1].azimuth_deg) < 3
    assert [g.azimuth_deg for g in got] == pytest.approx([f["facing_chosen"] for f in facings], abs=0.06)


def two(axis, kwh):
    """choose_facings on a large group (axis 46, clearly best facing 136) and a small one on `axis` making kwh = (now,
    turned): no panels are placed."""
    groups = [lo.RoofGroup(box(0, 0, 30, 30), 46, lo.facing_from_axis(46)),
              lo.RoofGroup(box(40, 0, 50, 10), axis, lo.facing_from_axis(axis))]
    now = [g.azimuth_deg for g in groups]
    fake = lambda gs: [(100, 50_000.0 if gs[0].azimuth_deg == now[0] else 40_000.0),
                       (20, kwh[0] if gs[1].azimuth_deg == now[1] else kwh[1])]
    got, facings = sy.choose_facings(groups, "ew", fake)
    return now[1], got[1].azimuth_deg, facings[1]["reason"]


@pytest.mark.parametrize("axis, kwh, turns, reason", [
    (44, (10_000, 10_090), True, "tie: matches largest group"),       # 0.9% apart: a tie
    (44, (10_090, 10_000), True, "tie: matches largest group"),       # whichever of the two is ahead
    (46, (10_000, 10_090), False, "tie: matches largest group"),      # it already runs the same way
    (44, (0, 0), True, "tie: matches largest group"),                 # no neat block fits: still the same way
    (44, (10_200, 10_000), False, "more kWh"),                        # 2% apart: energy decides
    (46, (10_000, 10_200), True, "more kWh"),
    (0.8, (10_000, 10_000), False, "tie: kept"),                      # about 45 deg off either way: nothing changes
])
def test_tie_rule(axis, kwh, turns, reason):
    now, got, why = two(axis, kwh)
    assert why == reason and off(now, got) == pytest.approx(90 if turns else 0)


def test_largest_group_on_a_tie_stays_as_it_is():
    group = lo.RoofGroup(box(0, 0, 10, 10), 46, 136)
    got, facings = sy.choose_facings([group], "south", lambda gs: [(8, 5000.0)])
    assert got == [group] and facings[0]["reason"] == "tie: kept" and facings[0]["facing_chosen"] == 136


# ---- step 03 from end to end --------------------------------------------------------------------------------------

@pytest.fixture
def step03(tmp_path, monkeypatch):
    """shade_yield on a strip (40 x 8 m, its rows must be turned 90 deg to run along it) and a square beside it."""
    home = (433000, 4583000)
    strip = slab(40, 8, 135, home)
    square = beside(strip, slab(10, 10, 44, home))
    roof = MultiPolygon([strip, square])

    class Record:
        refcat, catastro_address, query, lat, lon = "0000000DF0000A", "CL TEST 1", "test", LAT, LON
    monkeypatch.setattr(sy, "find_building", lambda *a, **k: (Record(), roof))
    monkeypatch.setattr(sy, "roof_parts", lambda *a: [strip, square])
    monkeypatch.setattr(sy, "roof_reading", lambda fp, *a: (rs.flat_roof(fp, 0), rs.PVGIS_ONLY, []))
    monkeypatch.setattr(rs, "pvgis_horizon", lambda *a: np.zeros(36))
    usable = tmp_path / "roof_usable.geojson"
    usable.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": mapping(roof), "properties": {}}]}), encoding="utf-8")

    def run(**kw):
        return sy.shade_yield(str(tmp_path), "test", usable_path=str(usable), out=str(tmp_path / "roof"), panel_wp=540,
                              layout_option="neat", compare_wp=[420, 540], **kw)
    return run, (strip, square)


@pytest.mark.parametrize("kw", [{"orient": "eastwest"}, {"south_tilts": [10]}], ids=["east-west", "south"])
def test_every_layout_and_panel_type_of_a_group_faces_the_same_way(step03, kw):
    run, polygons = step03
    y = run(**kw)
    assert [p["facing_chosen"] for p in y["parts"]] == [225, 224]       # 135 and 224 by "closest to south"
    if "orient" in kw:
        assert [p["reason"] for p in y["parts"]] == ["more kWh", "tie: matches largest group"]
    assert len(y["variants"]) == 4
    for v in y["variants"]:
        for part, polygon in zip(y["parts"], polygons):
            faces = {p["az"] for p in v["panel_list"] if polygon.buffer(0.3).contains(shapely.Point(p["x"], p["y"]))}
            first = part["facing_chosen"]
            assert faces == ({first, (first + 180) % 360} if "orient" in kw else {first}), (v["panel_wp"], v["option"])
    for part in y["parts"]:
        assert set(part) == {"group", "axis_deg", "facing_az_deg", "area_m2", "panels", "facing_tested", "facing_chosen",
                             "reason"}
        assert part["facing_az_deg"] == part["facing_chosen"]
        won = next(t for t in part["facing_tested"] if t["az"] == part["facing_chosen"])
        assert won["panels"] == part["panels"] > 0                      # the test placed what the main layout shows
    assert json.loads(json.dumps(y["parts"])) == y["parts"]
