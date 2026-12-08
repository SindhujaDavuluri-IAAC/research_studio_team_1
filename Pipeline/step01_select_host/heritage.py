"""Heritage flag: is the building in Barcelona's protected-heritage catalogue?

Source (8 Dec 2026): Open Data BCN, "Catàleg del patrimoni arquitectònic protegit" (CC BY 4.0),
https://opendata-ajuntament.barcelona.cat/data/en/dataset/patrimoni-arquitectonic-protegit
Its 3 resources (CKAN package_show): a WMS, a DGN and a zipped shapefile. The shapefile's polygon layer
(..._POLIGONS_V.shp, EPSG:25831, 6,954 polygons) has geometry but no cadastral reference, so the flag goes by
polygon overlap with the building outline. A layer that does carry a cadastral reference (a field named like
refcat / REF_CAT) is matched by reference first.

    python -m step01_select_host.heritage --shp <unzipped ..._POLIGONS_V.shp> --out data/heritage/bcn_patrimoni.geojson
    python -m step01_select_host.find_building "<address>" --heritage data/heritage/bcn_patrimoni.geojson

--heritage takes that GeoJSON (or the .shp itself, or any GeoJSON of protected buildings). With no file the
flag is None ("unknown").
"""
import argparse
import json
import struct
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry import Polygon, mapping, shape
from shapely.ops import unary_union

# the catalogue's NIVELL codes -> (protected?, level). The source text has lost its accents (stored as U+FFFD),
# so the labels are written out here from the catalogue's own categories.
# ASSUMPTION: the "entorn de protecció" polygons (surroundings of an A or B building) do not protect the building
# itself, so they give protected = False but keep the level, because works there still need a heritage review.
LEVELS = {
    "CPA_01_PL": (True, "A: Bé cultural d'interès nacional (BCIN)"),
    "CPA_02_PL": (True, "B: Bé cultural d'interès local (BCIL)"),
    "CPA_03_PL": (True, "C: Bé d'interès urbanístic"),
    "CPA_09_PL": (True, "Element protegit sense nivell"),
    "CPA_12_PL": (True, "Conjunt protegit"),
    "CPA_10_PL": (False, "Entorn de protecció A (surroundings of a BCIN)"),
    "CPA_11_PL": (False, "Entorn de protecció B (surroundings of a BCIL)"),
}
RANK = list(LEVELS)                 # first = strongest protection
MIN_OVERLAP = 0.2                   # share of the outline a polygon must cover (as before 8 Dec 2026)
REFCAT_KEYS = ("refcat", "REFCAT", "REF_CAT", "ref_cat", "referencia_catastral", "REFERENCIA")
KEEP = ("ID", "NIVELL", "DENOMIN", "DISTRICTE", "EPOCA", "ESTIL")


def _text(raw):
    try:
        return raw.decode("utf-8").strip()
    except UnicodeDecodeError:      # a few records are Latin-1
        return raw.decode("latin-1").strip()


def read_dbf(path):
    b = Path(path).read_bytes()
    n, hlen, rlen = struct.unpack("<IHH", b[4:12])
    fields = [(b[i:i + 11].split(b"\0")[0].decode(), b[i + 16]) for i in range(32, hlen - 1, 32)]
    rows = []
    for k in range(n):
        r, o, row = b[hlen + k * rlen + 1: hlen + (k + 1) * rlen], 0, {}
        for name, ln in fields:
            row[name] = _text(r[o:o + ln])
            o += ln
        rows.append(row)
    return [f[0] for f in fields], rows


def read_shp_polygons(path):
    """A polygon shapefile (type 5) -> [shapely geometry]; rings are grouped into polygons by containment."""
    b = Path(path).read_bytes()
    if struct.unpack("<i", b[32:36])[0] != 5:
        raise SystemExit(f"{path}: not a polygon shapefile")
    out, pos = [], 100
    while pos < len(b):
        _, length = struct.unpack(">ii", b[pos:pos + 8])
        rec = b[pos + 8: pos + 8 + 2 * length]
        pos += 8 + 2 * length
        if struct.unpack("<i", rec[:4])[0] == 0:
            out.append(None)
            continue
        nparts, npoints = struct.unpack("<ii", rec[36:44])
        parts = list(struct.unpack(f"<{nparts}i", rec[44:44 + 4 * nparts])) + [npoints]
        pts = np.frombuffer(rec[44 + 4 * nparts: 44 + 4 * nparts + 16 * npoints], "<f8").reshape(-1, 2)
        rings = [Polygon(pts[parts[i]:parts[i + 1]]).buffer(0) for i in range(nparts)]
        # outer rings are clockwise in a shapefile, holes anticlockwise: the symmetric difference handles both
        geom = rings[0]
        for r in rings[1:]:
            geom = geom.symmetric_difference(r)
        out.append(geom)
    return out


def shapefile_layer(shp):
    """The catalogue shapefile -> [(geometry, properties)] with the level added."""
    _, rows = read_dbf(Path(shp).with_suffix(".dbf"))
    geoms = read_shp_polygons(shp)
    layer = []
    for g, row in zip(geoms, rows):
        if g is None or g.is_empty:
            continue
        protected, level = LEVELS.get(row.get("NIVELL"), (True, row.get("SCONJ_DESC") or row.get("NIVELL")))
        layer.append((g, {**{k: row.get(k) for k in KEEP}, "protected": protected, "level": level}))
    return layer


