"""Offline checks of the AI surrogate.

- 20 variants from one real building, train (with the three sharing inputs), predict every target
- the three sharing inputs of surrogate/features.py
- the schema of UI/data/ai_estimates.json (the beta page's data)

Uses the pipeline data already on disk (no internet); writes only to pytest's tmp folder.
"""
import json
import math
import random

import numpy as np
import pandas as pd
import pytest

from surrogate import features as F
from surrogate import make_variants as mv
from surrogate import predict as pr
from surrogate import train as tr
from surrogate.collect_runs import PIPELINE

BUILDING = "esc_pereiv"
UI_JSON = PIPELINE.parent / "UI" / "data" / "ai_estimates.json"


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(PIPELINE)
    monkeypatch.setattr(mv, "WORK", tmp_path / "work")
    monkeypatch.setattr(tr, "MODELS", tmp_path / "models")
    monkeypatch.setattr(pr, "MODELS", tmp_path / "models")
    monkeypatch.setattr(tr, "FEATURES", tr.FEATURES)      # set_features below changes it: restored afterwards
    return tmp_path


@pytest.fixture(scope="module")
def pool():
    import os
    old = os.getcwd()
    os.chdir(PIPELINE)
    try:
        yield mv.Pool()
    finally:
        os.chdir(old)


def test_variants_train_predict(isolated, pool):
    pool.buildings = [BUILDING]
    rng = random.Random(1)
    rows = [mv.build(pool, mv.draw(pool, rng, i)) for i in range(20)]
    assert len(rows) == 20
    assert all(r["base_building"] == BUILDING and r["yearly_kwh"] > 0 for r in rows)
    assert all(0 <= r["n_guests"] <= mv.MAX_GUESTS for r in rows)
    assert all(len(r["guest_ids"].split("|") if r["guest_ids"] else []) == r["n_guests"] for r in rows)
    assert not any((isolated / "work").glob("v*")), "variant work folders are cleaned up"
    for r in rows:
        r.update(F.variant_features(pool, r, r["guest_ids"].split("|") if r["guest_ids"] else []))

    real = pd.read_csv(tr.OUT / "real_runs.csv")
    d = pd.concat([real[real.base_building == BUILDING], pd.DataFrame(rows)], ignore_index=True, sort=False)
    d["yearly_kwh"] = d["kwp"] * d["kwh_per_kwp"]
    d[tr.OPTION] = tr.option_label(d)
    for c in tr.NUMERIC:
        d[c] = pd.to_numeric(d[c]).fillna(0)
    tr.set_features(True)
    tr.fit_final(d, tr.error_bands(d, tr.fit_predict(d, d)))

    r0 = rows[0]
    out = pr.estimate({k: r0[k] for k in tr.FEATURES})
    assert set(out) == set(tr.TARGETS) | {tr.OPTION}
    for t in tr.TARGETS:
        assert out[t]["low"] <= out[t]["estimate"] <= out[t]["high"], t
    assert out[tr.OPTION]["estimate"] in {"A", "B"}


# ---- the three sharing inputs ----

def test_guest_daytime_share():
    share = F.daytime_share_by_kind()
    assert 0 < share["home"] < share["office"] < 1          # offices use more of their day 10:00-17:00 than homes
    assert math.isnan(F.guest_daytime_share([]))
    assert F.guest_daytime_share([("office", 500.0)]) == pytest.approx(share["office"])
    mixed = F.guest_daytime_share([("office", 300.0), ("home", 100.0)])
    assert mixed == pytest.approx(0.75 * share["office"] + 0.25 * share["home"])
    assert F.guest_daytime_share([("unknown_use", 1.0)]) == pytest.approx(share["home"])   # unknown = home shape


