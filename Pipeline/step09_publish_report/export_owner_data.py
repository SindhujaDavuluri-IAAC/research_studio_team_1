"""Data for the owner view of the website (UI/index.html, 2 Dec 2026).

The owner view (layout and user journey taken from Sindhuja's "web2" interface in
https://github.com/SindhujaDavuluri-IAAC/rooftops_repowered_v2, ui/web2) lists the studied buildings, flies the map
to the one chosen and shows its roof, sharing and investment. This writes, into UI/data/:

- buildings.json: the list the owner view searches (name, address, kind, position, files);
- <id>_owner.json: the roof study in longitude/latitude for the map (building outline, every layout's panels with
  its totals, and the real panel blocks when known), converted from EPSG:25831 with pyproj.

Sharing and investment come from a full site data file (site_data.json, CEP9) when one is given with --data;
a roof-only building (A160) shows them as pending.

    python -m step09_publish_report.export_owner_data --id cep9 --name "Institut Quatre Cantons" --address "Carrer de Batista 1, Barcelona (Poblenou)" --kind "School · CEP9 energy community" --lat 41.404361 --lon 2.2 --data site_data.json
    python -m step09_publish_report.export_owner_data --id a160 --name "A160" --address "Carrer dels Almogàvers 160, Barcelona" --kind "Office" --lat 41.39920581 --lon 2.19309956 --yield data\\pv\\a160_blocks_yield.json --footprints step01_select_host\\cases\\a160_map.geojson --usable data\\roof\\a160_good_usable.geojson --note "..."
"""
import argparse
import json
from pathlib import Path

from pyproj import Transformer

from step02_pv_capacity.roof_source import NOTE, NOTE_CHECK, PVGIS_ONLY

from .export_site_data import layout_variants
from .update_roof import _rings

WEB = Path(__file__).resolve().parents[2] / "UI" / "data"
_TO_LONLAT = Transformer.from_crs("EPSG:25831", "EPSG:4326", always_xy=True).transform


def _ll(ring):
    """[[x, y], ...] in EPSG:25831 -> closed [[lon, lat], ...] rounded to ~1 cm."""
    pts = [[round(c, 7) for c in _TO_LONLAT(x, y)] for x, y in ring]
    if pts and pts[0] != pts[-1]:
        pts.append(pts[0])
    return pts


def _fc(features):
    return {"type": "FeatureCollection", "features": features}


def _poly(ring, **props):
    return {"type": "Feature", "properties": props, "geometry": {"type": "Polygon", "coordinates": [_ll(ring)]}}


def owner_map(roof, azimuth_deg=None):
    """The owner-view file for one building from a website roof block (site_data.json "roof", or roof_section())."""
    out = {"outline": _fc([_poly(o["c"]) for o in roof.get("outlines", [])]),
           "usable": _fc([_poly(u["c"]) for u in roof.get("usable_areas", [])]),
           "azimuth_deg": roof.get("azimuth_deg", azimuth_deg), "layouts": {}, "real": None,
           # lidar / pvgis_only (step02 roof_source.py); the website puts an asterisk on every pvgis_only number
           "roof_source": roof.get("roof_source") or "lidar"}
    if out["roof_source"] == PVGIS_ONLY:
        out["roof_source_note"] = f"{roof.get('roof_source_note') or NOTE} {NOTE_CHECK}"
    for v in roof.get("variants", []):
        if v.get("actual"):
            out["real"] = {"panels": v["panels"], "kwp": v["kwp"], "yearly_kwh": v["yearly_kwh"],
                           "kwh_per_kwp": v.get("kwh_per_kwp"), "blocks": v.get("blocks"), "source": v.get("source"),
                           "source_url": v.get("source_url"), "traced_by": v.get("traced_by"),
                           "blocks_not_in_use": v.get("blocks_not_in_use", 0),
                           "outline": _fc([_poly(t["c"], name=t.get("name", ""), in_use=t.get("in_use", True),
                                                  **({"note": t["note"]} if t.get("note") else {}))
                                            for t in v.get("traced", [])])}
            continue
        feats = []
        for k, p in enumerate(v.get("panel_list", [])):
            if p.get("c"):
                # half 0 points to the same side (east or west) as the headline azimuth, which the website's key names;
                # parts at different angles do not all start a pair on that side (10 Dec 2026)
                half = k % 2 if p.get("az") is None else int((p["az"] % 360 < 180) != (out["azimuth_deg"] % 360 < 180))
                feats.append(_poly(p["c"][:4], kwh=p.get("k"), half=half))
        out["layouts"][f"{v['panel_wp']}_{v['option']}"] = {
            "panel_wp": v["panel_wp"], "option": v["option"], "name": v["name"], "rule": v.get("rule"),
            "panel": v.get("panel"), "panels": v["panels"], "kwp": v["kwp"], "yearly_kwh": v["yearly_kwh"],
            "kwh_per_kwp": v.get("kwh_per_kwp"), "blocks": v.get("blocks"), "monthly_kwh": v.get("monthly_kwh"),
            "mean_shade_loss": v.get("mean_shade_loss"), "geojson": _fc(feats),
            # 7 Dec 2026: Panel orientation ("ew" East-West pairs at 10 deg, or "south" rows at their best tilt)
            "orientation": v.get("orientation") or "ew", "tilt_deg": v.get("tilt_deg"),
            **({"tilt_table": v["tilt_table"]} if v.get("tilt_table") else {})}
    return out


