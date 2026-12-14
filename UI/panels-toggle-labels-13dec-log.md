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

## 13. Ground map back to grey blocks and white streets, all in greys
- The ground (Esri Light Gray Canvas Base) is drawn as Esri draws it again, grey blocks and white streets, instead of the 9 Dec white blocks and grey roads. Every colour in its style (parks, special areas, water, and the street-names layer's labels) is turned into a grey of the same lightness (owner.js `greyColor` / `greyStyle`, used by `styleGround` and `styleStreetNames`). Flat footprints, tunnels and railways stay hidden.
- The ground under the tiles (`map.ground.surfaceColor`) takes the grey of the land; the sky behind the map is `#e8e8e8` (was green-grey `#e4eee6`); the dark shade at the top and bottom of the map (`.map-tint`) is neutral (`rgba(24,24,24,...)`, was green).
- Street names: `#4a4a4a` on a `#f4f4f4` halo.

## 14. The ground is Barcelona City Council's base map again (first site)
- As on the first site (Old Preview/website, config.js `BASEMAP_STYLE`), the ground is the city's own vector base map (`BCN_BASEMAP_STYLE`, geo.bcn.cat): its blocks have the Eixample's cut corners (xamfrans) and it carries its own street names, so Esri's street-names layer is not added on top.
- Every colour in it is turned into grey (`styleGround` -> `greyStyle`). If it does not load, the Esri Light Gray Canvas ground and Esri's street names take its place, also in greys (`esriGround`). `#map[data-ground]` shows which one is drawn.

## 15. Ground greys made stronger
- The city base map still showed green, purple and beige areas. `greyColor` now also reads the newer colour formats (`rgb(1 2 3 / 50%)`, `hsl(30 40% 80%)`) and colour names; `greyStyle` changes each layer on its own (one failing layer no longer stops the rest), turns patterned fills into plain grey, and also greys `fill-extrusion-color`.
- Check: `#map[data-ground-grey]` = how many layers were greyed; any layer left in colour is listed in the browser console ("Ground: layers not fully grey").

## 16. Ground greyed before it is drawn
- Greying the city base map after it loaded (`setPaintProperties`) left its parks and areas in colour. Now `greyVectorLayer` (owner.js) reads the style JSON first, turns every colour into grey, removes coloured patterns, makes the style's relative links (tiles, sprite, fonts) full links, and builds the layer from that style. Fallback: Esri's Light Gray Canvas ground and street names, read and greyed the same way; last resort, the older greying after load.
- `#map[data-ground]` = the ground drawn; `#map[data-ground-grey]` = how many colours were greyed; the console lists any colour that could not be read ("Ground: colours not read").

## 17. The real cause: the city's map takes each area's colour from its data
- The city's style (Situacio_VTPK) does not hold its colours: every area and boundary reads its colour from its own data (`{"property":"Color:1","type":"identity"}`), so greying the style changed nothing. Now such a value is replaced by a fixed grey for that kind of area (owner.js `dataColour` / `zoneGrey`): blocks, industrial and equipment areas `#dcdcdc`; parks, forest and beach `#e3e3e3`; sea and rivers `#e9e9e9`; pedestrian areas `#f3f3f3`; railways `#d5d5d5`; reference buildings `#d6d6d6`; area outlines `#d2d2d2`; city, district and neighbourhood boundaries a faint see-through grey. Streets stay white (the style's background).

## 18. Very light grey ground
- `zoneGrey` greys made much lighter: blocks, industrial and equipment `#f0f0f0`; parks, forest, beach `#f4f4f4`; sea, rivers `#f6f6f6`; pedestrian `#fbfbfb`; railways `#ebebeb`; reference buildings `#ededed`; outlines `#e6e6e6`; boundaries a fainter see-through grey. Streets stay white.
- The dark shade at the top and bottom of the map (`.map-tint`) is much lighter, and the map's captions (top left, bottom) are dark grey with a white glow instead of white.