def test_pv_offday_and_estimated_surplus(pool):
    shape = F.pv_shape_of(pool.roi_inputs(pool.base_runs[0]["run"])["host_dir"])
    assert shape.sum() == pytest.approx(1.0)
    none = F.pv_features(shape, 100_000, "office", "closed", 0.0)
    assert none["est_surplus_kwh"] == pytest.approx(100_000, abs=1) and none["est_surplus_share"] == pytest.approx(1.0)
    huge = F.pv_features(shape, 100_000, "office", "closed", 1e9)
    assert huge["est_surplus_kwh"] == 0
    # weekends are 2/7 of the days, plus the public holidays: between 28% and 40% of the PV
    assert 0.28 < none["pv_offday_share"] < 0.40
    # an office open at weekends uses more of the weekend PV than one that is closed
    open_ = F.pv_features(shape, 100_000, "office", "open", 80_000)["est_surplus_kwh"]
    closed = F.pv_features(shape, 100_000, "office", "closed", 80_000)["est_surplus_kwh"]
    assert open_ < closed


def test_host_shapes_sum_to_one():
    for kind in ("office", "school", "sports"):
        for weekend in ("open", "closed"):
            assert F.host_shape(kind, weekend).sum() == pytest.approx(1.0)


def test_features_on_disk_follow_the_pipeline():
    real = pd.read_csv(tr.OUT / "real_runs.csv")
    for c in F.NEW_COLUMNS:
        assert c in real, c
    # the estimated surplus (step 05 kind shape) tracks the pipeline's surplus (the real hourly host table)
    assert np.corrcoef(real.est_surplus_kwh, real.surplus_kwh)[0, 1] > 0.99
    assert real.guest_daytime_share.isna().eq(real.n_guests.eq(0)).all()     # no guests <-> no share
    assert F.median_pv_shape().sum() == pytest.approx(1.0)


# ---- UI/data/ai_estimates.json ----

RANGE_KEYS = ("kwp", "yearly_kwh", "self_use_share", "surplus_kwh", "shared_kwh", "npv_a_eur", "payback_years")


@pytest.mark.skipif(not UI_JSON.exists(), reason="UI/data/ai_estimates.json not written yet")
def test_ai_estimates_schema():
    d = json.loads(UI_JSON.read_text(encoding="utf-8"))
    assert d["model_version"] and d["buildings"]
    m = json.loads((PIPELINE / "data" / "surrogate" / "metrics.json").read_text(encoding="utf-8"))
    assert d["trained_on"]["real_runs"] == m["rows"]["real"] and d["trained_on"]["variants"] == m["rows"]["variant"]
    assert d["trained_on"]["real_buildings"] == len(m["leave_one_building_out"]["per_building"])
    assert {"rows", "note"} <= set(d["accuracy"])
    studied = {p[:14] for s in json.loads((PIPELINE / "data" / "run_all" / "status.json").read_text(encoding="utf-8")).values()
               for p in s["plots"]}
    ids = [b["id"] for b in d["buildings"]]
    assert len(ids) == len(set(ids)) and not set(ids) & studied
    box = d["box"]
    for b in d["buildings"]:
        assert len(b["id"]) == 14 and b["name"]
        assert box["lat"][0] - 0.002 <= b["lat"] <= box["lat"][1] + 0.002
        assert box["lon"][0] - 0.002 <= b["lon"] <= box["lon"][1] + 0.002
        assert b["kind"] in {"office", "school", "sports"}
        assert b["footprint_m2"] >= 400
        assert b["recommended"] in {"A", "B"}
        assert b["model_version"] == d["model_version"]
        assert b["guests"] in ("estimated", "searched_local") or (isinstance(b["guests"], int) and b["guests"] >= 0)
        if b["guests"] == "searched_local":
            assert isinstance(b["guest_count"], int) and b["guest_count"] >= 0
        for k in RANGE_KEYS + (("npv_b_eur",) if b["npv_b_eur"] else ()):
            r = b[k]
            assert r["low"] <= r["estimate"] <= r["high"], (b["id"], k)
        for k in ("npv_a_eur", "npv_b_eur", "yearly_kwh", "surplus_kwh", "shared_kwh"):
            if b[k]:
                assert all(v % 100 == 0 for v in (b[k]["estimate"], b[k]["low"], b[k]["high"])), (b["id"], k)
        assert 0 <= b["self_use_share"]["estimate"] <= 1
        if b["guests"] == "estimated":          # median guests of the real searches (more than 0)
            assert b["npv_b_eur"] is not None and b["kind"] == "office"
        else:
            n = b["guest_count"] if b["guests"] == "searched_local" else b["guests"]
            assert (b["npv_b_eur"] is None) == (n == 0)
        if b["guests"] == 0 or (b["guests"] == "searched_local" and b["guest_count"] == 0):
            assert b["recommended"] == "A"
    c = d["counts"]
    assert c["guests_searched"] + c["guests_searched_local"] + c["guests_estimated"] == len(d["buildings"])


