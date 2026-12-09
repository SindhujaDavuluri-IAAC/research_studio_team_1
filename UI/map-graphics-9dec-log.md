# Map graphics round, 9 Dec 2026 (Daria)

Branch `map-graphics-9dec`, from `main` at 2346539e. Only the website map (UI/owner.js, owner.css, index.html).

| What Daria asked | What changed |
|---|---|
| Partner buildings in the colour of their arrow | Each partner's 3D building (highlight) and footprint take its link's colour (ARC_COLORS, one highlight group per colour: `partner-0` to `partner-4`). A removed partner is not highlighted (grey dashed footprint only). Partners without a link stay pink. Legend: "Partners, in their link's colour". |
| The building-type text on the building itself | **Investment map** (tilted): each name is a tag on a short leader line standing on its building's roof (relative-to-scene, foot on the building's largest Barcelona 3D part). **Sharing map** (seen from above): each name just under its radar dot, so the dot no longer cuts the word. Before: every label floated 135 m above the ground. |
| No pixelated streets, only the street names | The Light Gray Canvas street picture is gone: plain ground (`#eef1ec`) and the street names only, as vector labels (Esri Light Gray Reference), sharp at every zoom; road names 3 px larger and darker. |
| The 3D city too pale, buildings unclear | Buildings light grey (`#dcdfdb`) with thin darker edges, and sun shadows on (both Barcelona and OpenStreetMap layers). |

Checked in the browser (published files + these changes): Escola Bogatell Investment and Sharing, P180 Roof tab
(Barcelona and OpenStreetMap buildings), the city overview, A160 Investment.

Found on the way: the OpenStreetMap layer draws nothing (only its shadows) when the grey renderer is given in its
constructor while it is hidden (ArcGIS 4.33); it is now given the first time the layer is shown.
Not changed: on a direct link to A160's Investment tab no partner arc is drawn; main does the same.

## Round 2: the look of Daria's reference picture

| What Daria asked | What changed |
|---|---|
| The look of her reference picture, roads in grey | The ground is vector tiles again (sharp, not pixelated): Esri's Light Gray Canvas Base recoloured by `styleGround`: white blocks (`#fbfbfa`), grey roads (`#cbcecb`) with white kerbs, squares a little grey; its flat footprints, tunnels and railways hidden. Street names on top as before. |
| | Buildings near-white (`#efefed`) with darker edges (`[55,60,58,0.55]`, 0.7 px); shadows as before. |
| | Partner buildings: solid colour (fill 0.7) outlined in a darker shade of their link's colour; the host outlined in dark red. |
| | Investment map: each partner has its place in the partner list in a white numbered circle on its roof, with its type word under it. Legend: "Place in the partner list" (Investment map only). |

Not changed: the arcs stay 2 px (Breno's 8 Dec choice); the picture's arcs are thicker.
Checked in the browser: Escola Bogatell Investment (close and default view) and Sharing.

## Round 3: a title on the day chart's left axis

"Production vs consumption" (Energy to spare and Sharing tabs, hourly-charts.js dayChart): the left axis has its own
vertical title, "kWh each hour" (room made: L 42 -> 54 px), in place of the small "kWh each hour" at the card's top
right. With partners on their own right-hand axis, that one keeps its purple "Partners, kWh each hour".
Checked in the browser: A160, Energy to spare.

## Round 4: a dashed 150 m ring (graphics only)

The inner ring around the host is drawn at 150 m and dashed, labelled "150 m": the Sharing radar's ring
(sharing-radar.js RING_M; class radar-ring-100 kept for the tests), the red ring on the Investment map (owner.js) and
the map key. Graphics only (Daria, 9 Dec 2026): the neighbours are still searched within 100 m and the texts still say
"within 100 m". Checked in the browser: Escola Pere IV, Sharing.

## Round 5: Breno's three website notes (9 Dec 2026)

| Note | What changed |
|---|---|
| "Should say pointing west and east, not sunnier and less sunny" | Roof tab key and the Energy to spare plan key: "Panel half facing east (SE)" / "Panel half facing west (NW)" (or SW / NE), from the owner file's azimuth_deg (half 0 faces it, half 1 the opposite way; owner.js panelHalfLabels). A South layout keeps "Panel row facing south, tilted X°". |
| "Half of these can be removed" | Sharing / Investment key: Catastro outline, LiDAR-traced outline, 500 m and Building outline removed (the 500 m ring is labelled on the map). Left: Host, Partners in their link's colour, Solar link, 150 m (and Place in the partner list on Investment). Daria: in one narrow column at the map's side, so more of the map shows. |
| "Fix this chart" (Production vs consumption, Sharing tab) | When the partners use far more than the building (peak above 3x), the purple line no longer has its own right-hand axis (it looked as if it were on the solar's scale). One scale, the building's; the purple line runs along the top edge with a small up-arrow on each hour above the scale, and its real range is written above the chart ("Sharing partners' consumption above the chart: 173 to 1,150 kWh each hour"). The note says in how many hours. UI/tests/candidates_smoke.py updated. |

Checked in the browser: Escola Pere IV, Roof, Energy to spare, Sharing and Investment tabs.
