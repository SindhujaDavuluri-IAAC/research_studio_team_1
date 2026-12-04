"""Step 07: discover nearby buildings that could join, and shortlist the closest 3-5 that fit.

    python -m step07_share_energy.candidates --host-dir data\\host\\nexus2 ^
        --host "Carrer de Jordi Girona 29, Barcelona" --out data\\neighbours\\nexus2
    python -m step07_share_energy.candidates --host-dir data\\host\\demo ^
        --candidates-csv my_candidates.csv --out data\\neighbours\\demo

DISTANCE (team decision, 15 Nov 2026): the default tool ignores the Spanish sharing law so it
works in other cities too. Guests are wired directly to the host's panels and battery, so
they must be close: within --max-distance (default 100 m), CLOSEST FIRST (shorter cables,
less loss, easier agreement). --legal-mode switches back to the Spanish collective
self-consumption rule instead: 500 m between meters (RD 244/2019), minus a 50 m safety
margin because we only know plot centres, ranked by fit.

Two ways to get the candidates:
- Catastro (default): every plot whose centre is within --max-distance of the host. For each plot:
  dwellings, floors, footprint and use from Catastro, then step 05's baseline profile.
  With --host-footprint (4 Dec 2026, every building of run_all_properties.py): the distance is EDGE TO EDGE,
  from the host's Catastro outline to the plot's Catastro building outlines (as CEP9's list was measured),
  so a large site no longer misses buildings near its edge (CEM Bogatell missed 2 with the point rule).
- --candidates-csv: a list you made yourself (e.g. other UPC buildings with SIRENA data).
  Columns: building_id, lat, lon, use_type (home/office/school/shop), optional name, and either
  yearly_kwh, or floor_m2 (+ dwellings for homes), or metered (path to a meter CSV).

Each candidate gets a fit score: how many kWh of the host's surplus (step 04) its predicted
use could take up over the year, hour by hour. Buildings with no fit are dropped; of the rest,
the --shortlist closest are kept (or the best fits, in legal mode).

Outputs in --out:
- candidate_buildings.geojson  every candidate: building_id, use_type, geometry, distance_m,
                               eligible_status, dwellings, yearly_kwh, fit_kwh, demand_source
- demand_hourly.csv            the shortlisted buildings' hourly use (same columns as step 04)
- shortlist.csv                the shortlist, closest first (best fit first in legal mode)

eligible_status is always "tentative": distance is the only rule checked. A direct cable,
metering and the signed agreement need a professional check (see the roadmap's guardrails).
Participation: only a share of the flats in a building will sign up (--join-rate, ASSUMPTION 40%).
"""
import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

from step04_read_host_demand.host_table import read_host_table, read_metered
from step05_forecast_demand import baseline_profiles as dm
from step05_forecast_demand import owner_schedule as osch

MAX_DISTANCE_M = 100.0      # team decision 15 Nov 2026: direct wiring, about 100 m
DISTANCE_MARGIN_M = 0.0
LEGAL_MAX_DISTANCE_M = 500.0   # RD 244/2019 strictest rule (5 km now allowed for solar up to 5 MW, RDL 7/2026)
LEGAL_MARGIN_M = 50.0          # the law measures between meters; we only know plot centres
SHORTLIST = 5
JOIN_RATE = 0.4             # ASSUMPTION: share of a building's flats that sign up


