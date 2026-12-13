# Panels toggle, zoom-sized labels, painted buildings, new palette (13 Dec 2026, Daria)

## 1. Hide / show the panels on the map
- New round button above the recenter button (`#panels-toggle`, eye icon). It also works with the **H** key.
- It hides: the Partners found list and the legend (`.map-dock`), the scan card (`.radar-panel`), the locked 500 m / 1 km / 2 km chips (`.radar-chips`), the options card (`.map-investment`), the home map key (`.home-legend`) and the map source switch.
- It works with a class on the body: `body.panels-hidden` (owner.css). The button turns dark green while the panels are hidden.
- The choice is kept for the next visit (`localStorage` key `rooftops-panels-hidden`, inside try/catch).
- Files: `index.html` (the button), `owner.css` (end of file), `owner.js` (`setPanelsHidden`, just above the recenter handler).

## 2. Labels on the buildings follow the zoom
- Before, the labels had a fixed screen size, so when zoomed out they covered the buildings.
- Now `scaleLabels()` (owner.js, next to `placeLabels`) resizes every label in `sharingLabels` when the view scale changes:
  factor = (2000 / view scale)^0.6, kept between 0.45 and 1.7. Factor 1 = the old size, at about the 150 m ring frame.
- It scales the text, the rank circle and number, and the leader line height.
- It runs on `sceneView.watch('scale', ...)` (once per frame at most, and only when the factor changes by 0.04 or more), and right after `placeLabels` adds new labels.
- To tune: `LABEL_REF_SCALE` (bigger = bigger labels everywhere), `LABEL_MIN`, `LABEL_MAX`.
- `#map[data-label-scale]` shows the current factor, for the browser tests.

## 3. Partner and host buildings painted, no outline (the first site's look)
- Before, the host and partner buildings were a see-through highlight (`sceneView.highlights`, fillOpacity 0.7) with a dark halo around them, and their cadastral footprint was drawn on the ground with a coloured outline.
- Now the Barcelona 3D layer gets a unique-value renderer by object id (`applyPaint`, owner.js next to `cityRenderer`): each building part of the host and partners is solid in its colour and keeps the city's thin light grey edges (`CITY_EDGES`, the same line as every other building); only the dark halo is gone.
- The colour is the building's own material, so the sun's light keeps the faces in shade darker, as on the first site.
- Colours: host `HOST_PAINT`, partners `ARC_COLORS` (the same colour as their link, label and list row), other listed guests `GUEST_PAINT` (see section 4). A removed partner is not painted (its grey dashed footprint stays).
- A painted building's footprint on the ground is hidden (`hideFootprintAt`, by its point). If the 3D layer cannot be queried, nothing is painted and the footprints stay, as before.
- `clearSharingHighlights` puts the plain grey city back. The hovered row of "Partners found" still uses the yellow `temporary` highlight, drawn over the painted building.
- `#map[data-painted]` lists the painted groups and how many parts each has, for the browser tests.

## 4. New colour palette (Daria's)
- Palette: `#F94144` red, `#F8961E` orange, `#F9C74F` yellow, `#90BE6D` green, `#43AA8B` teal, `#277DA1` blue.
- The host stays red: `HOST_PAINT = #f94144` (owner.js), the legend's host key and `HOST_MAP` in app.js (research page charts). The host's marker dot stays the darker `#a7192b`, so it shows on the red building.
- Partners by rank (`ARC_COLORS`): 1 blue `#277da1`, 2 teal `#43aa8b`, 3 green `#90be6d`, 4 yellow `#f9c74f`, 5 orange `#f8961e`. Building, arc, arrow, list row and switch all follow it. Before: blue, cyan, green, purple, orange.
- Labels on the map: the text is the partner's colour a little darker (`LABEL_TEXT_SHADE = 0.78`), so yellow and green stay readable on the white halo.
- A listed guest with no link colour, and the radar's partner dots during the scan: `#577590` (slate blue from the same palette family), instead of pink `#ed7c83`.
- Also changed: the legend swatches in owner.css (`sharing-guest`, `sharing-arc`) and the CEP9 member colours in app.js (`MEMBER`), so the research page charts match the map.

