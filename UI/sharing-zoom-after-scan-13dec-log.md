# Sharing tab zooms in on the partners after the radar scan (13 Dec 2026)

Branch `sharing-zoom-after-scan-13dec`, from main after PR #31.

## What changed

- The radar scan is as before: top-down, framed on the 150 m ring (`radarCamera`, `RADAR_FIT_M = 185`).
- When the scan ends (`startRadar` `onEnd`), `sharingCloseCamera` moves the camera in, tilted 50 degrees, heading 350. It frames the host and its partners in play. Removed partners are included, so a click never moves the camera. CEP9 frames its drawn members. A building with no partners frames the host alone. The frame is at least a 220 m box, x 1.3. First opening: a 1.6 s flight. Switching back to the tab, or reduced motion: the close view at once.
- `partnerFrameExtent(b, parts, {topEls, bottomEls, minBoxM, margin})` is the framing shared with the Investment camera (`investmentCamera`, PR #23). The brief named `investCamera` and `INVEST_MIN_BOX_M`, which no longer exist on main after the #31 merge. Panels over the map make the box reach further north or south:
  - Sharing: the radar panel at the top, `#map-partners` / `#map-legend` at the bottom;
  - Investment: the options card at the top, the same two at the bottom.
- "Scan again": `SharingRadar` takes `beforeReplay`. The camera goes back to `radarCamera(current.b, 900)` and the beam starts when it has arrived; at the end it moves in again.
- Resize: after the scan (`radarDone`) it reframes the close view (500 ms), not the 150 m ring.
- Leaving the tab mid-scan (`hide()`) calls `onEnd(false, true)`: the layers come back, the camera does not move.
- Partner clicks on Sharing do not move the camera: `partnersChanged` redraws only; the camera refit is Investment's.
- Radar overlay after the zoom:
  - the 150 m ring is now drawn with 96 points (was 48), so the ellipse stays smooth at tilt 50;
  - the beam and the scan dots are hidden in the `done` state;
  - the panel and the 500 m / 1 km / 2 km chips stay.
- Partner clicks on the tilted view: a click lands on a building's roof or wall, away from its marker. Clicking any Barcelona 3D part of a partner's building now toggles it: `partnerOfBuilding` reuses the parts its highlight already looks up (`buildingObjectIds`), with the footprint / 30 m marker fallback after it. Checked on Escola Pere IV and A160: remove, then add back, camera unchanged.
- For the tests, `window.OwnerPartners` has `tilt()`, `hostOnScreen()` and `screenOf(id, z)`: z is a height in metres, or true for where its type label hangs. On the tilted view the ground point can be behind another building (Escola Pere IV, P180). So the smoke test tries points up the partner's position (20, 12 and 30 m, the label, 6 m, the ground) until one toggles it. It fails if the partner is on the map and no click toggles it, and it checks the camera did not move. Checked: P180 through its label, Escola Pere IV and A160 at 20 m; each removed and added back.

Files: `UI/owner.js`, `UI/sharing-radar.js`, `UI/owner.css`, `UI/tests/candidates_smoke.py`, this log.

## Check by hand (headless Chrome, 1440 x 900)

| Building | During the scan | After the scan | Host and top partners |
|---|---|---|---|
| Escola Pere IV | top-down | tilt 50 | host + 5 partners on the map, none under a panel |
| A160 | top-down | tilt 50 | host + 5 partners on the map, none under a panel |
| CEP9 | top-down | tilt 50 | host and its 3 drawn members in view (the school 258 m away included) |
| P180 | top-down | tilt 50 | host + 5 partners: P180's default layout does list 5 top partners, so it is not a no-partner case here |

"Scan again" on Escola Pere IV: tilt 0 while it scans, 50 after. No console errors.

## Tests

- `py -m pytest UI/tests -q`: 36 passed.
- `candidates_smoke.py` radar check, desktop, every worked example: after the scan the tilt is 45-55, and the host and the top partner are on the map and under no panel. "Scan again": tilt under 5 while it scans, then 45-55. Reduced motion: the close view at once.
- `candidates_smoke.py`: passed (all sections, including "Sharing radar: desktop, mobile and reduced motion"). The partner click (remove, camera does not move, add back) ran on every worked example; none was skipped as off screen.
- `research_smoke.py`: passed.
- One earlier run failed because the tilt wait (15 s) ran out on the first building in headless software rendering (swiftshader) while the machine was busy. A probe over all 8 worked examples showed every one reaching tilt 50, the slowest about 6 s after the scan. The wait is now 30 s; no code change was needed.

## Notes

- The Sharing tab's type labels and partner dots were made for the top-down view (lifted `SHARING_LABEL_LIFT_M` above the ground). On the tilted close view they float a little above or beside their buildings (most visible on A160).
- With the scan dots hidden after the scan, a building with more than 8 neighbours loses the dots' name tooltips. Its 3D name labels were already hidden to avoid piling up.
- The no-partner case was not checked by hand: P180 has top partners on its default layout. It is the same code with only the host and at least a 220 m box. CEM Mar Bella (no guests within 100 m) is covered by the smoke run, which checks every worked example.
