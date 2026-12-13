"""Answer step 01's Catastro calls from the local INSPIRE ATOM index (surrogate/catastro_atom.py) instead of the web.

Same structures as the live calls:
  buildings_for_refcat(refcat)     -> (buildings, parts), as step01_select_host.catastro.buildings_for_refcat
  download_parcels(cx, cy, half)   -> [parcel dicts], as step01_select_host.parcels.download_parcels (bbox query)
  buildings_within(outline, m)     -> [(refcat, distance m)] for plots whose buildings are within m, edge to edge

use(mode) patches the two step 01 functions for the duration of a `with` block (inside surrogate/ only; no pipeline
file changes). Step 07's neighbour search (candidates.from_catastro -> parcels_around, dm.building_from_catastro)
and predict's footprint call look these functions up on their modules, so they read the local data:
  local   only the index; a plot or area outside it raises LocalMiss
  A plot inside the box with no building in the bulk file counts as having none, as the extract says (choice:
  13 Dec 2026, 2 of 488 Poblenou candidate plots have a building live but not in the 21 Aug 2026 extract).
  auto    the index first; the live call only for what the index lacks (outside the clip box)
  live    no patch
The bulk files have no per-use m2 (Consulta_DNPRC): that call (the host's floor area by use) stays live, cache first.
"""
from __future__ import annotations

import contextlib
import pickle
from functools import lru_cache

from surrogate.catastro_atom import INDEX

stats = {"local": 0, "live": 0}


class LocalMiss(LookupError):
    """The local index does not cover this plot or area."""


@lru_cache(maxsize=1)
def index():
    from shapely.geometry import box
    from shapely.strtree import STRtree
    if not INDEX.exists():
        raise SystemExit(f"{INDEX} missing: run py -m surrogate.catastro_atom download, then index")
    with open(INDEX, "rb") as f:
        d = pickle.load(f)
    d["parcel_tree"] = STRtree([p["geometry"] for p in d["parcels"]])
    d["parcel_by_ref"] = {p["refcat"]: p for p in d["parcels"]}     # plots without a building, found without a scan
    refs = [r for r, bs in d["buildings"].items() for _ in bs]
    d["building_refs"] = refs
    d["building_tree"] = STRtree([b["footprint"] for bs in d["buildings"].values() for b in bs])
    d["clip"] = box(*d["meta"]["clip_utm"])
    return d


def covers(x0, y0, x1, y1) -> bool:
    from shapely.geometry import box
    return index()["clip"].contains(box(x0, y0, x1, y1))


def buildings_for_refcat(refcat):
    from step01_select_host.catastro import CatastroError
    d = index()
    ref = refcat[:14]
    bs = d["buildings"].get(ref)
    if not bs:
        # a plot inside the box with no building is a real answer, as Catastro's; outside the box we do not know
        p = d["parcel_by_ref"].get(ref)
        if p is not None and d["clip"].contains(p["geometry"]):
            raise CatastroError(f"No building with a footprint found on plot {ref}")
        raise LocalMiss(ref)
    stats["local"] += 1
    return list(bs), list(d["parts"].get(ref, []))


def download_parcels(cx, cy, half=550):
    """Plots whose outline touches the square cx +- half, cy +- half (the WFS bbox query)."""
    from shapely.geometry import box
    if not covers(cx - half, cy - half, cx + half, cy + half):
        raise LocalMiss(f"square around {cx:.0f}, {cy:.0f} leaves the index")
    d = index()
    q = box(cx - half, cy - half, cx + half, cy + half)
    stats["local"] += 1
    return [d["parcels"][i] for i in d["parcel_tree"].query(q) if d["parcels"][i]["geometry"].intersects(q)]


def buildings_within(outline, max_m: float):
    """Plots with a building within max_m of outline (edge to edge), nearest first."""
    d = index()
    best = {}
    for i in d["building_tree"].query(outline.buffer(max_m)):
        ref = d["building_refs"][i]
        geom = d["building_tree"].geometries[i]
        dist = outline.distance(geom)
        if dist <= max_m:
            best[ref] = min(dist, best.get(ref, dist))
    return sorted(best.items(), key=lambda kv: kv[1])


@contextlib.contextmanager
def use(mode: str = "auto"):
    """Patch step 01's buildings_for_refcat and download_parcels with the local index for a `with` block."""
    if mode == "live" or (mode == "auto" and not INDEX.exists()):
        if mode == "auto":
            print(f"note: no local Catastro index ({INDEX.name}): live requests only")
        yield
        return
    from step01_select_host import catastro, parcels
    live_b, live_p = catastro.buildings_for_refcat, parcels.download_parcels

    def b(refcat):
        try:
            return buildings_for_refcat(refcat)
        except LocalMiss:
            if mode == "local":
                raise
            stats["live"] += 1
            return live_b(refcat)

    def p(cx, cy, half=550):
        try:
            return download_parcels(cx, cy, half)
        except LocalMiss:
            if mode == "local":
                raise
            stats["live"] += 1
            return live_p(cx, cy, half)

    catastro.buildings_for_refcat, parcels.download_parcels = b, p
    try:
        yield
    finally:
        catastro.buildings_for_refcat, parcels.download_parcels = live_b, live_p


# ---- the host's floor area by use, from the bulk files (no Consulta_DNPRC request) ----
class NotAHost(LookupError):
    """Residential or agricultural main use: not a host for the AI estimate."""


# INSPIRE currentUse -> (our kind, kind_estimated, the Consulta_DNPRC-style use label our kind rules read).
# ASSUMPTION: public services -> school by default (sports, health and other public services cannot be told apart in
# the bulk file); industrial and retail have no kind of their own and take the office shape (kind_estimated).
PUBLIC_SERVICES_KIND = "school"
SKIP_USES = {"1_residential", "2_agriculture"}


def kind_of_use(current_use: str) -> tuple[str, bool]:
    if current_use in SKIP_USES:
        raise NotAHost(current_use)
    return {"4_1_office": ("office", False), "4_3_publicServices": (PUBLIC_SERVICES_KIND, False),
            "3_industrial": ("office", True), "4_2_retail": ("office", True)}.get(current_use, ("office", True))


USE_LABEL = {"office": "OFICINA", "school": "ENSENANZA", "sports": "DEPORTIVO"}


def host_bulk(refcat: str) -> dict:
    """Kind, floor area and m2 per use of a host plot from the bulk Buildings data: the official area (value) of its
    buildings, or, when value is missing, its building parts' footprint x floors above ground."""
    buildings, parts = buildings_for_refcat(refcat)
    main = max(buildings, key=lambda b: b["footprint"].area)
    kind, estimated = kind_of_use(main["current_use"] or "")
    official = [b.get("official_area_m2") for b in buildings]
    if all(official):
        area, how = sum(official), "official area (value) of the Catastro bulk Buildings"
    else:
        area = sum(p["footprint"].area * (p["floors_above_ground"] or 0) for p in parts if p["footprint"] is not None)
        how = "Catastro bulk building parts: footprint x floors above ground (no official area)"
    label = USE_LABEL[kind] if not estimated else {"3_industrial": "INDUSTRIAL", "4_2_retail": "COMERCIO"}.get(
        main["current_use"], "OTROS")
    return {"kind": kind, "kind_estimated": estimated, "current_use": main["current_use"], "floor_m2": round(area),
            "uses": {label: round(area)}, "floor_source": how}


def host_use_area_estimate(refcat: str) -> dict:
    """m2 per Catastro use, the same structure as the live Consulta_DNPRC call (run_all_properties.use_floor's uses),
    built from the bulk files: {use label: m2}."""
    return host_bulk(refcat)["uses"]