def roof_section(yield_json, footprints=None, usable=()):
    """A website roof block from a step 03 yield file (layouts, outline from step 01, usable roof from step 02)."""
    y = json.loads(Path(yield_json).read_text(encoding="utf-8"))
    return {"azimuth_deg": y["yield"]["azimuth_deg"], "usable_m2": y.get("usable_area_m2"),
            "roof_source": y.get("roof_source") or "lidar", "roof_source_note": y.get("roof_source_note"),
            "variants": layout_variants(y),
            "outlines": _rings(footprints, to_utm=True, only_role="host") if footprints else [],
            "usable_areas": [r for u in usable for r in _rings(u, tol=0.3)]}


def existing_pv(step02_json):
    """Panels already on the roof, from a step 02 read_roof run (<out>.json and <out>_existing_panels.geojson):
    {checked, panels, m2, outline (lon/lat)}. They are never added to our output (team rule, 3 Dec 2026)."""
    r = json.loads(Path(step02_json).read_text(encoding="utf-8"))["roof"]
    checked = bool(r.get("existing_pv_checked", r.get("existing_panels_m2") is not None))
    out = {"checked": checked, "panels": r.get("existing_panels_estimate"), "m2": r.get("existing_panels_m2"),
           "lidar_checked": r.get("roof_source", "lidar") == "lidar", "outline": _fc([])}
    geo = Path(str(step02_json)[:-len(".json")] + "_existing_panels.geojson")
    if checked and geo.exists():
        out["outline"] = _fc([_poly(f["geometry"]["coordinates"][0]) for f in
                              json.loads(geo.read_text(encoding="utf-8"))["features"]])
    return out


def case_neighbours(case):
    """The candidate guests of a step 01 case (cases/<case>.json), with whether our demand model covers each one
    (step05 baseline_profiles.demand_model_fit), for the owner view's sharing tab. Also the host's own check."""
    from step01_select_host.cases import load_case
    from step05_forecast_demand.baseline_profiles import demand_model_fit
    c = load_case(case)
    host_use = (c["host"].get("roofs") or [{}])[0].get("current_use")
    out = {"host_fit": None, "neighbours": []}
    for q in c.get("participants", []):
        fit = demand_model_fit(q.get("building_use"), q.get("current_use") or (host_use if q.get("role") == "host self-use" else None),
                               q.get("dwellings_catastro"), q.get("dwellings_source_says"),
                               use_type=q.get("use_type"), dwellings=q.get("dwellings"))
        if q.get("role") == "host self-use":
            out["host_fit"] = fit
            continue
        out["neighbours"].append({"id": q["id"], "name": q["name"], "building_use": q.get("building_use"),
                                  "address": q.get("address"), "distance_m": q.get("distance_m"), "refcat": q.get("refcat"),
                                  "source": q.get("building_use_source") or q.get("source"), "fit": fit})
    return out


# every building but CEP9 (our compare case with real panels): team rule, 3 Dec 2026; SOURCES.md "Roof treated as empty"
ROOF_ASSUMPTION = "Study assumption: the roof is treated as empty; any existing panels are ignored (ASSUMPTION)."