# ---- the local Catastro copy (INSPIRE ATOM): a tiny hand-made GML -> index -> the 100 m query ----

def _building_gml(features):
    head = ('<?xml version="1.0" encoding="UTF-8"?>\n<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml/3.2" '
            'xmlns:bu-core2d="http://inspire.jrc.ec.europa.eu/schemas/bu-core2d/2.0" '
            'xmlns:bu-ext2d="http://inspire.jrc.ec.europa.eu/schemas/bu-ext2d/2.0" '
            'xmlns:base="http://inspire.ec.europa.eu/schemas/base/3.3">')
    body = ""
    for f in features:
        ref, x, y, use = f[:4]
        area = f[4] if len(f) > 4 else 800          # None: no official area in the file
        official = "" if area is None else f"""
    <bu-ext2d:officialArea><bu-ext2d:OfficialArea><bu-ext2d:officialAreaReference>grossFloorArea</bu-ext2d:officialAreaReference>
      <bu-ext2d:value uom="m2">{area}</bu-ext2d:value></bu-ext2d:OfficialArea></bu-ext2d:officialArea>"""
        ring = f"{x} {y} {x + 20} {y} {x + 20} {y + 20} {x} {y + 20} {x} {y}"
        body += f"""
  <gml:featureMember><bu-ext2d:Building gml:id="ES.SDGC.BU.{ref}">
    <gml:boundedBy><gml:Envelope srsName="urn:ogc:def:crs:EPSG::25831"><gml:lowerCorner>{x} {y}</gml:lowerCorner>
      <gml:upperCorner>{x + 20} {y + 20}</gml:upperCorner></gml:Envelope></gml:boundedBy>
    <bu-core2d:dateOfConstruction><bu-core2d:DateOfEvent><bu-core2d:beginning>1990-01-01T00:00:00</bu-core2d:beginning>
      </bu-core2d:DateOfEvent></bu-core2d:dateOfConstruction>
    <bu-core2d:inspireId><base:Identifier><base:localId>{ref}</base:localId></base:Identifier></bu-core2d:inspireId>
    <bu-ext2d:geometry><bu-core2d:BuildingGeometry><bu-core2d:geometry>
      <gml:Surface gml:id="S{ref}"><gml:patches><gml:PolygonPatch><gml:exterior><gml:LinearRing>
        <gml:posList srsDimension="2">{ring}</gml:posList></gml:LinearRing></gml:exterior></gml:PolygonPatch></gml:patches>
      </gml:Surface></bu-core2d:geometry></bu-core2d:BuildingGeometry></bu-ext2d:geometry>
    <bu-ext2d:currentUse>{use}</bu-ext2d:currentUse>
    <bu-ext2d:numberOfBuildingUnits>1</bu-ext2d:numberOfBuildingUnits>
    <bu-ext2d:numberOfDwellings>0</bu-ext2d:numberOfDwellings>{official}
  </bu-ext2d:Building></gml:featureMember>"""
    return head + body + "\n</gml:FeatureCollection>\n"


