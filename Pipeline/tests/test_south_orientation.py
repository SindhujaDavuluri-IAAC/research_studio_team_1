"""Panel orientation option (7 Dec 2026): South rows at the best tilt next to East-West.

- layout.py: on a test rectangle roof the South search returns a tilt from SOUTH_TILTS_DEG, the chosen tilt's yearly kWh
  is at least every other tilt's (ties within 0.5% go to the lower tilt), and the panel count does not rise with tilt.
- East-West at 10 deg for the worked examples stays what step 03 gave on 11 Dec 2026 (12 Dec for the three added that day), with one panel axis per
  building part and each group of panels facing the way that makes more energy (panels, kWp, yearly kWh of every layout, in step 03's yield files and in the website's owner files);
  the South option does not move it, and CEP9's published figures are unchanged.
"""
import json
import math
from pathlib import Path

import pytest
from shapely.geometry import box

from step02_pv_capacity.layout import (CATALOGUE, SOUTH_TILT_TIE, SOUTH_TILTS_DEG, best_south_tilt, facing_azimuth,
                                       lay_out, south_tilt_table)
from step09_publish_report.export_hourly import pv_path

HERE = Path(__file__).resolve().parents[1]
WEB = HERE.parent / "UI" / "data"


def toy_kwh(lay):
    """Yearly kWh of a layout for the test: panels x kWp x a tilt gain that peaks near 30 deg (ASSUMPTION, test only;
    the pipeline uses step 03's hour-by-hour model)."""
    t = math.radians(lay.tilt_deg)
    return lay.count * lay.module.wp / 1000 * 1300 * (1 + 0.25 * math.sin(2 * t) - 0.1 * t)


@pytest.mark.parametrize("module", [CATALOGUE["cep9_540"], CATALOGUE["residential_420"]])
def test_south_search_on_a_rectangle(module):
    roof = box(0, 0, 40, 25)          # 40 m along x, 25 m deep: the longest edge runs east-west
    chosen, lays, table = south_tilt_table(roof, roof, toy_kwh, module)
    assert chosen in SOUTH_TILTS_DEG
    assert [r["tilt_deg"] for r in table] == list(SOUTH_TILTS_DEG)
    best = max(r["yearly_kwh"] for r in table)
    got = next(r["yearly_kwh"] for r in table if r["tilt_deg"] == chosen)
    for r in table:   # at least every other tilt, or a tie within 0.5% kept at the lower tilt
        assert got >= r["yearly_kwh"] or (r["yearly_kwh"] <= best and got >= best * (1 - SOUTH_TILT_TIE)
                                          and chosen < r["tilt_deg"])
    counts = [r["panels"] for r in table]
    assert all(a >= b for a, b in zip(counts, counts[1:])), counts      # never more panels at a steeper tilt
    assert counts[0] > 0
    for lay in lays.values():    # always the building side closest to south, never the --orient search
        assert lay.azimuth_deg == pytest.approx(facing_azimuth(roof)) and lay.kind == "south"


def test_tie_keeps_the_lower_tilt():
    table = [{"tilt_deg": 10, "yearly_kwh": 1000}, {"tilt_deg": 15, "yearly_kwh": 1004},
             {"tilt_deg": 20, "yearly_kwh": 990}]
    assert best_south_tilt(table) == 10                     # 1000 is within 0.5% of 1004
    table[0]["yearly_kwh"] = 990
    assert best_south_tilt(table) == 15                     # 990 is not: the highest wins, even at a higher tilt


def test_most_energy_wins_even_with_fewer_panels():
    table = [{"tilt_deg": 5, "panels": 300, "yearly_kwh": 150_000}, {"tilt_deg": 25, "panels": 250, "yearly_kwh": 160_000}]
    assert best_south_tilt(table) == 25


def test_south_hourly_file_names():
    assert pv_path(Path("data/pv/x_blocks"), "540_neat") == Path("data/pv/x_blocks_hourly_540_neat.csv")
    assert pv_path(Path("data/pv/x_blocks"), "420_max_south") == Path("data/pv/x_blocks_south_hourly_420_max.csv")


