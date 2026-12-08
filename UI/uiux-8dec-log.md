# UI/UX round, 8 Dec 2026: log

Branch `uiux-8dec`, from `main` (f4c89a3), one commit per task. Only UI/ changed: no pipeline run, no data file touched.

## Status

| Task | Status | Commit |
| --- | --- | --- |
| 1. Sharing and Investment arrows: visible from above, thinner | DONE | e28c588 |
| 2. Research tab: narrower right column | DONE (see notes) | 23cfcef |
| 3. New logo and site name "Rooftops (Re)Powered" | DONE (see notes) | 25a6eb3 |
| 4. 3D view: panels may be missing | DONE: found on A160 and fixed | 127fc62 |

No task failed.

## Task 1. Arrows

- `partnerArc(host, lon, lat, color, attributes, heights)`: z(t) = zStart + (zEnd - zStart) * t + h * sin(pi * t), with zStart = the host's roof height and zEnd = the partner's roof height + 3 m. The arc layer is relative to the ground, so these are metres above the ground.
- Roof heights (`arcRoofHeight`): Barcelona's 3D layer, `bldgheight`, which is what the Sharing and Investment tabs show (they always switch to that layer). The building is found the way the sharing highlight finds it: its cadastral footprint, else within 18 m of its point. With a footprint, the parts that really overlap it count (slivers under 5 m² left out, as for roof sections). With a point, the part under it counts, else the nearest one. The tallest of those parts is used. Cached per position.
- A160 as host has no Barcelona building, so it uses the OpenStreetMap height its Roof tab is drawn with.
- No height: 15 m. Those buildings are logged in the console and in `#map` `data-arc-fallback`. `data-arc-z` lists each arc's start and end height.
- Sizes: the arc layer 4 -> 2 px, the arrow-head layer 3 -> 2.5 px. The comment above the function says so.
- The arcs are drawn once the heights are known (`drawArcs`). A newer draw, or leaving the tab, drops an older one.

**Check (live map, Escola Pere IV, all 5 partners on the slider).** Heights used: host 7 m; partners 18, 6, 25, 15 and 29 m at the head.

| View | Sharing | Investment |
| --- | --- | --- |
| Straight down | 4 heads hit first, 1 under its own type label | 3 heads hit first, 1 under its label, 1 under the translucent 100 m halo |
| Tilted (60°) | 5 of 5 heads hit first | 5 of 5 heads hit first |

No head was hidden by a building in either view. The label and the halo are drawn above everything on purpose and are see-through or small. With 1 partner (the default), its head was visible in all 4 views.

- 15 m fallback used for: Housing (3241701DF3834A) at Escola Pere IV. Barcelona's 3D layer returned no part for it.

## Task 2. Research tab

- `@media(min-width:901px){body.research-view .workspace{grid-template-columns:minmax(0,1fr) minmax(300px,340px)}}`. The phone layout (900 px and below) and the other tabs are unchanged.
- Measured for the 5 worked examples at 1000, 1280, 1440 and 1920 px wide: the right column is 340 px.
  - The evidence cards fit in 2 columns (about 149 px each, nothing overflows), so they stay 2 columns.
- **Two fixes needed for the narrow column (research view only):**
  - From 1280 px the tab names did not wrap, so Investment and Research scrolled out of sight. They now wrap onto two lines.
  - A long word in "Sources, assumptions and limits" overflowed its line. It now breaks.

## Task 3. Logo and name

- `UI/assets/logo-rooftops-repowered.png` (655 × 655) and `logo-rooftops-repowered-256.png` (256 × 256), both as Breno sent them (square, transparent).
- `index.html` and `research.html`: `<img class="brand-logo" src="assets/logo-rooftops-repowered.png" alt="">`, wordmark `ROOFTOPS<small>(RE)POWERED</small>`, aria-label "Rooftops (Re)Powered home".
- **Choice:** the old round mark was 34 px, not ~42 px. The logo is 42 px high, as the brief says, so its detail reads. To match the old mark instead, change `height:42px` to `34px` in `.brand-logo` (owner.css, research-theme.css).
- The old `.brand-mark` and `.research-mark` rules are removed; nothing else used them.
- Favicon (`logo-rooftops-repowered-256.png`) in `index.html`, `research.html` and `ai-models.html`. The `favicon.ico` 404 seen in earlier logs is gone.
- Renamed: the 3 `<title>`s, the meta description and footer of `research.html`, both aria-labels, and the `app.js` header comment. `owner.js` had no "Roofscapes".
- **Left as it is:** `UI/design/stitch-export/README.md` links to the "Roofscapes Stitch project", which is the name of that project on Stitch, not text on the website.