def test_local_catastro_index_and_100m_query(tmp_path, monkeypatch):
    import zipfile
    from shapely.geometry import box
    from surrogate import catastro_atom as ca
    from surrogate import local_catastro as lc
    x0, y0, _, _ = ca.clip_bounds_utm()
    x, y = x0 + 1000, y0 + 1000                       # well inside the Poblenou box
    host = ("0000001DF0000A", x, y, "4_1_office")
    near = ("0000002DF0000A", x + 20 + 60, y, "4_2_retail")       # 60 m from the host's east edge
    edge = ("0000003DF0000A", x, y + 20 + 95, "1_residential")    # 95 m from the host's north edge
    far = ("0000004DF0000A", x + 20 + 150, y, "3_industrial")     # 150 m away
    empty = '<?xml version="1.0" encoding="UTF-8"?><gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml/3.2"/>'
    with zipfile.ZipFile(tmp_path / "A.ES.SDGC.BU.08900.zip", "w") as z:
        z.writestr("A.ES.SDGC.BU.08900.building.gml", _building_gml([host, near, edge, far]))
        z.writestr("A.ES.SDGC.BU.08900.buildingpart.gml", empty)
    with zipfile.ZipFile(tmp_path / "A.ES.SDGC.CP.08900.zip", "w") as z:
        z.writestr("A.ES.SDGC.CP.08900.cadastralparcel.gml", empty)
    out = tmp_path / "index.pkl"
    meta = ca.build_index(tmp_path, out)
    assert meta["counts"]["buildings"] == 4
    monkeypatch.setattr(lc, "INDEX", out)
    lc.index.cache_clear()
    try:
        buildings, parts = lc.buildings_for_refcat(host[0])
        assert buildings[0]["current_use"] == "4_1_office" and buildings[0]["official_area_m2"] == 800
        assert buildings[0]["footprint"].area == pytest.approx(400)
        found = lc.buildings_within(box(x, y, x + 20, y + 20), 100)
        others = [(r, d) for r, d in found if r != host[0]]
        assert [r for r, _ in others] == [near[0], edge[0]]          # the right 2, nearest first; far is out
        assert others[0][1] == pytest.approx(60) and others[1][1] == pytest.approx(95)
    finally:
        lc.index.cache_clear()


def _part_gml(parts):
    """Hand-made INSPIRE BuildingPart GML: (ref, part no, x, y, width, depth, floors above ground)."""
    head = ('<?xml version="1.0" encoding="UTF-8"?>\n<gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml/3.2" '
            'xmlns:bu-core2d="http://inspire.jrc.ec.europa.eu/schemas/bu-core2d/2.0" '
            'xmlns:bu-ext2d="http://inspire.jrc.ec.europa.eu/schemas/bu-ext2d/2.0" '
            'xmlns:base="http://inspire.ec.europa.eu/schemas/base/3.3">')
    body = ""
    for ref, n, x, y, w, h, floors in parts:
        ring = f"{x} {y} {x + w} {y} {x + w} {y + h} {x} {y + h} {x} {y}"
        body += f"""
  <gml:featureMember><bu-ext2d:BuildingPart gml:id="ES.SDGC.BU.{ref}_part{n}">
    <bu-core2d:inspireId><base:Identifier><base:localId>{ref}_part{n}</base:localId></base:Identifier></bu-core2d:inspireId>
    <bu-ext2d:geometry><bu-core2d:BuildingGeometry><bu-core2d:geometry>
      <gml:Surface gml:id="P{ref}{n}"><gml:patches><gml:PolygonPatch><gml:exterior><gml:LinearRing>
        <gml:posList srsDimension="2">{ring}</gml:posList></gml:LinearRing></gml:exterior></gml:PolygonPatch></gml:patches>
      </gml:Surface></bu-core2d:geometry></bu-core2d:BuildingGeometry></bu-ext2d:geometry>
    <bu-ext2d:numberOfFloorsAboveGround>{floors}</bu-ext2d:numberOfFloorsAboveGround>
  </bu-ext2d:BuildingPart></gml:featureMember>"""
    return head + body + "\n</gml:FeatureCollection>\n"


