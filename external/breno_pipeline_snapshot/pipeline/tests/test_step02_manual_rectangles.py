"""Step 02 hand-checked corrections (offline): Breno's visual check of the Institut photo, 30 Nov 2026."""
import json
from pathlib import Path

from shapely.geometry import Polygon

from step02_pv_capacity import existing_panels as ep
from step02_pv_capacity.layout import get_module

INSTITUT = "3241428DF3834A"
# the 27 Nov rectangles 2, 4 and 7 as step 02 found them (EPSG:25831), and strip 5 (unchanged)
OLD2 = [[433130.36, 4583942.98], [433123.11, 4583948.75], [433120.0, 4583944.83], [433127.25, 4583939.06], [433130.36, 4583942.98]]
OLD4 = [[433134.9, 4583945.62], [433133.12, 4583947.04], [433126.77, 4583939.06], [433128.56, 4583937.64], [433134.9, 4583945.62]]
OLD7 = [[433128.62, 4583951.84], [433127.21, 4583952.96], [433124.78, 4583949.91], [433126.19, 4583948.78], [433128.62, 4583951.84]]
STRIP5 = [[433136.92, 4583954.79], [433138.04, 4583956.19], [433131.54, 4583961.36], [433130.42, 4583959.95], [433136.92, 4583954.79]]


def _r(corners, panels, area=None):
    return {"corners": corners, "panels_estimate": panels, "area_m2": area or round(Polygon(corners).area, 1)}


def test_manual_file_has_rectangle_2_and_three_skylights_with_a_source():
    m = ep.load_manual(INSTITUT)
    assert sorted((x["kind"], x["name"]) for x in m) == [("panels", "2"), ("skylight", "A"), ("skylight", "B"), ("skylight", "C")]
    assert all("Breno, visual check of the ICGC aerial photo, 30 Nov 2026" in x["source"] for x in m)
    assert ep.load_manual("3241427DF3834A") == []          # other plots are untouched


def test_new_rectangle_2_is_5_whole_panels_long_and_keeps_its_width():
    two = next(x for x in ep.load_manual(INSTITUT) if x["kind"] == "panels")
    r = ep.manual_panel_rect(two)
    pu, pv = ep.pitches(get_module(540))                    # 2.329 m along the row
    assert r["panels_estimate"] == 20 and r["panels_per_row"] == 5 and r["rows"] == 4
    assert abs(r["length_m"] - (5 * pu - 0.05)) < 0.02      # 11.59 m
    assert abs(r["width_m"] - 5.01) < 0.02                  # same width as the 27 Nov rectangle 2
    # same north-west edge as before: two corners unchanged
    assert two["corners"][1] == OLD2[1] and two["corners"][2] == OLD2[2]


def test_apply_manual_replaces_2_and_4_keeps_5_and_turns_7_into_a_skylight():
    kept = [_r(OLD2, 16), _r(STRIP5, 5)]
    dropped = [_r(OLD4, 8), _r(OLD7, 2)]
    rects, drop, superseded, obstacles = ep.apply_manual(kept, dropped, ep.load_manual(INSTITUT))
    assert sorted(r["panels_estimate"] for r in rects) == [5, 20]
    assert drop == []
    assert sorted(r["panels_estimate"] for r in superseded) == [2, 8, 16]
    assert [o["name"] for o in obstacles] == ["A", "B", "C"]
    assert round(sum(o["area_m2"] for o in obstacles), 1) == 29.2


def test_apply_manual_without_shapes_changes_nothing():
    kept, dropped = [_r(OLD2, 16)], [_r(OLD4, 8)]
    assert ep.apply_manual(kept, dropped, []) == (kept, dropped, [], [])


def test_saved_roof_reading_matches_the_check():
    path = Path("data/roof/cep9_yellow.json")
    if not path.exists():                                   # data/ is not in git
        return
    roof = json.loads(path.read_text(encoding="utf-8"))["roof"]
    assert roof["existing_panels_estimate"] == 95            # 60 + 20 + 10 + 5
    assert sorted(r["panels_estimate"] for r in roof["existing_panel_rectangles"]) == [5, 10, 20, 60]
    assert [o["name"] for o in roof["manual_obstacles"]] == ["A", "B", "C"]


def test_website_gets_the_skylights(tmp_path):
    from step09_publish_report.export_site_data import actual_variant
    from step09_publish_report.update_roof import refresh_actual_blocks
    actual = tmp_path / "actual.json"
    actual.write_text(json.dumps({"panels": 108, "panel_wp": 540, "kwp": 58.32, "yearly_kwh": 73750, "source": "test"}), encoding="utf-8")
    crs = {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::25831"}}
    feat = lambda c, p: {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [c]}, "properties": p}
    rect = tmp_path / "rect.geojson"
    rect.write_text(json.dumps({"type": "FeatureCollection", "crs": crs, "features": [feat(STRIP5, {"panels_estimate": 5})]}))
    obst = tmp_path / "obst.geojson"
    obst.write_text(json.dumps({"type": "FeatureCollection", "crs": crs,
                                "features": [feat(OLD7, {"kind": "skylight", "name": "C", "what": "skylight: old rectangle 7"})]}))
    assert refresh_actual_blocks(actual, rect, obstacles_geojson=obst) == 1
    v = actual_variant(json.loads(actual.read_text(encoding="utf-8")), [])
    assert v["obstacles"][0]["what"] == "skylight: old rectangle 7" and v["obstacles"][0]["area_m2"] == 7.0
