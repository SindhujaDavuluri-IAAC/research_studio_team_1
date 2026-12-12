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
    cands |= {b["id"] for b in json.loads((rap.WEB / "buildings.json").read_text(encoding="utf-8"))["buildings"]}   # A160, CEP9
    props = json.loads(rap.CONFIG.read_text(encoding="utf-8"))["properties"]
    assert {p["id"] for p in props} <= cands
    assert all(p["plots"] and all(len(r) == 14 for r in p["plots"]) for p in props)


SCHOOL_PLOT = {"consulta_dnprcResult": {"bico": {"lcons": [
    {"lcd": "ENSEÑANZA", "dfcons": {"stl": "2890"}}, {"lcd": "ELEMENTOS COMUNES", "dfcons": {"stl": "626"}},
    {"lcd": "ALMACEN", "dfcons": {"stl": "380"}}, {"lcd": "ENSE�ANZA", "dfcons": {"stl": "10"}}]}}}


def test_school_and_sports_floor_count_their_own_uses(monkeypatch):
    monkeypatch.setattr(rap.requests, "get", lambda url, params, timeout: _Reply(SCHOOL_PLOT))
    assert rap.use_floor(["S"], "school")[0] == 2890 + 626 + 10     # accents and a broken character both count
    assert rap.use_floor(["S"], "sports")[0] == 626
    assert rap.office_floor(["S"])[0] == 0


def test_site_text_names_the_kind_and_its_benchmark():
    s = rap.site_text("Escola X", 3424, "school")
    assert "synthetic 2025 school profile" in s["small_print"] and "40.69" in s["small_print"] and s["host_kind"] == "school"
    assert "{scenario}" in s["small_print"] and "synthetic school demand" in s["sharing_copy"]
    p = rap.site_text("CEM Y", 5803, "sports")
    assert "ASSUMPTION" in p["small_print"] and "no sports profile" in p["small_print"]


def test_use_demand_cases_use_the_kind_benchmarks():
    import pandas as pd
    from step05_forecast_demand import use_demand
    t = use_demand.cases(pd.DataFrame([{"building_id": "S", "use_kind": "school", "floor_m2": 1000, "floor_source": "x"},
                                       {"building_id": "P", "use_kind": "sports", "floor_m2": 1000, "floor_source": "y"}]))
    got = {(r.building_id, r.scenario): (r.yearly_kwh, r.profile_type) for r in t.itertuples()}
    assert got[("S", "base")] == (40690.0, "education") and got[("S", "low")][0] == 19540.0
    assert got[("P", "high")] == (60000.0, "other")
    assert all("ASSUMPTION" in n for n in t[t.building_id == "P"].derivation_note)


def test_municipal_hosts_carry_the_agreed_labels():
    s = rap.site_text("Escola X", 3424, "school")["kwp_label"]
    assert s.startswith("Screening estimate: synthetic demand, roof treated as empty, not measured.") and "{kwp}" in s
    assert "unconfirmed (ASSUMPTION)" not in s
    assert "Sports electricity use per m² unconfirmed (ASSUMPTION)" in rap.site_text("CEM", 5803, "sports")["kwp_label"]


def test_layout_folders_keep_the_main_layout_under_the_building_id():
    assert rap.layout_tag("esc_x", "540_neat", "540_neat") == "esc_x"
    assert rap.layout_tag("esc_x", "420_max", "540_neat") == "esc_x__420_max"
    assert rap.LAYOUTS == ["540_neat", "540_max", "420_neat", "420_max"]


def test_the_worked_examples_are_flagged_and_marked_on_the_website(tmp_path):
    """4 Dec 2026: CEP9, Escola Pere IV, Escola Bogatell, P180 and A160 are the worked examples; 12 Dec 2026: CEM Bogatell,
    CEM Mar Bella and Incubadora 165 added. CEP9 is never rerun.
    The website lists only get two new fields (nothing renamed or removed)."""
    import json
    from step09_publish_report import showcase
    assert sorted(showcase.showcase_ids()) == ["a160", "cem_bogatell", "cem_marbella", "cep9", "esc_bogatell", "esc_pereiv",
                                             "incubadora_165", "p180"]
    props = {p["id"]: p for p in json.loads(showcase.CONFIG.read_text(encoding="utf-8"))["properties"]}
    assert props["cep9"].get("real_case") and not any(p.get("real_case") for k, p in props.items() if k != "cep9")
    (tmp_path / "buildings.json").write_text(json.dumps({"buildings": [{"id": "p180", "kind": "Office", "full": "x.json"},
                                                                        {"id": "sa65", "kind": "Office"}]}), encoding="utf-8")
    showcase.main(web=tmp_path)
    b = {x["id"]: x for x in json.loads((tmp_path / "buildings.json").read_text(encoding="utf-8"))["buildings"]}
    assert b["p180"] == {"id": "p180", "kind": "Office", "full": "x.json", "showcase": True, "example_label": "Worked example"}
    assert b["sa65"]["showcase"] is False and b["sa65"]["example_label"] == "Screening only, not a worked example"