def test_host_use_area_estimate_from_bulk_files(tmp_path, monkeypatch):
    import zipfile
    from surrogate import catastro_atom as ca
    from surrogate import local_catastro as lc
    x0, y0, _, _ = ca.clip_bounds_utm()
    x, y = x0 + 1000, y0 + 1000
    with_value = ("0000011DF0000A", x, y, "4_1_office", 1234)          # official area set
    parts_only = ("0000012DF0000A", x + 200, y, "4_1_office", None)    # no official area: parts x floors
    home = ("0000013DF0000A", x + 400, y, "1_residential", 900)
    empty = '<?xml version="1.0" encoding="UTF-8"?><gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml/3.2"/>'
    with zipfile.ZipFile(tmp_path / "A.ES.SDGC.BU.08900.zip", "w") as z:
        z.writestr("A.ES.SDGC.BU.08900.building.gml", _building_gml([with_value, parts_only, home]))
        z.writestr("A.ES.SDGC.BU.08900.buildingpart.gml", _part_gml([
            (parts_only[0], 1, x + 200, y, 20, 10, 3),        # 200 m2 x 3 floors
            (parts_only[0], 2, x + 200, y + 10, 20, 10, 5)]))  # 200 m2 x 5 floors
    with zipfile.ZipFile(tmp_path / "A.ES.SDGC.CP.08900.zip", "w") as z:
        z.writestr("A.ES.SDGC.CP.08900.cadastralparcel.gml", empty)
    out = tmp_path / "index.pkl"
    ca.build_index(tmp_path, out)
    monkeypatch.setattr(lc, "INDEX", out)
    lc.index.cache_clear()
    try:
        assert lc.host_use_area_estimate(with_value[0]) == {"OFICINA": 1234}
        hb = lc.host_bulk(with_value[0])
        assert hb["kind"] == "office" and not hb["kind_estimated"] and hb["floor_m2"] == 1234
        assert lc.host_use_area_estimate(parts_only[0]) == {"OFICINA": 200 * 3 + 200 * 5}
        assert "parts" in lc.host_bulk(parts_only[0])["floor_source"]
        with pytest.raises(lc.NotAHost):
            lc.host_bulk(home[0])
        assert lc.kind_of_use("3_industrial") == ("office", True)
        assert lc.kind_of_use("4_3_publicServices") == (lc.PUBLIC_SERVICES_KIND, False)
    finally:
        lc.index.cache_clear()


def test_no_live_request_guard(monkeypatch):
    import socket
    import requests
    from surrogate import bcn, catastro_cache
    monkeypatch.setattr(catastro_cache, "install", lambda: None)     # the guard alone, no cache patching
    connect = socket.socket.connect
    caught_by_except_exception = False
    with pytest.raises(bcn.LiveRequestBlocked):
        with bcn.no_network():
            assert catastro_cache.OFFLINE
            try:
                requests.get("http://127.0.0.1:9/", timeout=1)        # never reaches the network
            except Exception:  # noqa: BLE001 - what step 07 does around each plot: must NOT swallow the guard
                caught_by_except_exception = True
    assert not caught_by_except_exception
    assert socket.socket.connect is connect and not catastro_cache.OFFLINE    # restored after the block


