"""Catastro's official bulk download (INSPIRE ATOM) for Barcelona, so the AI beta needs no live per-building requests.

    py -m surrogate.catastro_atom download     # buildings + cadastral parcels zips -> data/surrogate/atom/
    py -m surrogate.catastro_atom index        # -> data/surrogate/atom/barcelona_index.pkl (Poblenou box + 200 m)

Source: Direccion General del Catastro, INSPIRE download service (ATOM),
https://www.catastro.hacienda.gob.es/webinspire/index_eng.html. Free of charge, with the D. G. del Catastro named as
author and owner of the information. The data folder is git-ignored (its own .gitignore).
"""
from __future__ import annotations

import argparse
import json
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

from surrogate.collect_runs import DATA

ATOM_DIR = DATA / "surrogate" / "atom"
FEEDS = {"buildings": "https://www.catastro.hacienda.gob.es/INSPIRE/buildings/ES.SDGC.BU.atom.xml",
         "parcels": "https://www.catastro.hacienda.gob.es/INSPIRE/CadastralParcels/ES.SDGC.CP.atom.xml",
         "addresses": "https://www.catastro.hacienda.gob.es/INSPIRE/Addresses/ES.SDGC.AD.atom.xml"}   # 14 Dec 2026
PROVINCE = "08"
MUNICIPALITY = "BARCELONA"
TIMEOUT, RETRIES = 120, 3
A = "{http://www.w3.org/2005/Atom}"