def distance_m(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def candidate_distance(row, host_latlon):
    """-> (metres, how it was measured). A candidate list may give distance_m itself (for CEP9: edge to edge
    between building outlines, from step 01's map), and the Catastro search does with --host-footprint;
    location_private = yes means the position is not published (counted as 0 m); otherwise the straight line
    between the two points."""
    if str(row.get("location_private") or "").strip().lower() in ("yes", "true", "1"):
        return 0.0, "location private (counted as 0 m)"
    given = str(row.get("distance_m") or "").strip()
    if given:
        return float(given), row.get("distance_source") or "given in the candidate list"
    return distance_m(host_latlon, (float(row["lat"]), float(row["lon"]))), "between the two points"


def members(row, join_rate=JOIN_RATE):
    """Supply points (members) of one guest building for the legal route's per-member fee. A home building whose
    demand was estimated with the join rate (demand_source proxy_home) counts the same share of its flats:
    round(dwellings x join_rate), at least 1 (4 Dec 2026, ASSUMPTION). A real member list (dwellings with a known
    demand, e.g. CEP9's 30 homes) counts every flat; any other building is 1 member."""
    try:
        flats = int(float(row.get("dwellings") or 0))
    except ValueError:
        flats = 0
    if (row.get("use_type") or "").lower() != "home" or flats <= 0:
        return 1
    if row.get("demand_source") == "proxy_home":
        return max(1, math.floor(flats * join_rate + 0.5))
    return flats


def fit_kwh(surplus, demand):
    """kWh of the host's surplus this building could use, hour by hour, over the year."""
    return float(np.minimum(surplus, demand).sum())


def demand_for(row, times, shapes, join_rate=JOIN_RATE, dataset=None, scenario="base", allow_ineligible=False):
    """Hourly use of one candidate (dict with use_type and yearly_kwh / floor_m2 / dwellings / metered).
    With a loaded team dataset (step05 demand_dataset), a row whose dataset_id (or building_id) is in it takes its
    hourly values as they are (no join rate: the dataset is the building's real or modelled total)."""
    kind = (row.get("use_type") or "home").lower()
    if dataset is not None:
        from step05_forecast_demand import demand_dataset as dd
        hit = dd.demand(dataset, (row.get("dataset_id") or row["building_id"]).strip(), scenario, times, allow_ineligible)
        if hit is not None:
            return hit
    if kind == "hotel" and not row.get("yearly_kwh") and not row.get("metered"):
        raise SystemExit(f"{row['building_id']}: a hotel needs yearly_kwh, a meter or the dataset "
                         "(there is no sourced kWh per m2 for hotels in step 05)")
    if row.get("metered"):
        return read_metered(row["metered"], times), "metered"
    if row.get("yearly_kwh"):
        yearly = float(row["yearly_kwh"])
    elif kind == "home":
        dwellings = int(float(row.get("dwellings") or 1))
        flat_m2 = float(row.get("floor_m2") or dm.FLAT_M2_DEFAULT * dwellings) / max(dwellings, 1)
        yearly = dwellings * (dm.FLAT_BASE_KWH + dm.FLAT_KWH_PER_M2 * flat_m2)
    else:
        yearly = float(row.get("floor_m2") or 0) * dm.KIND_PER_M2.get(kind, dm.COMMERCIAL_KWH_PER_M2)
    if kind == "home":
        yearly *= join_rate
    return yearly * shapes.get(kind, shapes["home"]), f"proxy_{kind}"


def load_outline(paths):
    """Host footprint GeoJSON file(s), EPSG:25831 (run_all_properties.py writes them) -> one shapely geometry."""
    from shapely.geometry import shape
    from shapely.ops import unary_union
    return unary_union([shape(f["geometry"]) for p in paths
                        for f in json.loads(Path(p).read_text(encoding="utf-8"))["features"]])


def parcels_around(cx, cy, half, tile=200.0):
    """Catastro plots in the square cx +- half, cy +- half, in pieces small enough for the WFS area limit."""
    from step01_select_host.parcels import download_parcels
    n = max(1, math.ceil(half / tile))
    h = half / n
    found = {}
    for i in range(n):
        for j in range(n):
            for p in download_parcels(cx - half + h * (2 * i + 1), cy - half + h * (2 * j + 1), half=h):
                found.setdefault(p["refcat"], p)
    return list(found.values())


def from_catastro(host_lat, host_lon, max_distance, cache_path, host_outline=None):
    """Plots around the host from Catastro -> candidate rows (needs internet). host_outline (shapely, EPSG:25831):
    distance edge to edge, host outline to the plot's building outlines; otherwise address point to plot centre."""
    from pyproj import Transformer
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:25831", always_xy=True).transform
    to_wgs = Transformer.from_crs("EPSG:25831", "EPSG:4326", always_xy=True).transform
    cx, cy = to_utm(host_lon, host_lat)
    half = max_distance + 50
    if host_outline is not None:
        x0, y0, x1, y1 = host_outline.bounds
        cx, cy, half = (x0 + x1) / 2, (y0 + y1) / 2, max_distance + 50 + max(x1 - x0, y1 - y0) / 2
    cache = dm.load_cache(cache_path)
    rows = []
    for p in parcels_around(cx, cy, half):
        lon, lat = to_wgs(p["point"].x, p["point"].y)
        if host_outline is None:
            d, how = distance_m((host_lat, host_lon), (lat, lon)), "between the two points"
        elif p["geometry"] is not None and host_outline.distance(p["geometry"]) > max_distance:
            continue     # a building lies inside its plot, so it can't be closer than the plot's edge
        else:
            d = None     # measured on the building outlines below
        if d is not None and d > max_distance:
            continue
        if len(rows) % 25 == 24:
            dm.save_cache(cache, cache_path)   # keep the work if the run is stopped (500 m = hundreds of plots)
        try:
            info = dm.building_from_catastro(p["refcat"], cache)
        except Exception as e:     # one bad plot should not stop the search
            print(f"skip {p['refcat']}: {str(e)[:80]}")
            continue
        if d is None:
            try:
                d, how = host_outline.distance(dm.building_outline(p["refcat"], cache)), \
                    "edge to edge (Catastro building outlines)"
            except Exception as e:
                print(f"skip {p['refcat']}: {str(e)[:80]}")
                continue
            if d > max_distance:
                continue
        b = dm.predict_yearly(p["refcat"], info["dwellings"], info["floors"], info["footprint_m2"],
                              info["current_use"], info["year_built"])
        use_type = "home" if b.home_kwh >= b.shop_kwh else b.kind
        rows.append({"building_id": p["refcat"], "lat": lat, "lon": lon, "use_type": use_type,
                     "dwellings": b.dwellings, "yearly_kwh": b.home_kwh if use_type == "home" else b.shop_kwh,
                     "geometry": p["geometry"], "distance_m": round(d, 1), "distance_source": how})
    dm.save_cache(cache, cache_path)
    return rows


def shortlist(host, candidates, host_latlon, max_distance=MAX_DISTANCE_M, n=SHORTLIST, join_rate=JOIN_RATE,
              exclude=(), margin=DISTANCE_MARGIN_M, rank="distance", dataset=None, scenario="base",
              allow_ineligible=False, all_members=False, guest_schedule=None):
    """Score every candidate within reach; return (all rows, shortlisted rows, {id: hourly demand}).
    all_members: every candidate within reach is kept, even one with no fit (a fixed member list, e.g. A160's).
    n = 0: no limit (the legal route, 4 Dec 2026: the law has no member cap; fixed_shares --grow-until picks).
    guest_schedule "closed_weekends" (4 Dec 2026): guests typed office or school follow step05 owner_schedule's
    closed-at-weekends year (closed-day share of `scenario`, yearly kWh kept); homes and others stay typical."""
    times, surplus = host["times"], host["surplus_kwh"]
    shapes = dm.profile_shapes(times)
    reach = max_distance - margin
    scored, demand = [], {}
    for row in candidates:
        if row["building_id"] in exclude:
            continue
        d, how = candidate_distance(row, host_latlon)
        use, source = demand_for(row, times, shapes, join_rate, dataset, scenario, allow_ineligible)
        if guest_schedule == "closed_weekends" and (row.get("use_type") or "").lower() in osch.GUEST_KINDS:
            kind = row["use_type"].lower()
            use = osch.apply(use, times, osch.schedule_for(kind, scenario if scenario in osch.CLOSED_SHARE else "base"))
            source = f"{source}+closed_weekends"
        status = "tentative: within distance" if d <= reach else "out of reach"
        scored.append({**row, "distance_m": round(d), "distance_source": how, "eligible_status": status,
                       "yearly_kwh": round(float(use.sum())), "fit_kwh": round(fit_kwh(surplus, use)),
                       "demand_source": source})
        scored[-1]["members"] = members(scored[-1], join_rate)
        demand[row["building_id"]] = use
    if rank == "distance":
        scored.sort(key=lambda r: (r["distance_m"], -r["fit_kwh"]))   # closest first
    else:
        scored.sort(key=lambda r: -r["fit_kwh"])                       # best fit first
    best = [r for r in scored if r["eligible_status"].startswith("tentative") and (all_members or r["fit_kwh"] > 0)]
    best = best[:n] if n else best
    return scored, best, {r["building_id"]: demand[r["building_id"]] for r in best}


def write_outputs(out_dir, times, scored, best, demand):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    feats = []
    for r in scored:
        geom = r.get("geometry")
        props = {k: r.get(k) for k in ("building_id", "name", "use_type", "distance_m", "distance_source",
                                       "location_private", "eligible_status", "dwellings",
                                       "yearly_kwh", "fit_kwh", "demand_source")}
        if geom is not None:
            from shapely.geometry import mapping
            g = mapping(geom)          # EPSG:25831 from Catastro
        else:
            g = {"type": "Point", "coordinates": [float(r["lon"]), float(r["lat"])]}
        feats.append({"type": "Feature", "geometry": g, "properties": props})
    (out_dir / "candidate_buildings.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}),
                                                         encoding="utf-8")
    stamps = [str(t) + ":00Z" for t in times]
    with open(out_dir / "demand_hourly.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["building_id", "timestamp_utc", "consumed_kwh", "source_type", "quality_flag"])
        for r in best:
            flag = "ok" if r["demand_source"] == "metered" else "assumed"
            for s, v in zip(stamps, demand[r["building_id"]]):
                w.writerow([r["building_id"], s, round(float(v), 4), r["demand_source"], flag])
    cols = ["building_id", "use_type", "distance_m", "distance_source", "location_private", "dwellings", "members",
            "yearly_kwh", "fit_kwh", "demand_source", "eligible_status"]
    with open(out_dir / "shortlist.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(best)


def read_demand(path):
    """demand_hourly.csv (steps 04 and 06) -> {building_id: hourly kWh array}."""
    out = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out.setdefault(r["building_id"], []).append(float(r["consumed_kwh"]))
    return {k: np.array(v) for k, v in out.items()}


def main():
    ap = argparse.ArgumentParser(description="Step 07: nearby candidate buildings, shortlisted by fit")
    ap.add_argument("--host-dir", required=True, help="step 04's output folder for the host")
    ap.add_argument("--host", help="host address (for its position and to leave it out)")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--host-refcat", help="the host's cadastral reference, to leave its own plot out (with --lat/--lon)")
    ap.add_argument("--exclude-refcat", action="append", default=[],
                    help="another plot of the same host to leave out (a site on several plots, e.g. Smart 22@); repeat it")
    ap.add_argument("--catastro-cache", help="Catastro answers file shared by runs around the same host "
                                             "(default <out>/catastro_cache.json)")
    ap.add_argument("--candidates-csv", help="your own candidate list instead of Catastro")
    ap.add_argument("--max-distance", type=float, help="metres (default 100, or 500 with --legal-mode)")
    ap.add_argument("--legal-mode", action="store_true",
                    help="Spanish shared self-consumption rules: 500 m, 50 m margin, best fit first")
    ap.add_argument("--host-footprint", action="append", default=[],
                    help="the host's Catastro outline (GeoJSON, EPSG:25831; repeat for several): distances edge to "
                         "edge to each plot's building outlines, instead of address point to plot centre")
    ap.add_argument("--shortlist", type=int, default=SHORTLIST, help="how many to keep (0 = every one with a fit)")
    ap.add_argument("--rank", choices=["distance", "fit"],
                    help="order of the shortlist (default: distance; fit with --legal-mode)")
    ap.add_argument("--join-rate", type=float, default=JOIN_RATE)
    ap.add_argument("--all-members", action="store_true",
                    help="a fixed member list: keep every candidate within reach, even with no fit (A160)")
    ap.add_argument("--dataset", help="team demand dataset (Project Notes/references/DEMAND_DATA_CONTRACT.md): candidates found in it "
                                      "(column dataset_id, or building_id) use it; the others keep the step 05 estimate")
    ap.add_argument("--dataset-scenario", default="base")
    ap.add_argument("--guest-schedule", choices=["typical", "closed_weekends"], default="typical",
                    help="closed_weekends: office and school guests follow step05 owner_schedule (homes, others typical)")
    ap.add_argument("--allow-ineligible-demand", action="store_true",
                    help="also use rows marked energy_sharing_eligible = false (what-ifs and tests only)")
    ap.add_argument("--out", default="data/neighbours")
    args = ap.parse_args()
    dataset = None
    if args.dataset:
        from step05_forecast_demand import demand_dataset as dd
        dataset = dd.load(args.dataset)
    host_id = args.host_refcat
    if args.host:
        from step01_select_host.find_building import find_building
        record, _ = find_building(args.host)
        args.lat, args.lon, host_id = record.lat, record.lon, record.refcat
    if args.lat is None or args.lon is None:
        ap.error("give --host, or --lat and --lon")
    margin, rank = (LEGAL_MARGIN_M, "fit") if args.legal_mode else (DISTANCE_MARGIN_M, "distance")
    rank = args.rank or rank
    if args.max_distance is None:
        args.max_distance = LEGAL_MAX_DISTANCE_M if args.legal_mode else MAX_DISTANCE_M
    host = read_host_table(args.host_dir)
    if args.candidates_csv:
        with open(args.candidates_csv, newline="", encoding="utf-8-sig") as f:
            candidates = list(csv.DictReader(f))
    else:
        Path(args.out).mkdir(parents=True, exist_ok=True)
        cache_path = Path(args.catastro_cache) if args.catastro_cache else Path(args.out) / "catastro_cache.json"
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        outline = load_outline(args.host_footprint) if args.host_footprint else None
        candidates = from_catastro(args.lat, args.lon, args.max_distance, cache_path, outline)
    scored, best, demand = shortlist(host, candidates, (args.lat, args.lon), args.max_distance, args.shortlist,
                                     args.join_rate, exclude={x for x in [host_id, *args.exclude_refcat] if x}, margin=margin, rank=rank,
                                     dataset=dataset, scenario=args.dataset_scenario,
                                     allow_ineligible=args.allow_ineligible_demand, all_members=args.all_members,
                                     guest_schedule=args.guest_schedule)
    write_outputs(args.out, host["times"], scored, best, demand)
    print(f"{len(scored)} candidates, {len(best)} shortlisted -> {args.out}")
    for r in best:
        print(f"  {r['building_id']}: {r['use_type']}, {r['distance_m']} m, could take {r['fit_kwh']:,} kWh of surplus a year")


if __name__ == "__main__":
    main()
