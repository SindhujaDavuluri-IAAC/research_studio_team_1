"""Pipeline/tools/diagnose_partner_floor_area.py (8 Dec 2026): it reads a real Catastro reply correctly, and its copy
of the old demand formula gives the kWh the website published on main 2346539e (no internet needed)."""
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
import diagnose_partner_floor_area as diag  # noqa: E402

# the website's top 5 partners of each worked example and their yearly kWh, as published on main 2346539e
PUBLISHED = [
    ("esc_pereiv", "3341425DF3834A", "office", 3814140), ("esc_pereiv", "3241702DF3834A", "school", 584580),
    ("esc_pereiv", "3241428DF3834A", "school", 259560), ("esc_pereiv", "3241701DF3834A", "home", 2530),
    ("esc_pereiv", "3142412DF3834C", "home", 45272), ("esc_bogatell", "2827118DF3822F", "home", 1672269),
    ("esc_bogatell", "2929601DF3822H", "school", 459576), ("esc_bogatell", "2830701DF3823B", "school", 312552),
    ("esc_bogatell", "2729704DF3822H", "home", 3707), ("esc_bogatell", "2729705DF3822H", "home", 10190),
    ("p180", "2936560DF3823F", "office", 700392), ("p180", "3037611DF3833G", "office", 744960),
    ("p180", "2937223DF3823F", "office", 452676), ("p180", "2937219DF3823F", "office", 1323144),
    ("p180", "2936543DF3823F", "home", 1540), ("a160", "2635620DF3823F", "office", 2337660),
    ("a160", "2634316DF3823D", "school", 547140), ("a160", "2636204DF3823F", "school", 366552),
    ("a160", "2636208DF3823F", "office", 403812), ("a160", "2636203DF3823F", "office", 555024),
]


@pytest.mark.parametrize("prop, building_id, use_type, published", PUBLISHED)
def test_the_old_formula_gives_the_published_partner_kwh(prop, building_id, use_type, published):
    cache = json.loads(diag.CACHE.read_text(encoding="utf-8"))
    assert diag.old_yearly_kwh(cache[building_id], use_type) == published


def test_it_reads_a_real_catastro_reply():
    # plot 3142412DF3834C (20 flats, Pere IV's 5th partner): parts of 137.5 m2 x 7 floors, 81.1 m2 x 6 and a
    # 15.5 m2 courtyard with 0 floors; Catastro's official area 1,625 m2; nothing below ground
    read = lambda name: (HERE / "data" / f"catastro_3142412DF3834C_{name}.xml").read_text(encoding="iso-8859-1")
    m = diag.measure(read("buildings"), read("parts"))
    assert m["per_part_m2"] == 1449 and m["ground_floor_m2"] == 219 and m["live_tallest_floors"] == 7
    assert m["official_m2"] == 1625 and m["below_m2"] == 0 and m["parts"] == 3
    assert m["parts_without_floor_count"] == 0 and m["buildings_without_official_area"] == 0
    assert m["live_footprint_m2"] == pytest.approx(234.0, abs=0.1)     # the footprint in the pipeline's cache


def test_the_checks_flag_an_overcounted_plot():
    info = {"dwellings": 0, "floors": 11, "footprint_m2": 2889.5, "current_use": "4_1_office"}
    live = {"live_footprint_m2": 2889.5, "live_tallest_floors": 11, "parts": 28, "parts_without_floor_count": 0,
            "per_part_m2": 20537, "ground_floor_m2": 2889, "below_m2": 10332, "official_m2": 29595,
            "buildings_without_official_area": 0}
    row = diag.check_row("esc_pereiv", {"rank": 1, "building_id": "3341425DF3834A", "use_type": "office",
                                        "demand_kwh": 3814140}, info, live)
    assert row["A_published_is_old_formula"] and row["B_cache_is_catastro_today"]
    assert row["old_m2"] == 31784 and row["official_minus_below_m2"] == 19263
    assert row["old_over_per_part"] == 1.55 and row["old_over_official_minus_below"] == 1.65 and row["flags"] == "C+D"
