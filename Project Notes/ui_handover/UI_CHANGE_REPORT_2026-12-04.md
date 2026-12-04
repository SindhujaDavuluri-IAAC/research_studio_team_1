# UI change report — 4 December 2026

## Experiments implemented

1. **Building map comparison:** OpenStreetMap 3D Buildings (Esri-hosted SceneLayer) is the default visible city layer. A compact control switches between OSM and Barcelona's municipal 3D buildings. Barcelona remains the query source for roof heights and sharing-feature highlights because the tested OSM SceneLayer did not provide feature queries.
2. **Roof photo reference:** The Roof potential tab has a 3D city / Aerial photo switch. Aerial photo uses ICGC's current territorial orthophoto WMS (`ortofoto_color_vigent`) in a top-down camera and overlays the same geographic roof/panel layout graphics. This helps compare panel placement to visible roof features, but is a flat reference rather than imagery draped onto 3D roof surfaces.

## Data integrity

No pipeline, model, simulation, or generated assessment data was modified. The new map modes only alter visible map layers, camera angle, and map overlay elevation. In aerial mode, panel polygons use their existing coordinates and are placed over the orthophoto's ground surface for top-down comparison.

## External limitations

- Google satellite imagery is not included. Availability of Google tile products varies by billing-account region, and API keys, billing, attribution, and permitted overlay behavior must be established before integration.
- OSM scene query support was unavailable in the tested Esri service. Height lookups and sharing highlights therefore remain tied to Barcelona municipal data.
- OSM coverage is not guaranteed to be newer or complete for every building.
- ICGC's current orthophoto may have different acquisition dates/resolutions by area; it is not guaranteed to be a 2025 image at every roof.

## Modified files

- `UI/index.html` — map source selector, aerial-photo control, dynamic attribution.
- `UI/owner.js` — OSM and ICGC map layers, view toggles, aerial top-down camera, preserved Barcelona query paths.
- `UI/owner.css` — styling and responsive layout for the new controls.
- `UI/data/map_source.json` — service metadata, attribution roles, and limitations.
- `UI/README.md` — current map-source behavior and user-facing development note.

## Verification

Verified in Chrome: the OSM 3D layer rendered in Poblenou; the ICGC orthophoto WMS rendered in aerial mode with the existing roof/panel graphics aligned; 3D city mode restored after toggling; BCN source selection and return from Sharing to Roof controls worked. No page JavaScript errors were observed. Screenshots: `screenshots/after/map-osm-3d.png`, `screenshots/after/map-barcelona-3d.png`, and `screenshots/after/map-icgc-aerial.png`. Existing checks: `test_local_links.py` passed (3 tests); `candidates_smoke.py` and `research_smoke.py` passed for desktop/mobile.