def test_roof_features_square_and_l_shape():
    import math
    from shapely import affinity
    from shapely.geometry import Polygon, box
    from surrogate import roof_shape as rs
    sq = box(0, 0, 20, 20)
    f = rs.shape_of(sq, [(sq, 3)])
    assert f["footprint_m2"] == pytest.approx(400) and f["perimeter_m"] == pytest.approx(80)
    assert f["compactness"] == pytest.approx(math.pi / 4, abs=1e-3)      # a square: pi/4
    assert f["rect_fill"] == pytest.approx(1.0)
    assert f["floors_max"] == 3 and f["n_parts"] == 1 and f["tallest_share"] == pytest.approx(1.0)
    # a 40 x 20 rectangle turned 30 deg: long axis at 30 deg; turned 150 deg folds to 30 too
    assert rs.axis_angle(affinity.rotate(box(0, 0, 40, 20), 30, origin=(0, 0))) == pytest.approx(30, abs=0.1)
    assert rs.axis_angle(affinity.rotate(box(0, 0, 40, 20), 150, origin=(0, 0))) == pytest.approx(30, abs=0.1)
    assert rs.axis_angle(box(0, 0, 20, 40)) == pytest.approx(90, abs=0.1)      # long axis north-south
    # an L: a 40 x 20 block with a 20 x 10 corner cut away; two parts, the taller one 400 of the 600 m2
    ell = Polygon([(0, 0), (40, 0), (40, 10), (20, 10), (20, 20), (0, 20)])
    f = rs.shape_of(ell, [(box(0, 0, 20, 20), 5), (box(20, 0, 40, 10), 2)])
    assert f["footprint_m2"] == pytest.approx(600) and f["perimeter_m"] == pytest.approx(120)
    assert f["compactness"] == pytest.approx(4 * math.pi * 600 / 120 ** 2, abs=1e-3)   # less compact than the square
    assert f["compactness"] < math.pi / 4
    assert f["rect_fill"] == pytest.approx(0.75)
    assert f["axis_angle_deg"] == pytest.approx(0, abs=0.1)                  # long side east-west
    assert f["floors_max"] == 5 and f["n_parts"] == 2 and f["tallest_share"] == pytest.approx(400 / 600, abs=1e-3)


# ---- per-building ranges (quantile models) ----

def test_quantile_ranges_are_ordered(isolated, monkeypatch):
    """p10 <= prediction <= p90 for every quantile target, on real runs of two buildings (offline, small models)."""
    from surrogate import quantiles as q
    monkeypatch.setattr(q, "MODELS", isolated / "models")
    monkeypatch.setattr(tr, "HGB", {**tr.HGB, "max_iter": 40})
    real = pd.read_csv(tr.OUT / "real_runs.csv")
    d = real[real.base_building.isin([BUILDING, "p180"])].copy().reset_index(drop=True)
    d["yearly_kwh"] = d["kwp"] * d["kwh_per_kwp"]
    d[tr.OPTION] = tr.option_label(d)
    for c in ("payback_a", "payback_b"):
        d[c] = d[c].clip(upper=tr.PAYBACK_CAP)
    for c in tr.NUMERIC:
        d[c] = pd.to_numeric(d[c]).fillna(0)
    tr.set_features(False)
    tr.fit_final(d, tr.error_bands(d, tr.fit_predict(d, d)))
    q.fit_final(d, {t: {"margin_c": 0.0} for t in q.Q_TARGETS})
    assert all((isolated / "models" / f"{k}_{t}.joblib").exists() for k in q.QUANTILES for t in q.Q_TARGETS)
    with_guests = d[d.npv_b.notna()].head(5)
    assert len(with_guests)
    for _, r in with_guests.iterrows():
        out = pr.estimate({k: r[k] for k in tr.FEATURES})
        for t in q.Q_TARGETS:
            assert out[t]["range_from"] == "quantile", t
            assert out[t]["low"] <= out[t]["estimate"] <= out[t]["high"], (t, out[t])
        assert out["self_use_share"]["range_from"] == "shared_band"
    lo, hi = q.to_range(with_guests, "npv_b", np.full(len(with_guests), 50.0), np.full(len(with_guests), -50.0))
    assert (lo <= hi).all()                       # crossed quantiles come back ordered


# ---- street addresses (Catastro INSPIRE Addresses) ----

def _address_gml(street_code, number, plot, postcode, ident):
    return f"""<gml:featureMember><AD:Address gml:id="ES.SDGC.AD.{ident}">
  <AD:inspireId><base:Identifier><base:localId>08.900.{street_code}.{number}.{plot}</base:localId></base:Identifier></AD:inspireId>
  <AD:position><AD:GeographicPosition><AD:geometry><gml:Point><gml:pos>432000 4583000</gml:pos></gml:Point></AD:geometry></AD:GeographicPosition></AD:position>
  <AD:component xlink:href="#ES.SDGC.PD.08.900.{postcode}" />
  <AD:component xlink:href="#ES.SDGC.TN.08.900.{street_code}" />
  <AD:component xlink:href="#ES.SDGC.AU.08.900" />
</AD:Address></gml:featureMember>"""


