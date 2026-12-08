"""PVGIS-only fallback when no LiDAR tile covers a building (step02_pv_capacity/roof_source.py, 3 Dec 2026)."""
import json
from pathlib import Path

import laspy
import numpy as np
import pytest
from shapely.geometry import box

from step02_pv_capacity import roof_source as rs
from step03_simulate_generation.horizon import FixedHorizon, horizons
from step09_publish_report.export_owner_data import owner_map

UI = Path(__file__).resolve().parents[2] / "UI"


def write_tile(path, x0, y0, size=1000.0):
    """A tiny LAS file whose header bounds are the square (x0, y0) - (x0 + size, y0 + size)."""
    header = laspy.LasHeader(point_format=3, version="1.2")
    header.scales = np.array([0.01, 0.01, 0.01])
    header.offsets = np.array([x0, y0, 0.0])
    las = laspy.LasData(header)
    las.x = np.array([x0, x0 + size, x0 + size / 2])
    las.y = np.array([y0, y0 + size, y0 + size / 2])
    las.z = np.array([10.0, 10.0, 10.0])
    las.classification = np.array([6, 6, 6], dtype=np.uint8)
    las.write(str(path))
    return path


FOOT = box(432840, 4583480, 432880, 4583520)   # inside sheet 432583 (P180's)


def test_sheet_names_follow_icgc():
    assert rs.sheet_of(432860, 4583505) == "432583"
    assert rs.sheet_of(433754, 4584069) == "433584"
    assert rs.TILE_NAME.format(sheet="432583") == "lidar-territorial-v3r1-full1km432583-2021-2023.laz"
    assert rs.sheets_for(box(432990, 4583500, 433010, 4583510)) == ["432583", "433583"]


def test_tile_found(tmp_path):
    write_tile(tmp_path / "t.las", 432000, 4583000)
    tiles, missing = rs.lidar_status(FOOT, tmp_path)
    assert len(tiles) == 1 and missing == []


def test_tile_not_found(tmp_path):
    write_tile(tmp_path / "other.las", 430000, 4582000)          # a tile, but not this building's
    tiles, missing = rs.lidar_status(FOOT, tmp_path)
    assert missing == ["432583"]
    assert rs.lidar_status(FOOT, tmp_path / "no_such_folder") == ([], ["432583"])


def test_tile_covering_part_is_not_enough(tmp_path):
    write_tile(tmp_path / "t.las", 432000, 4583000)
    across = box(432990, 4583500, 433010, 4583510)               # half on the next sheet east
    _, missing = rs.lidar_status(across, tmp_path)
    assert missing == ["433583"]


def test_missing_list_written_once(tmp_path):
    path = tmp_path / "lidar" / "missing_tiles.txt"
    rs.record_missing(["432583"], "p180", path)
    rs.record_missing(["432583"], "p180", path)
    rs.record_missing(["432583"], "sa65", path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines == ["lidar-territorial-v3r1-full1km432583-2021-2023.laz  # p180",
                     "lidar-territorial-v3r1-full1km432583-2021-2023.laz  # sa65"]
    assert rs.missing_message("P180", ["432583"]) == "No LiDAR tile covers P180 (needs full1km432583): using PVGIS only"


def test_fallback_polygon_is_footprint_minus_setback():
    fp = box(0, 0, 40, 20)
    roof = rs.flat_roof(fp)
    usable = roof.grid.cells_to_polygon(roof.usable)
    expected = fp.buffer(-rs.PVGIS_ONLY_SETBACK_M, join_style=2)
    assert usable.symmetric_difference(expected).area < 0.05 * expected.area   # 0.5 m cells
    assert usable.within(fp) and not usable.covers(fp)
    assert roof.summary["roof_source"] == rs.PVGIS_ONLY
    assert not roof.obstacle.any() and roof.summary["obstacle_area_m2"] is None   # unknown, not zero
    wider = rs.flat_roof(fp, edge_setback=2.0)
    assert wider.usable.sum() < roof.usable.sum()


def test_pvgis_horizon_to_compass():
    # PVGIS: azimuth 0 = south, -90 = east. A 10 degree hill due south only.
    profile = [{"A": a, "H_hor": 10.0 if a == 0 else 0.0} for a in np.arange(-180, 181, 7.5)]
    h = rs.pvgis_to_compass(profile)
    assert len(h) == 36 and h[18] == pytest.approx(10.0) and h[0] == 0 and h[9] == 0   # 180 deg = south


def test_fixed_horizon_same_for_every_panel():
    hz = horizons(FixedHorizon(np.arange(36.0)), None, np.zeros(4), np.zeros(4), np.zeros(4))
    assert hz.shape == (4, 36) and (hz[3] == np.arange(36.0)).all()


def test_roof_source_carried_from_yield_to_host(tmp_path):
    (tmp_path / "p180_blocks_yield.json").write_text(json.dumps({"roof_source": "pvgis_only"}), encoding="utf-8")
    (tmp_path / "old_yield.json").write_text(json.dumps({}), encoding="utf-8")   # made before 3 Dec: LiDAR
    assert rs.roof_source_of_solar(tmp_path / "p180_blocks_hourly_540_neat.csv") == "pvgis_only"
    assert rs.roof_source_of_solar(tmp_path / "old_hourly.csv") == "lidar"
    replay = tmp_path / "replay"
    replay.mkdir()
    (replay / "solar_replay.provenance.json").write_text(
        json.dumps({"source_solar": str(tmp_path / "p180_blocks_hourly_540_neat.csv")}), encoding="utf-8")
    assert rs.roof_source_of_solar(replay / "hypothetical_solar_2025_replay.csv") == "pvgis_only"
    assert rs.roof_source_of_solar(tmp_path / "unknown.csv") is None
    host = tmp_path / "host"
    host.mkdir()
    (host / "host_summary.json").write_text(json.dumps({"roof_source": "pvgis_only"}), encoding="utf-8")
    assert rs.roof_source_of_host(host) == "pvgis_only"


def test_roof_source_reaches_owner_json():
    m = owner_map({"roof_source": "pvgis_only"})
    assert m["roof_source"] == "pvgis_only" and m["roof_source_note"] == f"{rs.NOTE} {rs.NOTE_CHECK}"
    lidar = owner_map({})
    assert lidar["roof_source"] == "lidar" and "roof_source_note" not in lidar


def test_website_shows_the_asterisk_note():
    js = (UI / "owner.js").read_text(encoding="utf-8")
    html = (UI / "index.html").read_text(encoding="utf-8")
    assert f"{rs.NOTE} {rs.NOTE_CHECK}" in js             # the same wording as the pipeline
    for section in ("roof-pvgis", "s-pvgis", "i-pvgis"):   # roof, sharing and investment
        assert f'id="{section}"' in html and f"setPvgis('{section}')" in js
    assert "pvgis_only" in js and "star()" in js


def test_two_neighbouring_tiles_leave_no_gap(tmp_path):
    """ICGC headers end at ...999.999 m: a building across two tiles must still count as covered (3 Dec 2026)."""
    write_tile(tmp_path / "a.las", 433000, 4583000, size=999.999)
    write_tile(tmp_path / "b.las", 434000, 4583000, size=999.999)
    tiles, missing = rs.lidar_status(box(433950, 4583400, 434050, 4583500), tmp_path)
    assert len(tiles) == 2 and missing == []
