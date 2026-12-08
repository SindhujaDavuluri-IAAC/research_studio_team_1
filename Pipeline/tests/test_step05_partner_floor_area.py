"""Step 05 partner demand, part E of the 8 Dec 2026 bug fixes: floor area per Catastro building part, and the EMAS
office kWh/m2 of the run's scenario (no internet: Catastro is replaced by made-up parts)."""
from types import SimpleNamespace

import pytest

from step05_forecast_demand import baseline_profiles as dm


def _part(area, floors):
    return {"footprint": SimpleNamespace(area=area), "floors_above_ground": floors}


def test_floor_area_is_the_sum_of_each_part_times_its_own_floors():
    # an 11-floor tower on 1,000 m2 next to a 2-floor wing on 1,500 m2, and a car park with no floor above ground
    parts = [_part(1000.0, 11), _part(1500.0, 2), _part(2300.0, 0)]
    floor_m2, ground_m2 = dm.floor_areas(parts)
    assert floor_m2 == 1000 * 11 + 1500 * 2 == 14000
    assert ground_m2 == 2500
    # the old estimate counted the tower's 11 floors over the whole 2,500 m2 footprint: 27,500 m2
    old = dm.predict_yearly("x", 0, 11, 2500.0, "4_1_office")
    new = dm.predict_yearly("x", 0, 11, 2500.0, "4_1_office", floor_area_m2=floor_m2, ground_floor_m2=ground_m2)
    assert old.shop_kwh == round(27500 * 97) and new.shop_kwh == round(14000 * 97)


@pytest.mark.parametrize("scenario, per_m2", [("low", 79), ("base", 97), ("high", 115)])
def test_partner_offices_use_the_emas_kwh_per_m2_of_the_scenario(scenario, per_m2):
    b = dm.predict_yearly("3341425DF3834A", 0, 11, 2889.5, "4_1_office", floor_area_m2=20537.0, scenario=scenario)
    assert b.kind == "office" and b.shop_kwh == round(20537 * per_m2)
    assert dm.PARTNER_OFFICE_KWH_PER_M2 == {"low": 79.0, "base": 97.0, "high": 115.0}


def test_the_emas_values_match_step05_office_demand():
    pytest.importorskip("pandas")
    from step05_forecast_demand import office_demand
    assert dm.PARTNER_OFFICE_KWH_PER_M2 == office_demand.KWH_PER_M2


def test_schools_and_shops_keep_their_rate_and_use_the_new_floor_area():
    school = dm.predict_yearly("s", 0, 5, 1948.6, "4_3_publicServices", floor_area_m2=6810.0)
    assert school.kind == "school" and school.shop_kwh == round(6810 * dm.SCHOOL_KWH_PER_M2)


def test_flats_take_the_floor_area_above_the_shop_floor():
    # 20 flats on 7 floors: 1,449 m2 above ground, 234 m2 on the ground floor (shops) -> 1,215 m2 of flats
    b = dm.predict_yearly("f", 20, 7, 234.0, "1_residential", floor_area_m2=1449.0, ground_floor_m2=234.0)
    flat_m2 = 1215 / 20
    assert b.home_kwh == round(20 * (dm.FLAT_BASE_KWH + dm.FLAT_KWH_PER_M2 * flat_m2))
    assert b.shop_kwh == round(234 * dm.COMMERCIAL_KWH_PER_M2)


def test_without_parts_the_old_estimate_is_kept():
    b = dm.predict_yearly("x", 0, 5, 1000.0, "4_1_office")
    assert b.shop_kwh == round(5000 * 97)


def test_an_old_cache_entry_gets_its_parts_once(monkeypatch):
    cache = {"A": {"dwellings": 0, "floors": 11, "footprint_m2": 2500.0, "current_use": "4_1_office", "year_built": 2013}}
    calls = []
    monkeypatch.setattr(dm.catastro, "buildings_for_refcat",
                        lambda ref: calls.append(ref) or ([], [_part(1000.0, 11), _part(1500.0, 2)]))
    info = dm.building_from_catastro("A", cache)
    assert info["floor_area_m2"] == 14000 and info["ground_floor_m2"] == 2500 and calls == ["A"]
    assert "building parts" in info["floor_area_source"]
    dm.building_from_catastro("A", cache)
    assert calls == ["A"]                       # cached: not fetched again


def test_an_old_cache_entry_keeps_the_old_estimate_when_catastro_does_not_answer(monkeypatch, capsys):
    cache = {"A": {"dwellings": 0, "floors": 11, "footprint_m2": 2500.0, "current_use": "4_1_office", "year_built": 2013}}

    def down(ref):
        raise ConnectionError("no internet")
    monkeypatch.setattr(dm.catastro, "buildings_for_refcat", down)
    info = dm.building_from_catastro("A", cache)
    assert info.get("floor_area_m2") is None and "old floor area estimate" in capsys.readouterr().out


def test_a_new_plot_is_cached_with_its_floor_area(monkeypatch):
    building = {"footprint": SimpleNamespace(area=2500.0), "dwellings": 0, "current_use": "4_1_office", "year_built": 2013}
    monkeypatch.setattr(dm.catastro, "buildings_for_refcat", lambda ref: ([building], [_part(1000.0, 11), _part(1500.0, 2)]))
    monkeypatch.setattr(dm, "outline_wkt", lambda buildings: "POLYGON EMPTY")
    cache = {}
    info = dm.building_from_catastro("B", cache)
    assert cache["B"] is info and info["floors"] == 11 and info["footprint_m2"] == 2500.0 and info["floor_area_m2"] == 14000


def test_a_real_catastro_reply_gives_the_per_part_floor_area():
    # plot 3142412DF3834C (fixture from Catastro, 8 Dec 2026): 137.5 m2 x 7 floors + 81.1 m2 x 6 + a 0-floor courtyard
    from pathlib import Path
    text = (Path(__file__).resolve().parent / "data" / "catastro_3142412DF3834C_parts.xml").read_text(encoding="iso-8859-1")
    floor_m2, ground_m2 = dm.floor_areas(dm.catastro.parse_building_parts(text))
    assert round(floor_m2) == 1449 and round(ground_m2) == 219