def test_addresses_one_label_per_plot():
    """2 addresses on one plot -> one label, lowest number, "(+1)"; the street name gets Catalan case and connector."""
    from surrogate import addresses as ad
    gml = ("<gml:FeatureCollection>"
           + _address_gml(1590, "209", "3038443DF3833G", 8005, "a")
           + _address_gml(1590, "207", "3038443DF3833G", 8005, "b")
           + _address_gml(77, "S-N", "1111111DF1111A", 8018, "c")
           + """<gml:featureMember><AD:ThoroughfareName gml:id="ES.SDGC.TN.08.900.1590"><AD:name><GN:GeographicalName>
                <GN:spelling><GN:SpellingOfName><GN:text> CL PALLARS</GN:text></GN:SpellingOfName></GN:spelling>
                </GN:GeographicalName></AD:name></AD:ThoroughfareName></gml:featureMember>
                <gml:featureMember><AD:ThoroughfareName gml:id="ES.SDGC.TN.08.900.77"><AD:name><GN:GeographicalName>
                <GN:spelling><GN:SpellingOfName><GN:text> RD PORT, DEL</GN:text></GN:SpellingOfName></GN:spelling>
                </GN:GeographicalName></AD:name></AD:ThoroughfareName></gml:featureMember>
           </gml:FeatureCollection>""")
    res = ad.parse(gml)
    assert res["3038443DF3833G"]["address"] == "Carrer de Pallars 207, 08005 (+1)"
    assert res["3038443DF3833G"]["postcode"] == "08005" and res["3038443DF3833G"]["more"] == 1
    assert res["1111111DF1111A"]["address"] == "Ronda del Port s/n, 08018"
    assert ad.street_label("AV DIAGONAL") == "Avinguda Diagonal"
    assert ad.street_label("CL ALABA") == "Carrer d'Alaba"
    assert ad.street_label("CL BORI I FONTESTA") == "Carrer de Bori i Fontesta"


def test_training_rows_skip_excluded_buildings(tmp_path, monkeypatch):
    """train.load drops the real runs and the variants of buildings in excluded_buildings.json, unless asked."""
    from surrogate import excluded
    ex = tmp_path / "excluded_buildings.json"
    ex.write_text(json.dumps({"bad_roof": "4 panels (2.16 kWp); retrain rejected 14 Dec"}), encoding="utf-8")
    monkeypatch.setattr(excluded, "FILE", ex)
    monkeypatch.setattr(tr, "OUT", tmp_path)

    def rows(source, buildings):
        return pd.DataFrame([{"run": f"{source}_{i}", "source": source, "base_building": b, "kwp": 50.0,
                              "kwh_per_kwp": 1200.0, "npv_a": 1000.0, "npv_b": 2000.0, "payback_a": 8.0,
                              "payback_b": 9.0, "guests_office": 1, "guests_shop": 0, "guests_school": 0,
                              "guests_home": 0, "guests_other": 0, "guest_demand_kwh": 5000.0}
                             for i, b in enumerate(buildings)])
    rows("real", ["good_a", "good_b", "bad_roof"]).to_csv(tmp_path / "real_runs.csv", index=False)
    rows("variant", ["good_a", "bad_roof", "bad_roof", "good_b"]).to_csv(tmp_path / "variants.csv", index=False)

    d = tr.load()
    assert "bad_roof" not in set(d["base_building"])
    assert (d.source == "real").sum() == 2 and (d.source == "variant").sum() == 2
    d_all = tr.load(include_excluded=True)
    assert (d_all["base_building"] == "bad_roof").sum() == 3
    # the committed list names the two 4-panel offices of 14 Dec
    monkeypatch.setattr(excluded, "FILE", PIPELINE / "surrogate" / "excluded_buildings.json")
    assert excluded.ids() == {"off_pamplona86", "off_tanger43"}