## Task 4. Panels in the 3D view

**Method.** The live map, run in a browser with the map services online.
- For each worked example, layout and panel type, the panels drawn on the "Roof and PV overlays" layer were counted against `panels` in the owner file.
- The camera was then put straight above the roof. For each panel, a hit test at its centre checked whether the first thing seen is the panel or a building mesh.

**Before the fix (`main`, f4c89a3).** Each cell: panels drawn / panels in the data / visible from above.

| Building | 540 neat | 540 max | 420 neat | 420 max | 540 neat S | 540 max S | 420 neat S | 420 max S |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CEP9 | 128/128/128 | 222/222/222 | 188/188/188 | 308/308/308 | 98/98/98 | 198/198/198 | 132/132/132 | 275/275/275 |
| Escola Pere IV | 184/184/184 | 314/314/314 | 228/228/228 | 440/440/440 | 150/150/150 | 271/271/271 | 154/154/154 | 377/377/377 |
| Escola Bogatell | 316/316/316 | 466/466/466 | 418/418/418 | 608/608/608 | 282/282/282 | 406/406/406 | 376/376/376 | 542/542/542 |
| P180 | 180/180/180 | 202/202/202 | 230/230/230 | 270/270/270 | 153/153/153 | 197/197/197 | 207/207/207 | 238/238/238 |
| A160 | 372/372/372 | 404/404/404 | 470/470/**468** | 544/544/**541** | 295/295/295 | 339/339/339 | 395/395/**388** | 452/452/**447** |

S = South. Every panel in the data is drawn: there is no filter, missing file or graphics cleared by another tab. CEP9, Pere IV, Bogatell and P180 sit on Barcelona's roof sections (absolute height), and every panel is visible.

**Cause (A160).**
- A160 has no Barcelona 3D building. Its roof uses OpenStreetMap's single height (15 m), drawn relative to the ground with a 0.30 m lift.
- The ground under A160 is 4.2–4.7 m above sea level, but the OSM roof mesh is flat, at 19.43 m measured.
- So panels over the lowest ground cleared the roof by only about 9 cm (4.22 + 15.30 = 19.52 m). While finer terrain was still loading, some dipped under it. Which panels and how many changed from run to run (0 to 7).

**Fix (drawing code only, `queryRoofSections`).**
- The OSM section is now drawn in absolute height, flat like the roof: the lowest ground under the outline (map ground query at full detail, 4.40 m) + the OSM height (15 m) = 19.40 m. That is within 3 cm of the measured mesh roof.
- The panels are at 19.70 m.
- If the ground query fails, the old relative-to-ground drawing is kept.
- The section also keeps `height` (above the ground) for the arc code.

**After the fix:** A160, all 8 layouts, all panels visible from above (372, 404, 470, 544, 295, 339, 395, 452).

## Checks

- `UI/tests/candidates_smoke.py`, `UI/tests/research_smoke.py` and `UI/tests/test_local_links.py` (3) pass. The radar part is skipped offline, as before.
- **Live checks (map services online):** the Task 1 and Task 4 tables above, plus the Escola Pere IV Investment map in a tilted view by eye (coloured arcs, heads above the partner roofs).
  - These were run on `main` with this branch's `owner.js` changes applied, because the branch could not be served from GitHub before the push.
- A160 after the fix, in the oblique Roof-tab view (tilt 62°), by eye and by hit test: 372 of 372 panels visible, lying on the OSM roof.
- Seen while testing, not changed: choosing a building less than a second after "Change building" can leave the camera where the home flight ended, about 900 m away. That is a test artefact of clicking that fast; at normal speed the camera reaches the building.