def to_geojson(layer, out):
    fc = {"type": "FeatureCollection", "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::25831"}},
          "_about": "Open Data BCN, Catàleg del patrimoni arquitectònic protegit (CC BY 4.0), polygon layer; "
                    "levels from step01_select_host/heritage.py LEVELS",
          "features": [{"type": "Feature", "properties": p,
                        "geometry": mapping(shapely.set_precision(g, 0.1))} for g, p in layer]}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def load_protected(path, source_crs=None, target_crs="EPSG:25831"):
    """[(geometry in EPSG:25831, properties)] from a .shp (the catalogue) or a GeoJSON. A GeoJSON's own "crs"
    member is used when present, else source_crs, else EPSG:4326."""
    if str(path).lower().endswith(".shp"):
        return shapefile_layer(path)
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    crs = source_crs or ((data.get("crs") or {}).get("properties") or {}).get("name") or "EPSG:4326"
    if "25831" in crs:
        to_utm = None
    else:
        t = Transformer.from_crs(crs, target_crs, always_xy=True)
        to_utm = lambda xy: np.column_stack(t.transform(xy[:, 0], xy[:, 1]))
    shapes = []
    for feat in data.get("features", []):
        if feat.get("geometry"):
            geom = shape(feat["geometry"])
            shapes.append((shapely.transform(geom, to_utm) if to_utm else geom, feat.get("properties", {})))
    return shapes


def _refcat(props):
    for k in REFCAT_KEYS:
        if props.get(k):
            return str(props[k])[:14]
    return None


def heritage_match(footprint, protected, refcat=None):
    """-> (protected, level, properties of the deciding feature) or (None, None, None) with no layer.
    By cadastral reference first (when the layer has one), else by polygon overlap with the outline
    (a polygon must cover at least MIN_OVERLAP of it); the strongest level wins."""
    if protected is None:
        return None, None, None
    hits = [p for _, p in protected if refcat and _refcat(p) == refcat[:14]] if refcat else []
    if not hits and footprint is None:
        return None, None, None      # no outline and no reference match: unknown, not "not protected"
    if not hits:
        hits = [p for g, p in protected
                if g.intersects(footprint) and g.intersection(footprint).area > MIN_OVERLAP * footprint.area]
    if not hits:
        return False, None, None
    best = min(hits, key=lambda p: RANK.index(p["NIVELL"]) if p.get("NIVELL") in RANK else len(RANK))
    return bool(best.get("protected", True)), best.get("level"), {**best, "matched_by": "refcat" if refcat and _refcat(best) else "polygon"}


def heritage_flag(footprint, protected, refcat=None):
    """Return (flag, properties of the matching feature or None); see heritage_match."""
    flag, _, props = heritage_match(footprint, protected, refcat)
    return flag, props


def check_maps(layer, maps):
    """Print the flag for every outline in step 01 case maps (cases/<case>_map.geojson, WGS84; the host's roofs
    of one plot are joined into one outline) -> [(case, id, refcat, protected, level, name)]."""
    t = Transformer.from_crs("EPSG:4326", "EPSG:25831", always_xy=True)
    to_utm = lambda xy: np.column_stack(t.transform(xy[:, 0], xy[:, 1]))
    rows = []
    for m in maps:
        data = json.loads(Path(m).read_text(encoding="utf-8"))
        case = Path(m).name.removesuffix("_map.geojson")
        groups = {}
        for f in data["features"]:
            p = f["properties"]
            key = ("host", p.get("refcat")) if p.get("role") == "host" else (p.get("id"), p.get("refcat"))
            groups.setdefault(key, []).append(shapely.transform(shape(f["geometry"]), to_utm))
        for (fid, refcat), geoms in groups.items():
            flag, level, props = heritage_match(unary_union(geoms), layer, refcat)
            rows.append((case, fid, refcat, flag, level, (props or {}).get("DENOMIN")))
            print(f"{case:15} {fid:16} {refcat or '-':15} protected={flag!s:5} level={level or '-'}"
                  + (f"  ({props.get('DENOMIN')})" if props else ""))
    return rows


def main():
    ap = argparse.ArgumentParser(description="Barcelona heritage catalogue: shapefile -> GeoJSON for --heritage")
    ap.add_argument("--shp", help="the unzipped ..._POLIGONS_V.shp from Open Data BCN")
    ap.add_argument("--out", default="data/heritage/bcn_patrimoni.geojson")
    ap.add_argument("--check", nargs="+", help="step 01 case maps to flag (with --layer)")
    ap.add_argument("--layer", default="data/heritage/bcn_patrimoni.geojson")
    args = ap.parse_args()
    if args.shp:
        layer = shapefile_layer(args.shp)
        to_geojson(layer, args.out)
        print(f"{len(layer)} polygons -> {args.out}")
    if args.check:
        check_maps(load_protected(args.layer), args.check)


if __name__ == "__main__":
    main()
