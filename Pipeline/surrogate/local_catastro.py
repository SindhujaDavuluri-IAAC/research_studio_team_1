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
        p = next((p for p in d["parcels"] if p["refcat"] == ref), None)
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
