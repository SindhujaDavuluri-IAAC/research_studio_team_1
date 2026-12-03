"""Where a roof reading comes from: LiDAR, or "PVGIS only" when no LiDAR tile covers the building (3 Dec 2026).

ICGC serves its LiDAR tiles only through its download viewer (scripts get HTTP 401), so every new area needs a
manual download. Until the tile is there, steps 02 and 03 fall back to the Catastro footprint and PVGIS:

- usable roof = the Catastro footprint minus PVGIS_ONLY_SETBACK_M, treated as ONE FLAT SURFACE with no plant
  rooms, skylights or other obstacles (there is no height data to find them; no obstacle share is invented);
- shade = PVGIS's own terrain horizon (the profile its `usehorizon=1` option applies, from the `printhorizon`
  service). It comes from a coarse terrain model and does NOT include shade from nearby buildings or trees;
- existing panels: the orthophoto detector still runs (existing_panels.py), but its LiDAR check (the "rough"
  test that drops look-alikes) cannot, so every photo rectangle is kept.

Every output says which one it used: roof_source "lidar" or "pvgis_only". Adding the tile and rerunning the
building replaces the PVGIS-only result, because both write the same output files.

The tile name and the sheet number are the ICGC ones, e.g. lidar-territorial-v3r1-full1km432583-2021-2023.laz:
1 km sheets named by the kilometre of x (432) and the last three digits of the kilometre of y (4583 -> 583).
"""
import json
from pathlib import Path

import numpy as np
import requests
from shapely.geometry import box
from shapely.ops import unary_union

from step01_select_host import lidar as step1_lidar

from .grid import Grid
from .lidar_roof import GRID_RES, LidarRoof, usable_mask

LIDAR = "lidar"
PVGIS_ONLY = "pvgis_only"
TILE_NAME = "lidar-territorial-v3r1-full1km{sheet}-2021-2023.laz"
MISSING_LIST = Path("data/lidar/missing_tiles.txt")
# Footprint minus this strip. ASSUMPTION (3 Dec 2026): the Catastro outline runs along the outside of the walls,
# while the LiDAR good zone already loses the parapet cells (one 0.5 m cell); the LiDAR path itself has no extra
# setback since 30 Nov 2026 (lidar_roof.EDGE_SETBACK_M = 0). See SOURCES.md, "PVGIS-only roofs".
PVGIS_ONLY_SETBACK_M = 0.5
PVGIS_HORIZON_URLS = ["https://re.jrc.ec.europa.eu/api/v5_3/printhorizon",
                      "https://re.jrc.ec.europa.eu/api/v5_2/printhorizon"]
HORIZON_CACHE = Path("data/weather/horizons")
N_DIRECTIONS = 36   # the same directions as step03 horizon.py (every 10 degrees from north, clockwise)

NOTE = ("*Uses only PVGIS data: no LiDAR roof scan yet, so roof obstacles and shade from nearby buildings "
        "are not included. Panel count and kWh may be too high.")
# How far off it is, measured on the two LiDAR-checked roofs (data/pv/pvgis_only_check/comparison.json, 3 Dec 2026):
# 540 W neat blocks, roof treated as empty. Rerun the check and update this sentence if the method changes.
NOTE_CHECK = "On our two LiDAR-checked roofs, PVGIS only gave 90% (CEP9) and 49% (A160) more kWh."


def sheet_of(x, y):
    """ICGC 1 km sheet number of a point in EPSG:25831, e.g. (432860, 4583505) -> '432583'."""
    return f"{int(x // 1000)}{int(y // 1000) % 1000:03d}"


