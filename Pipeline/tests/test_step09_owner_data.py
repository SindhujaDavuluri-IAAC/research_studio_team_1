"""Owner-view data (step09 export_owner_data.py): lon/lat conversion, layouts, real plant, building list."""
import json

import pytest

from step09_publish_report.export_owner_data import owner_map, upsert_building

# a 2 x 1 m panel and a 10 x 10 m roof outline near the Institut (EPSG:25831)
X0, Y0 = 433140.0, 4583945.0
PANEL = [[X0, Y0], [X0 + 2, Y0], [X0 + 2, Y0 + 1], [X0, Y0 + 1]]
ROOF = {"azimuth_deg": 218.5, "outlines": [{"c": [[X0 - 5, Y0 - 5], [X0 + 5, Y0 - 5], [X0 + 5, Y0 + 5], [X0 - 5, Y0 + 5]]}],
        "usable_areas": [],
        "variants": [
            {"panel_wp": 540, "option": "neat", "name": "Neat blocks", "rule": "r", "panels": 2, "kwp": 1.08,
             "yearly_kwh": 1300, "kwh_per_kwp": 1204, "blocks": 1, "monthly_kwh": [100] * 12,
             "panel_list": [{"c": PANEL, "k": 650}, {"c": PANEL, "k": 640}]},
            {"actual": True, "panels": 108, "kwp": 58.32, "yearly_kwh": 73750, "source": "CEP9 presentation",
             "traced": [{"name": "D", "c": PANEL}]}]}


def test_owner_map_converts_to_lonlat_and_keeps_every_layout():
    m = owner_map(ROOF)
    lon, lat = m["outline"]["features"][0]["geometry"]["coordinates"][0][0]
    assert lon == pytest.approx(2.1997, abs=1e-3) and lat == pytest.approx(41.4044, abs=1e-3)   # Poblenou, not metres
    v = m["layouts"]["540_neat"]
    assert v["panels"] == 2 and v["kwp"] == 1.08 and len(v["geojson"]["features"]) == 2
    ring = v["geojson"]["features"][0]["geometry"]["coordinates"][0]
    assert ring[0] == ring[-1] and len(ring) == 5                                   # closed polygon
    assert [f["properties"]["half"] for f in v["geojson"]["features"]] == [0, 1]    # the two halves of a pair
    assert m["real"]["panels"] == 108 and len(m["real"]["outline"]["features"]) == 1
    assert m["azimuth_deg"] == 218.5


def test_upsert_building_replaces_by_id(tmp_path):
    path = tmp_path / "buildings.json"
    upsert_building({"id": "a", "name": "A"}, path)
    upsert_building({"id": "b", "name": "B"}, path)
    upsert_building({"id": "a", "name": "A2"}, path)
    names = [b["name"] for b in json.loads(path.read_text(encoding="utf-8"))["buildings"]]
    assert names == ["B", "A2"]