# East-West (step 03 yield files on 11 Dec 2026, the better direction per roof group): (panels, yearly kWh) per layout
EW_NOW = {
    "p180": ("data/pv/p180_empty_blocks", {"420_max": (270, 152867), "420_neat": (230, 131037),
                                           "540_max": (206, 150476), "540_neat": (180, 131180)}),
    "a160": ("data/pv/a160_blocks", {"420_max": (516, 251865), "420_neat": (476, 232299),
                                     "540_max": (366, 222843), "540_neat": (364, 223113)}),
    "esc_bogatell": ("data/pv/esc_bogatell_blocks", {"420_max": (622, 324450), "420_neat": (486, 257786),
                                                     "540_max": (450, 305039), "540_neat": (374, 255415)}),
    "esc_pereiv": ("data/pv/esc_pereiv_blocks", {"420_max": (454, 226602), "420_neat": (284, 151445),
                                                 "540_max": (324, 206180), "540_neat": (200, 137269)}),
    "cep9": ("data/pv/cep9_institut_blocks", {"420_max": (308, 156850), "420_neat": (188, 97272),
                                              "540_max": (226, 147098), "540_neat": (138, 91358)}),
    # added as worked examples on 12 Dec 2026 (roofs read again from step 01 that day)
    "cem_bogatell": ("data/pv/cem_bogatell_blocks", {"420_max": (124, 66915), "420_neat": (94, 51823),
                                                     "540_max": (64, 44079), "540_neat": (70, 49467)}),
    "cem_marbella": ("data/pv/cem_marbella_blocks", {"420_max": (1726, 993927), "420_neat": (1576, 907547),
                                                     "540_max": (1310, 969825), "540_neat": (1200, 888531)}),
    "incubadora_165": ("data/pv/incubadora_165_blocks", {"420_max": (302, 147575), "420_neat": (218, 109918),
                                                         "540_max": (238, 150504), "540_neat": (176, 115075)}),
}


@pytest.mark.parametrize("pid", sorted(EW_NOW))
def test_east_west_unchanged(pid):
    stem, want = EW_NOW[pid]
    y = json.loads((HERE / f"{stem}_yield.json").read_text(encoding="utf-8"))
    got = {f"{v['panel_wp']}_{v['option']}": v for v in y["variants"]}
    for k, (panels, kwh) in want.items():
        assert (got[k]["panels"], got[k]["yearly_kwh"]) == (panels, kwh), (pid, k)
        assert got[k]["kwp"] == pytest.approx(panels * int(k[:3]) / 1000)
        assert got[k]["tilt_deg"] == 10 and got[k]["layout_kind"] == "ew"
    assert y["orientation"]["mode"] == "eastwest" and not y["orientation"].get("south")
    owner = WEB / f"{pid}_owner.json"
    if owner.exists():           # the website's East-West layouts are the same numbers
        lays = json.loads(owner.read_text(encoding="utf-8"))["layouts"]
        for k, (panels, kwh) in want.items():
            if k in lays:
                assert (lays[k]["panels"], lays[k]["yearly_kwh"]) == (panels, kwh), (pid, k)


def test_cep9_real_plant_unchanged():
    site = json.loads((WEB / "site_data.json").read_text(encoding="utf-8"))
    real = next(v for v in site["roof"]["variants"] if v["option"] == "actual")
    assert (real["panel_wp"], real["panels"], real["yearly_kwh"]) == (540, 108, 73750)
    assert not any(str(v.get("orientation")) == "south" for v in site["roof"]["variants"])


@pytest.mark.parametrize("pid", sorted(EW_NOW))
def test_south_run_when_present(pid):
    """Once step 03 South has run: rows square to the building and at most 90 deg from south, a tilt from the list for each panel
    type, the chosen tilt the best of its table, and its fill-the-roof layout the table's row."""
    stem, _ = EW_NOW[pid]
    path = HERE / f"{stem}_south_yield.json"
    if not path.exists():
        pytest.skip(f"no South run yet for {pid}")
    y = json.loads(path.read_text(encoding="utf-8"))
    ew = json.loads((HERE / f"{stem}_yield.json").read_text(encoding="utf-8"))
    o = y["orientation"]
    assert o["south"] and o["layout_kind"] == "south"
    # square to the same building axis as East-West's; each kind keeps the direction that makes more energy
    turn = abs(o["azimuth_deg"] - ew["orientation"]["azimuth_deg"])
    assert any(turn == pytest.approx(t, abs=0.1) for t in (0, 90, 180)) and 90 <= o["azimuth_deg"] <= 270
    for v in y["variants"]:
        tilt = o["tilt_by_wp"][str(v["panel_wp"])]     # JSON keys are text
        assert tilt in SOUTH_TILTS_DEG and v["tilt_deg"] == tilt and v["orientation"] == "south"
        assert best_south_tilt(v["tilt_table"]) == tilt
        if v["option"] == "max":
            row = next(r for r in v["tilt_table"] if r["tilt_deg"] == tilt)
            assert (row["panels"], row["yearly_kwh"]) == (v["panels"], v["yearly_kwh"])