def sheets_for(footprint):
    """Every 1 km sheet the footprint touches, sorted."""
    minx, miny, maxx, maxy = footprint.bounds
    return sorted({sheet_of(x, y)
                   for x in range(int(minx // 1000) * 1000, int(maxx // 1000) * 1000 + 1, 1000)
                   for y in range(int(miny // 1000) * 1000, int(maxy // 1000) * 1000 + 1, 1000)
                   if box(x, y, x + 1000, y + 1000).intersects(footprint)})


def lidar_status(footprint, laz_dir):
    """(tiles, missing sheets). The roof uses LiDAR only when the tiles together cover the WHOLE footprint;
    missing = the sheets of the part not covered ([] when covered)."""
    tiles = step1_lidar.find_tiles(footprint, laz_dir) if laz_dir and Path(laz_dir).exists() else []
    # a tile's header ends at ...999.999 m: grow each by 5 cm so neighbouring tiles leave no 1 mm gap (3 Dec 2026)
    covered = unary_union([step1_lidar.tile_bounds(t).buffer(0.05, join_style=2) for t in tiles]) if tiles else None
    rest = footprint if covered is None else footprint.difference(covered)
    if rest.is_empty or rest.area < 0.01:
        return tiles, []
    return tiles, sheets_for(rest)


def record_missing(sheets, building, path=MISSING_LIST):
    """Add the missing tile names to data/lidar/missing_tiles.txt (one line per tile and building, no repeats)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    for s in sheets:
        line = f"{TILE_NAME.format(sheet=s)}  # {building}"
        if line not in lines:
            lines.append(line)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def missing_message(building, sheets):
    return f"No LiDAR tile covers {building} (needs {', '.join('full1km' + s for s in sheets)}): using PVGIS only"


def flat_roof(footprint, edge_setback=None, res=GRID_RES):
    """A LidarRoof stand-in from the footprint alone: every cell is roof and one flat surface at height 0,
    no obstacles, no lower roofs. Usable = the footprint minus edge_setback (default PVGIS_ONLY_SETBACK_M)."""
    setback = PVGIS_ONLY_SETBACK_M if edge_setback is None else edge_setback
    grid = Grid.around(footprint, res)
    roof = grid.mask(footprint)
    dsm = np.where(roof, 0.0, np.nan)
    surface_id = np.where(roof, 0, -1)
    none = np.zeros_like(roof)
    usable = usable_mask(roof, roof, none, res, setback, 0.0)
    area = float(roof.sum() * grid.cell_area)
    summary = {
        "roof_area_m2": round(area, 1), "lidar_coverage": 0.0,
        "surfaces": [{"height_m": 0.0, "area_m2": round(area, 1), "level": "main"}] if roof.any() else [],
        "obstacles": [], "obstacle_area_m2": None, "noise_area_m2": None,
        "free_area_m2": round(area, 1), "usable_area_m2": round(float(usable.sum() * grid.cell_area), 1),
        "lower_roof_m2": None, "lower_roofs_included": False,
        "roof_source": PVGIS_ONLY, "edge_setback_m": setback,
        "note": "no LiDAR: footprint treated as one flat roof with no obstacles (obstacles unknown, not zero)",
    }
    return LidarRoof(grid, roof, dsm, surface_id, none.copy(), usable, summary, none.copy())


def pvgis_to_compass(profile):
    """PVGIS horizon points [{'A': azimuth from SOUTH, east negative, 'H_hor': degrees}] -> N_DIRECTIONS angles,
    direction k = k * 10 degrees from north, clockwise (step03 horizon.py)."""
    az = np.array([(180.0 + p["A"]) % 360 for p in profile])
    h = np.array([p["H_hor"] for p in profile], float)
    order = np.argsort(az)
    az, h = az[order], h[order]
    want = np.arange(N_DIRECTIONS) * 360.0 / N_DIRECTIONS
    return np.interp(want, az, h, period=360).clip(min=0)


def pvgis_horizon(lat, lon, cache=HORIZON_CACHE):
    """PVGIS terrain horizon at the building (degrees per direction), cached in data/weather/horizons."""
    path = Path(cache) / f"{lat:.5f}_{lon:.5f}.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        errors = []
        for url in PVGIS_HORIZON_URLS:
            try:
                r = requests.get(url, params={"lat": lat, "lon": lon, "outputformat": "json"}, timeout=60)
                r.raise_for_status()
                data = r.json()
                break
            except Exception as e:  # try the older API version
                errors.append(f"{url}: {e}")
        else:
            raise SystemExit("PVGIS horizon download failed: " + "; ".join(errors))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    return pvgis_to_compass(data["outputs"]["horizon_profile"])


def roof_source_of_solar(solar_csv, _depth=0):
    """roof_source of a step 03 hourly CSV, for the later steps (04 -> 09):
    - <stem>_yield.json next to it (<stem>_hourly*.csv): its roof_source; yield files made before 3 Dec 2026 have
      none and were all LiDAR runs, so "lidar";
    - a research replay folder (step04 research_solar_replay): its provenance's roof_source, else its source_solar;
    - otherwise None (unknown)."""
    p = Path(solar_csv)
    if "_hourly" in p.stem:
        y = p.with_name(p.stem.split("_hourly")[0] + "_yield.json")
        if y.exists():
            return json.loads(y.read_text(encoding="utf-8")).get("roof_source") or LIDAR
    prov = p.with_name("solar_replay.provenance.json")
    if prov.exists() and _depth < 3:
        meta = json.loads(prov.read_text(encoding="utf-8"))
        if meta.get("roof_source"):
            return meta["roof_source"]
        if meta.get("source_solar"):
            return roof_source_of_solar(meta["source_solar"], _depth + 1)
    return None


def roof_source_of_host(host_dir):
    """roof_source recorded by step 04 in <host_dir>/host_summary.json (None if unknown)."""
    p = Path(host_dir) / "host_summary.json"
    return json.loads(p.read_text(encoding="utf-8")).get("roof_source") if p.exists() else None
