"""Barcelona district (districte) and neighbourhood (barri) of a point, from the Ajuntament's boundaries.

Open Data BCN dataset "20170706-districtes-barris" (Ajuntament de Barcelona). The barris file is found through the CKAN
API (package_show), not a hard-coded link: the JSON resource whose name has "Barris" in it. It holds one row per barri
with its district and a polygon in ETRS89 / UTM 31N (EPSG:25831, the same as the Catastro index) and in WGS84.
Downloaded once to data/surrogate/atom/ (git-ignored).

    py -m surrogate.districts download
"""
from __future__ import annotations

import json
from functools import lru_cache

from surrogate.catastro_atom import ATOM_DIR

CKAN = "https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_show"
DATASET = "20170706-districtes-barris"
BARRIS = ATOM_DIR / "BarcelonaCiutat_Barris.json"
SOURCE = ATOM_DIR / "districtes_barris_source.json"


def download() -> dict:
    """Find the barris resource through CKAN and save it (once)."""
    import requests
    if BARRIS.exists():
        return json.loads(SOURCE.read_text(encoding="utf-8")) if SOURCE.exists() else {"file": BARRIS.name}
    res = requests.get(CKAN, params={"id": DATASET}, timeout=60).json()["result"]["resources"]
    pick = next(r for r in res if "barris" in (r.get("name") or "").lower() and (r.get("format") or "").upper() == "JSON")
    r = requests.get(pick["url"], timeout=120)
    r.raise_for_status()
    rows = r.json()
    if not rows or "geometria_etrs89" not in rows[0]:
        raise ValueError(f"{pick['name']} has no geometria_etrs89 field")
    ATOM_DIR.mkdir(parents=True, exist_ok=True)
    BARRIS.write_bytes(r.content)
    info = {"dataset": DATASET, "resource": pick["name"], "url": pick["url"], "barris": len(rows),
            "last_modified": pick.get("last_modified") or pick.get("created")}
    SOURCE.write_text(json.dumps(info, indent=1), encoding="utf-8")
    return info


@lru_cache(maxsize=1)
def _barris():
    from shapely import wkt
    from shapely.strtree import STRtree
    rows = json.loads(BARRIS.read_text(encoding="utf-8"))
    polys = [wkt.loads(r["geometria_etrs89"]) for r in rows]
    names = [(r["nom_districte"], r["nom_barri"]) for r in rows]
    return STRtree(polys), polys, names


def available() -> bool:
    return BARRIS.exists()


def tag(x: float, y: float) -> tuple[str | None, str | None]:
    """(district, barri) of a point in EPSG:25831; (None, None) outside every barri."""
    from shapely.geometry import Point
    tree, polys, names = _barris()
    pt = Point(x, y)
    for i in tree.query(pt):
        if polys[i].covers(pt):
            return names[i]
    # a point on the coast or just outside the boundary line: the nearest barri within 50 m (ASSUMPTION)
    i = tree.nearest(pt)
    return names[i] if polys[i].distance(pt) <= 50 else (None, None)


if __name__ == "__main__":
    print(json.dumps(download(), indent=1))