## 19. "Architecture model" look for the 3D map
- One place for every colour of the map: `LOOK` in owner.js. Buildings warm white `#fbfaf7` with warm grey lines; the ground in light sand tones (blocks `#ece7de`, parks `#eae7dc`, water `#efede8`, streets `#fbf9f5`); warm grey place names; the sky and the map frame `#f2efe9`.
- A spring early-afternoon sun (`LOOK.sunDate`, 21 Apr 14:30 Barcelona time): bright, with soft shadows that give the city depth. Tested live: 17:40 made the city too dark, 13:30 too flat.
- The painted host and partner buildings keep their palette colours.

## 20. The map opens on Barcelona's 3D buildings; studied buildings in red on the home map
- `state.citySource` starts on `bcn` (Barcelona City Council's 3D model) instead of OpenStreetMap; the switch top right still works.
- Home map: every building in the list (worked examples, screening roofs and screening candidates) is painted in the host red (`paintHome`, paint group `studied`). A building with an owner outline (`b.map`) is found by its outline taken 1.5 m in (so touching neighbours are left out); a candidate with only a point, by the 3D parts within 3 m. Opening a building clears it (`stopHomePaint`); "Change building" paints them again.

## 21. 14 Dec 2026: the panel's greens are back
- Daria preferred the original greens: sections 10 (text in black and greys) and 12 (backgrounds in greys) are undone. Every colour in owner.css is again as on main (209 rules restored from main's file), except the partner palette in the legend; chart text `LC_INK` / `LC_MUTED` back to green-grey.
- Kept: the partners' card titles in their map colour, the floating card, the map's look and its captions.

## 22. 14 Dec 2026: no red buildings on the home map
- The red studied buildings on the home map (section 20) are taken out (`paintHome`, `stopHomePaint` and their helpers removed). The map still opens on Barcelona's 3D buildings.

## 23. 14 Dec 2026: thin black panel lines, green roof outline
- Roof tab: each panel's outline is a very thin black line (`#111111`, 0.5 px) instead of the thick dark green one (1.25 px).
- The roof's outline (`ROOF_OUTLINE_GREEN = #1d503f`, the panel's dark green text colour) instead of gold; the legend's "Building outline" key too. On the red host (Sharing, Investment) it stays dark red.
- Then thinner: the roof outline is 1.2 px (`roofOutlineSymbol`, was 2.5 px); the legend key 1.5 px.
- Then back: the roof outline is gold again (`ROOF_OUTLINE_GOLD = #edb84c`, 2.5 px, as before) and the legend key too. The thin black panel lines stay.

## 24. 14 Dec 2026: the selected building in very light green (Roof potential, Energy to spare)
- On the Roof potential and Energy to spare tabs the selected building is painted `#d5e7d3` (`SELECTED_PAINT`, close to the panel's light greens), with the same black edges as the painted partners. Its parts are the Barcelona 3D parts under its roof sections: `queryRoofSections` now keeps each part's object id (`oid`). `paintSelectedRoof` runs from `drawMap` and when the map comes back from Sharing / Investment. Buildings drawn from OpenStreetMap (A160, One Parc) are not painted.
- Then Daria's colour: `SELECTED_PAINT = #778377` (a sage green); the very light green did not read well.

## 25. 14 Dec 2026: a softer palette (the team)
- Same hues, lighter: partners by rank #8fb9d8, #8fcfba, #b5d69c, #f3d88b, #f2b483 (light blue, teal, green, yellow, orange); the host light red #e3888b; listed guests without a link `#a9b8c9`. The legend (owner.css) and the research page charts (app.js `MEMBER`, `HOST_MAP`) follow.
- So they still read: the map links are drawn a little deeper (`ARC_LINE_SHADE = 0.82`), the labels and the partner card titles much deeper (`LABEL_TEXT_SHADE = 0.58`); the line around the host's panels a softer dark red `#b04a4e`.

## 26. 14 Dec 2026: "Blue steps" palette (no rainbow)
- The softer rainbow looked faded, so the partners now share one blue family, from dark to light by rank: #3f7cc0, #5e93cf, #7eaadb, #9ec1e6, #bfd7f0. The darkest blue is the best partner. The host keeps its light red #e3888b.
- Listed guests without a link (`GUEST_PAINT`) are a warm grey `#c8c2ba`, so they are not read as a blue partner.
- The same colours in the map legend (owner.css), the research page charts (app.js `MEMBER`) and the radar's partner dots (sharing-radar.js `GUEST = #3f7cc0`).

## 27. 14 Dec 2026: the presentation's palette for the partners
- The team did not like the blue. The partners now take the colours of the slide deck (Models, Analysis, AI Beta, Output, Data), each a little deeper so it shows on the light map. By rank: #d4a07d (peach), #a1a599 (sage grey), #9cbbc4 (dusty blue), #e5c49b (sand), #d4beb5 (rose grey). The host keeps its light red #e3888b.
- The map links a little deeper (`ARC_LINE_SHADE = 0.76`, was 0.82), so the light colours still show on the sand ground.
- Listed guests without a link: a cool light grey `#c9cccf`; on the research page, neighbours that are not partners `#c4c6c8` (was `#c9b8a8`, too close to the new warm colours).
- The same colours in the legend (owner.css), the research charts (app.js `MEMBER`) and the radar dots (sharing-radar.js `GUEST = #d4a07d`).

## 28. 14 Dec 2026: the aerial photo fills the width (Energy to spare)
- The panel plan's aerial photo now fills the whole width of the left column, about 70% of the screen high (`drawPlan`). Before, the figure kept the roof's own shape, so a tall roof left wide empty bands on both sides.
- The box around the roof grows to the figure's shape (wider; taller on a phone), so more of the street shows and the roof stays in the middle. The north arrow and the 10 m bar still match.
- The photo is fetched at the screen's sharpness (up to 2000 px a side, was 1400).

## 29. 14 Dec 2026: "Sage steps" palette for the partners
- The partners now share one sage-green family, dark to light by rank: #5d8a73, #76a08a, #91b6a2, #adcbbb, #c9e0d3. The darkest is the best partner. The host keeps its light red #e3888b. Replaces the presentation palette (section 27).
- Same colours in the legend (owner.css), the research charts (app.js `MEMBER`) and the radar's partner dots (sharing-radar.js `GUEST = #5d8a73`).
- The radar's other (not chosen) buildings are now a warm grey `#a9a39a` (was `#6d8b74`, which looked like a sage partner).

## 30. 14 Dec 2026: screening-only buildings in gold in the list
- In the start page's list (Studied roofs & screening candidates), a building with screening only now has its type icon in the map's gold (`--site-gold`) on a light warm tile, the same colour as its marker on the home map. Its "Screening only, not a worked example" tag is in the same warm tone. The full studies (worked examples) stay green.
- `renderList` adds the class `screening` to the button when the building is not a worked example (owner.css, end of file).
- Then the whole card: a screening-only building's card is light yellow (`#fbf5e4`, border `#f1e3bf`, hover `#f7ecd0`), its icon tile and tag `#f3e3bb`. The worked examples keep their light green cards.

## 31. 14 Dec 2026: a larger break-even label (Investment)
- In "If you install today: when you break even", the label "Breaks even in year … (…)" is the key fact, so it is larger: 16 px (was 11), with a white halo so the line does not cross it, and a slightly larger point. It sits under the point, or above it when the point is near the bottom of the chart; it flips to the left of the point when it would run off the right edge.

## 32. 14 Dec 2026: Sindhu's notes (Roof potential title, Sharing pies)
- **Roof potential:** the month bars now have a title, "Estimated yearly production" (tag "MONTH BY MONTH", `#months-title`, index.html).
- **Sharing:** the two pies (partners' use and host's use, from the panels vs from the grid) moved up into the dark green card "Solar used nearby" (`#s-card`), small, in place of the panel drawing, with the day they are for ("Open weekday · from the panels"). They still follow the day buttons of the hourly chart and the partners chosen.
- "See the breakdown" in the card opens a pop-up (`<dialog id="sharing-pies-dialog">`) with the full pies, the kWh, the legend and how they are worked out. It closes with ×, Esc or a click outside. The full box keeps its id (`#sharing-pies`) and data, so the tests still find it.
- Buildings without hourly data keep the panel drawing in the card. Code: `hourly-charts.js` (`miniPies`, `piesDialog`, `clearPies`), CSS at the end of `owner.css`.
