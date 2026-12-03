"""Ask the Google Solar API where IT would put panels on our two test roofs.

Run on Breno's laptop from the pipeline folder, with the .venv on:
    python google_solar_check.py

It asks for the Google API key once (typed, not shown, not saved anywhere).
It makes 3 Building Insights requests (Google gives 10,000 free per month, so
this costs nothing) and writes, for each building, into examples\\google_solar\\:
    <name>_raw.json        Google's full answer, untouched
    <name>_panels.geojson  every panel Google places, as a rectangle in
                           EPSG:25831 (the same metres as our repo), so it can
                           be laid over our layout and the real panels
and one summary.json with the headline numbers.

Source for the API fields used here:
https://developers.google.com/maps/documentation/solar/reference/rest/v1/buildingInsights/findClosest
"""
import getpass
import json
import math
import os
from pathlib import Path

import requests
from pyproj import Transformer

# lat/lon of each roof. Escola Pere IV and A160 come from our step 01
# building.json files (examples\\cep9_building.json, examples\\a160_building.json).
# Institut Quatre Cantons = middle of its existing-panel blocks in
# examples\\cep9_both\\cep9_yield.json (EPSG:25831 433135, 4583945), converted.
BUILDINGS = {
    "cep9_escola_pere_iv": (41.40458605, 2.20067448),
    "cep9_institut_quatre_cantons": (41.40426846, 2.20004461),
    "a160_almogavers": (41.39920581, 2.19309956),
}

URL = "https://solar.googleapis.com/v1/buildingInsights:findClosest"
OUT = Path(__file__).resolve().parent / "examples" / "google_solar"
TO_UTM = Transformer.from_crs(4326, 25831, always_xy=True)


def ask_google(lat, lon, key):
    # Google sorts imagery into HIGH / MEDIUM / BASE quality. Ask for the best
    # first and step down if a building has none at that level.
    last = None
    for quality in ("HIGH", "MEDIUM", "BASE"):
        r = requests.get(URL, params={
            "location.latitude": lat, "location.longitude": lon,
            "requiredQuality": quality, "key": key}, timeout=60)
        if r.status_code == 200:
            return r.json()
        last = f"{r.status_code} {r.text[:300]}"
        print(f"   no {quality} answer: {last}")
    raise SystemExit(f"Google gave no answer for {lat}, {lon}: {last}")


def panel_rectangle(panel, segment_azimuth, w, h):
    """4 corners (EPSG:25831) of one panel. Google gives the panel centre,
    PORTRAIT or LANDSCAPE, and the roof segment's azimuth (downhill direction).
    PORTRAIT = the long side (height) runs downhill."""
    cx, cy = TO_UTM.transform(panel["center"]["longitude"], panel["center"]["latitude"])
    along, across = (h, w) if panel.get("orientation") == "PORTRAIT" else (w, h)
    a = math.radians(segment_azimuth or 180.0)
    dx, dy = math.sin(a), math.cos(a)          # downhill unit vector (east, north)
    px, py = dy, -dx                           # across the slope
    pts = []
    for s, t in ((1, 1), (1, -1), (-1, -1), (-1, 1), (1, 1)):
        pts.append([round(cx + s * along / 2 * dx + t * across / 2 * px, 2),
                    round(cy + s * along / 2 * dy + t * across / 2 * py, 2)])
    return pts


def main():
    key = os.environ.get("GOOGLE_SOLAR_KEY") or getpass.getpass("Paste your Google API key and press Enter: ").strip()
    OUT.mkdir(parents=True, exist_ok=True)
    summary = {}
    for name, (lat, lon) in BUILDINGS.items():
        print(f"{name} ...")
        data = ask_google(lat, lon, key)
        (OUT / f"{name}_raw.json").write_text(json.dumps(data, indent=1), encoding="utf-8")

        sp = data.get("solarPotential", {})
        w, h = sp.get("panelWidthMeters"), sp.get("panelHeightMeters")
        segs = sp.get("roofSegmentStats", [])
        feats = []
        for i, p in enumerate(sp.get("solarPanels", [])):
            seg = segs[p.get("segmentIndex", 0)] if segs else {}
            feats.append({"type": "Feature",
                          "properties": {"rank": i + 1, "yearly_kwh_dc": p.get("yearlyEnergyDcKwh"),
                                         "segment": p.get("segmentIndex"), "orientation": p.get("orientation"),
                                         "segment_azimuth": seg.get("azimuthDegrees"), "segment_pitch": seg.get("pitchDegrees")},
                          "geometry": {"type": "Polygon",
                                       "coordinates": [panel_rectangle(p, seg.get("azimuthDegrees"), w, h)]}})
        (OUT / f"{name}_panels.geojson").write_text(json.dumps(
            {"type": "FeatureCollection", "crs": {"type": "name", "properties": {"name": "EPSG:25831"}},
             "features": feats}), encoding="utf-8")

        summary[name] = {
            "google_building_name": data.get("name"),
            "google_center": data.get("center"),
            "imagery_date": data.get("imageryDate"),
            "imagery_quality": data.get("imageryQuality"),
            "max_panels": sp.get("maxArrayPanelsCount"),
            "max_array_area_m2": sp.get("maxArrayAreaMeters2"),
            "panel_watts": sp.get("panelCapacityWatts"),
            "panel_size_m": [w, h],
            "panel_life_years": sp.get("panelLifetimeYears"),
            "whole_roof_area_m2": sp.get("wholeRoofStats", {}).get("areaMeters2"),
            "roof_segments": [{"pitch": s.get("pitchDegrees"), "azimuth": s.get("azimuthDegrees"),
                               "area_m2": s.get("stats", {}).get("areaMeters2")} for s in segs],
            "max_yearly_kwh_dc": (sp.get("solarPanelConfigs") or [{}])[-1].get("yearlyEnergyDcKwh"),
            "configs": [{"panels": c.get("panelsCount"), "yearly_kwh_dc": c.get("yearlyEnergyDcKwh")}
                        for c in sp.get("solarPanelConfigs", [])],
        }
        s = summary[name]
        print(f"   imagery {s['imagery_quality']} {s['imagery_date']}: up to {s['max_panels']} panels "
              f"x {s['panel_watts']} W, {s['max_yearly_kwh_dc']} kWh/yr (DC)")
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(f"Done. Files are in {OUT}")


if __name__ == "__main__":
    main()
