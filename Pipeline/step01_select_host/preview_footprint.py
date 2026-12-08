"""Preview picture to check a step 01 footprint by eye (3 Dec 2026).

    python -m step01_select_host.preview_footprint --geojson data\\host\\p180.geojson --lat 41.40027897 --lon 2.19680451 --out data\\host\\p180_footprint_check.png

Draws the Catastro (or LiDAR-traced) footprint in red and the address point as a yellow cross on the ICGC
orthophoto (ortofoto_color_vigent, CC BY 4.0), with 25 m around it. The address point is an address point,
not a parcel: if the red outline is not the building at the cross, the footprint is the wrong building.
"""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw
from pyproj import Transformer

from step02_pv_capacity.ortho import get_ortho

MARGIN_M = 25.0      # space around the footprint, so the neighbours are visible
PIXEL_M = 0.25       # about the orthophoto's own resolution


def _rings(geom):
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    return [ring for poly in polys for ring in poly]


def preview(geojson, lat, lon, out, title=""):
    rings = [r for f in json.loads(Path(geojson).read_text(encoding="utf-8"))["features"] for r in _rings(f["geometry"])]
    xs = [p[0] for r in rings for p in r]
    ys = [p[1] for r in rings for p in r]
    px, py = Transformer.from_crs(4326, 25831, always_xy=True).transform(lon, lat)
    minx, maxx = min(xs + [px]) - MARGIN_M, max(xs + [px]) + MARGIN_M
    miny, maxy = min(ys + [py]) - MARGIN_M, max(ys + [py]) + MARGIN_M
    w, h = int((maxx - minx) / PIXEL_M), int((maxy - miny) / PIXEL_M)
    img = Image.fromarray(get_ortho(SimpleNamespace(bounds=(minx, miny, maxx, maxy), width=w, height=h)))
    d = ImageDraw.Draw(img)
    to_px = lambda x, y: ((x - minx) / PIXEL_M, (maxy - y) / PIXEL_M)
    for r in rings:
        d.line([to_px(*p[:2]) for p in r], fill=(255, 40, 40), width=3)
    cx, cy = to_px(px, py)
    d.line([(cx - 12, cy), (cx + 12, cy)], fill=(255, 230, 0), width=3)
    d.line([(cx, cy - 12), (cx, cy + 12)], fill=(255, 230, 0), width=3)
    if title:
        d.rectangle([0, 0, w, 22], fill=(0, 0, 0))
        d.text((6, 5), title, fill=(255, 255, 255))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--geojson", required=True, help="step 01 building.geojson (EPSG:25831)")
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    print(preview(a.geojson, a.lat, a.lon, a.out, a.title))


if __name__ == "__main__":
    main()