def _get(url, **kw):
    last = None
    for attempt in range(RETRIES):
        try:
            r = requests.get(url, timeout=TIMEOUT, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            last = e
            print(f"  {url}: {e} (try {attempt + 1} of {RETRIES})")
            time.sleep(10 * (attempt + 1))
    raise last


def _entries(xml_text):
    root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    for e in root.iter(f"{A}entry"):
        yield {"title": (e.findtext(f"{A}title") or "").strip(), "updated": e.findtext(f"{A}updated"),
               "links": [l.get("href") for l in e.iter(f"{A}link") if l.get("href")]}


def find_zip(layer: str) -> dict:
    """Top feed -> the province 08 feed (link read from the feed) -> the BARCELONA municipality entry's zip."""
    top = _get(FEEDS[layer]).text
    prov = next(h for e in _entries(top) for h in e["links"]
                if re.search(rf"/{PROVINCE}/[^/]*atom_{PROVINCE}\.xml$", h, re.I))
    prov = prov.replace("http://", "https://")
    for e in _entries(_get(prov).text):
        if re.match(rf"^\d{{5}}-{MUNICIPALITY}\b", e["title"]):
            z = next(h for h in e["links"] if h.lower().endswith(".zip"))
            return {"layer": layer, "top_feed": FEEDS[layer], "province_feed": prov, "entry": e["title"],
                    "zip": z, "feed_updated": e["updated"]}
    raise SystemExit(f"no {MUNICIPALITY} entry in {prov}")


def download():
    ATOM_DIR.mkdir(parents=True, exist_ok=True)
    gi = ATOM_DIR / ".gitignore"
    if not gi.exists():
        gi.write_text("*\n", encoding="utf-8")
    log = []
    for layer in FEEDS:
        info = find_zip(layer)
        head = requests.head(info["zip"], timeout=TIMEOUT, allow_redirects=True)
        size = int(head.headers.get("Content-Length") or 0)
        print(f"{layer}: {info['zip']} ({size / 1e6:.1f} MB by HEAD), feed updated {info['feed_updated']}")
        path = ATOM_DIR / Path(info["zip"]).name
        if path.exists() and size and path.stat().st_size == size:
            print(f"  already here: {path.name}")
        else:
            t0 = time.time()
            r = _get(info["zip"], stream=True)
            tmp = path.with_suffix(".part")
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
            tmp.replace(path)
            print(f"  -> {path.name}: {path.stat().st_size / 1e6:.1f} MB in {time.time() - t0:.0f} s")
        log.append({**info, "file": path.name, "bytes": path.stat().st_size, "head_bytes": size,
                    "downloaded": time.strftime("%Y-%m-%d")})
    (ATOM_DIR / "download.json").write_text(json.dumps(log, indent=2), encoding="utf-8")
    return log


# ---- Part 2: a local index of the Poblenou box + 200 m ----
CLIP = {"lat": (41.390, 41.414), "lon": (2.182, 2.218)}   # ASSUMPTION: Poblenou box (41.392-41.412, 2.185-2.215) + ~200 m
INDEX = ATOM_DIR / "barcelona_index.pkl"
CITY_INDEX = ATOM_DIR / "barcelona_city_index.pkl"     # the whole municipality (no clip box)
MARGIN_M = 300.0     # a feature is kept when its first coordinate is this close to the clip box (it is then clipped
                     # exactly on its parsed geometry)


def clip_bounds_utm():
    from pyproj import Transformer
    t = Transformer.from_crs("EPSG:4326", "EPSG:25831", always_xy=True).transform
    xs, ys = zip(*(t(lon, lat) for lat in CLIP["lat"] for lon in CLIP["lon"]))
    return min(xs), min(ys), max(xs), max(ys)


def _first_xy(elem):
    """First coordinate pair of a feature (envelope corner, point or ring), without parsing the geometry."""
    for e in elem.iter():
        tag = e.tag.rsplit("}", 1)[-1]
        if tag in ("lowerCorner", "pos", "posList") and e.text:
            v = e.text.split()
            return float(v[0]), float(v[1])
    return None


def _stream(zip_path, member, feature_tag, box):
    """Yield each feature of a big GML (as a small GML text) whose first coordinate is near the box."""
    import zipfile
    with zipfile.ZipFile(zip_path) as z, z.open(member) as f:
        ctx = ET.iterparse(f, events=("start", "end"))
        _, root = next(ctx)
        for ev, el in ctx:
            if ev != "end" or el.tag.rsplit("}", 1)[-1] != feature_tag:
                continue
            xy = _first_xy(el) if box else None
            if box is None or (xy and box[0] - MARGIN_M <= xy[0] <= box[2] + MARGIN_M
                               and box[1] - MARGIN_M <= xy[1] <= box[3] + MARGIN_M):
                yield ET.tostring(el, encoding="unicode")
            el.clear()
            root.clear()       # drop the finished features: the files are hundreds of MB


def build_index(atom_dir: Path | None = None, out: Path | None = None, city: bool = False):
    """Buildings, building parts and parcels of the clip box, parsed with step 01's own parsers.
    atom_dir / out: other folders (the offline test builds an index from a tiny hand-made GML)."""
    atom_dir, out = atom_dir or ATOM_DIR, out or (CITY_INDEX if city else INDEX)
    import pickle
    from shapely.geometry import box as shp_box
    from step01_select_host import catastro, parcels
    t0 = time.time()
    if city:     # the whole municipality: every feature, and a clip box as big as Barcelona's extent
        bounds = None
        clip = shp_box(400000, 4560000, 450000, 4600000)
    else:
        x0, y0, x1, y1 = bounds = clip_bounds_utm()
        clip = shp_box(x0, y0, x1, y1)
    bu = atom_dir / "A.ES.SDGC.BU.08900.zip"
    cp = atom_dir / "A.ES.SDGC.CP.08900.zip"
    buildings = {}
    for g in _stream(bu, "A.ES.SDGC.BU.08900.building.gml", "Building", bounds):
        root = ET.fromstring(g)
        for b in catastro.parse_buildings(g):
            if b["footprint"] is None or not b["footprint"].intersects(clip):
                continue
            area = catastro._first_text(root, "value")
            b["official_area_m2"] = float(area) if area else None
            buildings.setdefault(b["id"][:14], []).append(b)
    print(f"buildings: {sum(map(len, buildings.values()))} on {len(buildings)} plots ({time.time() - t0:.0f} s)")
    parts = {}
    for g in _stream(bu, "A.ES.SDGC.BU.08900.buildingpart.gml", "BuildingPart", bounds):
        for p in catastro.parse_building_parts(g):
            if p["footprint"] is not None and p["footprint"].intersects(clip):
                parts.setdefault(p["id"][:14], []).append(p)
    print(f"building parts: {sum(map(len, parts.values()))} ({time.time() - t0:.0f} s)")
    plots = {}
    for g in _stream(cp, "A.ES.SDGC.CP.08900.cadastralparcel.gml", "CadastralParcel", bounds):
        for p in parcels.parse_parcels(g):
            if p["geometry"].intersects(clip):
                plots.setdefault(p["refcat"], p)
    print(f"parcels: {len(plots)} ({time.time() - t0:.0f} s)")
    for ref, bs in buildings.items():
        floors = [p["floors_above_ground"] for p in parts.get(ref, []) if p["floors_above_ground"]]
        for b in bs:
            b["floors_max"] = max(floors) if floors else None
    meta = {"clip_latlon": None if city else CLIP, "clip_utm": tuple(clip.bounds), "city": city, "made": time.strftime("%Y-%m-%d %H:%M"),
            "sources": json.loads((atom_dir / "download.json").read_text(encoding="utf-8"))
            if (atom_dir / "download.json").exists() else [],
            "counts": {"plots_with_buildings": len(buildings), "buildings": sum(map(len, buildings.values())),
                       "building_parts": sum(map(len, parts.values())), "parcels": len(plots)},
            "seconds": round(time.time() - t0)}
    with open(out, "wb") as f:
        pickle.dump({"meta": meta, "buildings": buildings, "parts": parts, "parcels": list(plots.values())}, f)
    print(json.dumps(meta["counts"]), f"-> {out} ({out.stat().st_size / 1e6:.1f} MB, {meta['seconds']} s)")
    return meta


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=["download", "index"])
    ap.add_argument("--city", action="store_true", help="index the whole municipality (barcelona_city_index.pkl)")
    a = ap.parse_args(argv)
    if a.what == "download":
        return download()
    return build_index(city=a.city)


if __name__ == "__main__":
    main()