def upsert_building(entry, path=WEB / "buildings.json"):
    """Add or replace one building in UI/data/buildings.json (kept in the order they were added).
    A building's "full" file is kept when the new entry has none."""
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"buildings": []}
    old = next((b for b in data["buildings"] if b["id"] == entry["id"]), None)
    if old and not entry.get("full") and old.get("full") and not entry.get("pending"):
        entry = {**entry, "full": old["full"]}    # a roof-only rerun keeps the case file update_roi set (e.g. a160_case.json)
    data["buildings"] = [b for b in data["buildings"] if b["id"] != entry["id"]] + [entry]
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return data


def main():
    ap = argparse.ArgumentParser(description="Owner-view data: the building list and one map file per building")
    ap.add_argument("--id", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--address", required=True)
    ap.add_argument("--kind", required=True)
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--data", help="full site data file in UI/data (e.g. site_data.json): roof, sharing, investment")
    ap.add_argument("--yield", dest="yield_json", help="step 03 yield file, for a roof-only building")
    ap.add_argument("--footprints", help="step 01 case map (cases/<case>_map.geojson), with --yield")
    ap.add_argument("--usable", action="append", default=[], help="step 02 <out>_usable.geojson, with --yield")
    ap.add_argument("--note", default="", help="one sentence shown with the roof study")
    ap.add_argument("--case", help="step 01 case (cases/<case>.json): its candidate guests and the demand-model check")
    ap.add_argument("--roof-json", help="step 02 read_roof <out>.json: the panels already on the roof (count, m2, outline)")
    ap.add_argument("--empty-yield", help="a second step 03 yield file with the roof treated as empty (HYPOTHETICAL): "
                                          "shown as 'Treated as empty' next to the free-roof layouts")
    ap.add_argument("--empty-usable", action="append", default=[], help="step 02 usable area of the empty-roof run")
    ap.add_argument("--terraces-m2", type=float, help="lower roofs left out (step 02 lower_roof_m2), shown as 'terraces (not used)'")
    ap.add_argument("--treated-empty", action="store_true",
                    help="show the study assumption 'the roof is treated as empty' (every building but CEP9)")
    ap.add_argument("--main-option", choices=["neat", "max"], help="layout the website opens on (default neat; max where no "
                                                                 "neat block fits)")
    ap.add_argument("--pending", help="why the building stopped at a step (shown on the tabs that have no result)")
    a = ap.parse_args()
    if a.data:
        roof = json.loads((WEB / a.data).read_text(encoding="utf-8"))["roof"]
    elif a.yield_json:
        roof = roof_section(a.yield_json, a.footprints, a.usable)
    else:
        ap.error("give --data (full site data file) or --yield (roof-only building)")
    m = owner_map(roof)
    m["usable_m2"] = roof.get("usable_m2")
    m["note"] = a.note
    if a.roof_json:
        m["existing_pv"] = existing_pv(a.roof_json)
    if a.empty_yield:
        e = owner_map(roof_section(a.empty_yield, a.footprints, a.empty_usable))
        m["layouts_empty"] = e["layouts"]
        m["usable_empty_m2"] = json.loads(Path(a.empty_yield).read_text(encoding="utf-8")).get("usable_area_m2")
    if a.case:
        m.update(case_neighbours(a.case))
    if a.terraces_m2 is not None:
        from step02_pv_capacity.lidar_roof import LOWER_ROOF_DROP_M
        m["terraces_m2"], m["terrace_drop_m"] = round(a.terraces_m2, 1), LOWER_ROOF_DROP_M
    if a.main_option:
        m["main_option"] = a.main_option
    if a.treated_empty:
        m["roof_assumption"] = ROOF_ASSUMPTION
    (WEB / f"{a.id}_owner.json").write_text(json.dumps(m, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    out = upsert_building({"id": a.id, "name": a.name, "address": a.address, "kind": a.kind, "lat": a.lat, "lon": a.lon,
                           "map": f"{a.id}_owner.json", "full": a.data,
                           **({"pending": a.pending} if a.pending else {})})
    print(f"{WEB / 'buildings.json'}: {[b['id'] for b in out['buildings']]}; layouts {sorted(m['layouts'])}; "
          f"real plant {'yes' if m['real'] else 'no'}")


if __name__ == "__main__":
    main()