## 5. Thinner building lines
- The grey line on every 3D building (`CITY_EDGES`, owner.js) is now 0.25 pt instead of 0.7 pt, same grey. It is used by the grey city (Barcelona and OpenStreetMap layers) and by the painted host and partner buildings.

## 6. Red line around the host's panels
- The gold line (`#edb84c`) around the roof sections under the panels turns dark red (`ROOF_OUTLINE_RED = #9e1b22`, darker than the building so it shows) while the host is painted red, on the Sharing and Investment maps, so the panels sit on a red roof. On the other tabs, where the host is grey, it stays gold.
- owner.js: `roofOutlineSymbol` / `setRoofOutlineColor`, called from `applyPaint`; the outline graphics carry `roofOutline: true`.

## 7. Black line on the chosen buildings
- The painted host and partner buildings have their own line: black, 0.4 pt (`PAINT_EDGES`, owner.js), a little thicker than the grey city line (0.25 pt). The other buildings keep the thin grey line.

## 8. Darker host red
- The host is now `#c4373b` (`HOST_PAINT`, the legend's host key, `HOST_MAP` in app.js) instead of the palette's bright `#f94144`, which was too loud. The line around its panels is darker to match: `ROOF_OUTLINE_RED = #7d1419`.

## 9. Info panel floats over the 3D map (the first site's look)
- On a computer screen (wider than 900 px) the map fills the whole width and the info panel is a rounded card floating on the right, with a shadow; it scrolls inside (owner.css, end of file: `--float-w` = clamp(400px, 34vw, 560px), `--float-gap` = 18px).
- The map's controls on the right (recenter, hide panels, range chips, options card, map source switch, bottom captions) move left of the card (`--float-room`). The Energy to spare charts stop at the card too.
- owner.js `syncViewPadding`: the strip under the card is the SceneView's right padding, so the camera centres on the part of the map that can be seen. It updates on resize. `#map[data-pad-right]` shows it.
- Phone and small tablet (900 px and less): unchanged, map above the panel.

## 10. Text in black and greys; chosen buildings' titles in their colour
- owner.css: every green-tinted text colour (`color:`) was turned into a grey of the same lightness; the darkest greens (headings, body text) became near black (#151515 to #343434). Backgrounds, buttons, gold and red are unchanged. Chart text in owner.js: `LC_INK` #181818, `LC_MUTED` #838383.
- The partner cards in the panel (`#member-list`): the title of a chosen building takes its map colour, a little darker (`LABEL_TEXT_SHADE`), the host its red. Switched-off cards stay grey. owner.js `colourMapPartners` (also called at the end of `renderPartnerCards`) sets `--pc-ink`; owner.css end of file.

## 11. Eye button under the compass; it also hides the info card
- owner.js adds `#panels-toggle` to the map's own controls (`sceneView.ui.add(..., 'top-left')`), so it sits top left under the compass, round and white like it (owner.css `.panels-toggle.in-esri-ui`). If the 3D map does not load, it stays in its old place.
- On a computer screen it now also hides the floating info card (`body.panels-hidden .workspace>.panel`); the map takes the whole width (`syncViewPadding` gives 0) and the controls on the right go back to the edge. Phone: the info under the map is never hidden.

## 12. Backgrounds in greys
- owner.css: the green-tinted backgrounds, borders, shadows and chart lines were turned into greys of the same lightness (119 values). Dark buttons ("Change building", pressed choices, Scan again hover), the dark metric card and switches when on: charcoal `#373737`. Light tags, boxes and cards: light greys. The page background: `#f1f1f1`. The 150 m ring and its legend key: `#373737`.
- Kept: the partner palette, the gain / loss greens and reds, the panel plan and its key, the sharing flow's grid colour, the real plant, the radar's scan glow and the map's own colours.
