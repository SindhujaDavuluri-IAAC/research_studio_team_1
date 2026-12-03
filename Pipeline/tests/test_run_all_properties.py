"""run_all_properties.py: office floor from Catastro, one-roof footprints, website wording and pending buildings."""
import json

import pytest
from shapely.geometry import box

import run_all_properties as rap
from step01_select_host.find_building import load_footprint


class _Reply:
    def __init__(self, data):
        self._d = data

    def json(self):
        return self._d


ONE_PROPERTY = {"consulta_dnprcResult": {"bico": {"bi": {"debi": {"luso": "Oficinas", "sfc": "4830"}}, "lcons": [
    {"lcd": "OFICINA", "dfcons": {"stl": "1301"}}, {"lcd": "OFICINA", "dfcons": {"stl": "1529"}},
    {"lcd": "APARCAMIENTO", "dfcons": {"stl": "2000"}}]}}}
PROPERTY_LIST = {"consulta_dnprcResult": {"lrcdnp": {"rcdnp": [
    {"debi": {"luso": "Oficinas", "sfc": "27.802"}},
    {"debi": {"luso": "Obras de urbanización y jardineria, suelos sin edificar", "sfc": "0"}}]}}}


def test_office_floor_reads_both_catastro_reply_shapes(monkeypatch):
    replies = {"A": ONE_PROPERTY, "B": PROPERTY_LIST}
    monkeypatch.setattr(rap.requests, "get", lambda url, params, timeout: _Reply(replies[params["RefCat"]]))
    assert rap.office_floor(["A"]) == (2830, {"OFICINA": 2830, "APARCAMIENTO": 2000})
    m2, uses = rap.office_floor(["B"])
    assert m2 == 27802 and uses["Oficinas"] == 27802     # "27.802" is Spanish for 27,802
    assert rap.office_floor(["A", "B"])[0] == 2830 + 27802   # a site on several plots adds them


def test_load_footprint_joins_the_polygons(tmp_path):
    path = tmp_path / "roof.geojson"
    rap.write_geojson(path, [box(0, 0, 10, 10), box(10, 0, 20, 10)])
    assert load_footprint(path).area == pytest.approx(200)


def test_site_text_has_the_screening_warning_and_the_100m_note():
    t = rap.site_text("Test Office", 6122)
    assert "screening estimate: synthetic demand, hypothetical panels, not measured" in t["kwp_label"].lower()
    assert "100 m only" in t["members_note"] and "6,122 m²" in t["small_print"]
    assert "{kwp}" in t["kwp_label"] and "{scenario}" in t["small_print"]


def test_pending_building_keeps_its_reason_and_loses_its_pin_without_a_roof(tmp_path, monkeypatch):
    cands = tmp_path / "candidate_offices.json"
    cands.write_text(json.dumps({"buildings": [{"id": "x", "name": "X"}]}), encoding="utf-8")
    (tmp_path / "buildings.json").write_text(json.dumps({"buildings": [{"id": "x"}, {"id": "cep9"}]}), encoding="utf-8")
    monkeypatch.setattr(rap, "CANDIDATES", cands)
    monkeypatch.setattr(rap, "WEB", tmp_path)
    rap.mark_pending({"id": "x"}, {}, "Catastro lists no office floor area", has_roof=False)
    assert json.loads(cands.read_text(encoding="utf-8"))["buildings"][0]["pending"].startswith("Catastro")
    assert [b["id"] for b in json.loads((tmp_path / "buildings.json").read_text(encoding="utf-8"))["buildings"]] == ["cep9"]
    rap.clear_pending("x")
    assert "pending" not in json.loads(cands.read_text(encoding="utf-8"))["buildings"][0]


def test_every_configured_building_is_a_candidate_with_plots():
    cands = {b["id"] for b in json.loads(rap.CANDIDATES.read_text(encoding="utf-8"))["buildings"]}
    props = json.loads(rap.CONFIG.read_text(encoding="utf-8"))["properties"]
    assert {p["id"] for p in props} <= cands
    assert all(p["plots"] and all(len(r) == 14 for r in p["plots"]) for p in props)
