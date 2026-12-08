"""Check Catastro's floor count against the LiDAR height, and the flat-roof rule, for the website's buildings.

8 Dec 2026 (research-checks Task 3e/f). For every building in UI/data/buildings.json (the 5 showcase buildings and
the screening candidates), with its roof outline from step01_select_host/cases/<id>_map.geojson (the host roofs of
one plot joined):
  floors     Catastro's highest floor count over the outline (find_building.max_floors, INSPIRE building parts)
  height     LiDAR height (height.height_from_lidar: 98th percentile of roof points minus the ground)
  m/floor    height / floors
  flag       Catastro's floors more than FLOOR_TOLERANCE floors outside what the height allows at
             MIN_M_PER_FLOOR-MAX_M_PER_FLOOR m a floor (ASSUMPTION, see below)
  flat_share, median slope   lidar.roof_flatness on the same outline
  steep      passes the 30 % flat-cell rule (lidar.FLAT_SHARE_NEEDED) but the median slope is over STEEP_MEDIAN_DEG

    python -m step01_select_host.check_floors --laz-dir data/lidar [--only cep9 a160]

Needs the internet (Catastro) and the LiDAR sheets in --laz-dir; a building without a sheet gets no height.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import unary_union

from . import catastro, height, lidar
from .find_building import max_floors

HERE = Path(__file__).resolve().parent
BUILDINGS = HERE.parents[1] / "UI" / "data" / "buildings.json"
CASES = HERE / "cases"
MIN_M_PER_FLOOR, MAX_M_PER_FLOOR = 3.0, 3.5   # ASSUMPTION: storey height of Barcelona offices, schools and homes
FLOOR_TOLERANCE = 1.5                         # floors (brief of 8 Dec 2026)
STEEP_MEDIAN_DEG = 10.0                       # degrees (brief of 8 Dec 2026)


def outline(case_id):
    """(refcat, outline in EPSG:25831) of the host roofs in cases/<id>_map.geojson."""
    data = json.loads((CASES / f"{case_id}_map.geojson").read_text(encoding="utf-8"))
    t = Transformer.from_crs("EPSG:4326", "EPSG:25831", always_xy=True)
    to_utm = lambda xy: np.column_stack(t.transform(xy[:, 0], xy[:, 1]))
    host = [f for f in data["features"] if f["properties"].get("role") == "host"]
    return host[0]["properties"].get("refcat"), unary_union([shapely.transform(shape(f["geometry"]), to_utm) for f in host])


def floors_off(floors, h):
    """How many floors Catastro's count is outside the range the height allows (0 = inside)."""
    if floors is None or h is None:
        return None
    lo, hi = h / MAX_M_PER_FLOOR, h / MIN_M_PER_FLOOR
    return round(max(lo - floors, floors - hi, 0.0), 2)


def check(case_id, laz_dir):
    refcat, fp = outline(case_id)
    row = {"id": case_id, "refcat": refcat, "floors": None, "height_m": None, "m_per_floor": None,
           "floors_off": None, "flag_floors": None, "flat_share": None, "median_slope_deg": None,
           "flag_steep": None, "note": ""}
    try:
        _, parts = catastro.buildings_for_refcat(refcat)
        row["floors"] = max_floors(parts, fp)
    except catastro.CatastroError as e:
        row["note"] += f"Catastro: {e}. "
    h = height.height_from_lidar(fp, laz_dir) if laz_dir else None
    if h:
        row["height_m"] = h["building_height_m"]
    tiles = lidar.find_tiles(fp, laz_dir) if laz_dir else []
    if tiles:
        roof = lidar.roof_flatness(lidar.roof_points(fp, tiles))
        row["flat_share"], row["median_slope_deg"] = roof["flat_share"], roof["median_slope_deg"]
        if roof["flat_share"] is not None and roof["median_slope_deg"] is not None:
            row["flag_steep"] = (roof["flat_share"] >= lidar.FLAT_SHARE_NEEDED
                                 and roof["median_slope_deg"] > STEEP_MEDIAN_DEG)
    else:
        row["note"] += "no LiDAR sheet in --laz-dir. "
    if row["floors"] and row["height_m"]:
        row["m_per_floor"] = round(row["height_m"] / row["floors"], 2)
        row["floors_off"] = floors_off(row["floors"], row["height_m"])
        row["flag_floors"] = row["floors_off"] > FLOOR_TOLERANCE
    return row


def table(rows):
    head = f"{'building':15} {'showcase':8} {'floors':>6} {'LiDAR m':>7} {'m/floor':>7} {'off':>5} {'FLOORS?':7} " \
           f"{'flat':>5} {'slope':>5} {'STEEP?':6}"
    out = [head, "-" * len(head)]
    f = lambda v, d=1: "-" if v is None else (f"{v:.{d}f}" if isinstance(v, float) else str(v))
    for r in rows:
        out.append(f"{r['id']:15} {'yes' if r['showcase'] else '':8} {f(r['floors']):>6} {f(r['height_m']):>7} "
                   f"{f(r['m_per_floor'], 2):>7} {f(r['floors_off'], 1):>5} {'FLAG' if r['flag_floors'] else '':7} "
                   f"{f(r['flat_share'], 2):>5} {f(r['median_slope_deg']):>5} {'FLAG' if r['flag_steep'] else '':6}"
                   + (f"  {r['note'].strip()}" if r["note"] else ""))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Catastro floors against LiDAR height, and the flat-roof rule")
    ap.add_argument("--laz-dir", default="data/lidar")
    ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--out", help="also write the rows as JSON")
    args = ap.parse_args(argv)
    blds = json.loads(BUILDINGS.read_text(encoding="utf-8"))["buildings"]
    rows = []
    for b in blds:
        if args.only and b["id"] not in args.only:
            continue
        if not (CASES / f"{b['id']}_map.geojson").exists():
            continue
        rows.append({**check(b["id"], args.laz_dir), "showcase": bool(b.get("showcase"))})
    rows.sort(key=lambda r: (not r["showcase"], r["id"]))
    print(table(rows))
    print(f"\nASSUMPTION {MIN_M_PER_FLOOR:g}-{MAX_M_PER_FLOOR:g} m a floor; FLOORS? = Catastro more than "
          f"{FLOOR_TOLERANCE:g} floors outside that range. STEEP? = passes the {lidar.FLAT_SHARE_NEEDED:.0%} flat-cell "
          f"rule but the median slope is over {STEEP_MEDIAN_DEG:g} degrees.")
    if args.out:
        Path(args.out).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return rows


if __name__ == "__main__":
    main()
