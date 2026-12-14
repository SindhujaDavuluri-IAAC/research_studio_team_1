# Map camera on tab changes (14 Dec 2026)

Branch `map-camera-tabs-14dec`, from main at 6b8b4197. Only `UI/owner.js` changes, plus the new test.

| Task | Files | Status |
|---|---|---|
| 1. Leaving Sharing restores the wrong camera | `owner.js` | done |
| 2. Phone: cards under the map push the camera north | `owner.js` | done |
| 3. Late camera moves land on the wrong tab | `owner.js` | done |
| 4. Test | `owner.js`, `tests/map-camera.spec.js` | done |

## 1. Leaving Sharing
- `savedCamera` is gone: the variable (line 36), the `.clone()` on entering Sharing and the restore on leaving.
- `syncMapView()` (line ~1807): leaving Sharing for any tab now calls `flyTo(current.b)`, like every other tab change.

## 2. Phone frame
- `partnerFrameExtent()` (lines ~1858-1868): a top card or bottom dock counts only if it is inside `.map-stage` and its box overlaps the map box. `top` and `bottom` are clamped to at least 0.
- This fixes Investment and the Sharing close camera, which both use it.

## 3. Late camera moves
- `let cameraToken = 0` (line 39). It goes up at the start of `syncMapView()` (line 1809) and `select()` (line 744).
- `investmentCamera`, `sharingCloseCamera` and the radar's correction move in `radarCamera` take the token when they start and don't move if it has changed by the time they would (lines ~1880-1923).
- `startRadar` takes the token too, and the scan-end call to `sharingCloseCamera` only runs if it hasn't changed (line ~1998).
- One camera move on Investment: `drawSharingMap()` now returns whether it framed the camera itself (a new building on Investment, line ~2714). `syncMapView('investment')` calls `flyTo` only when it didn't. Both calls ran after the partner outlines (`investTargets`) were set, so either could stay; this keeps the one that runs for every visit.

## 4. Test
- `owner.js` sets `window.__ownerView = sceneView` only with `?debug=camera` (line ~3235).
- `UI/tests/map-camera.spec.js`: 1440 x 900 and iPhone 13, CEP9 and A160. Clicks Sharing, Investment, Roof potential, Investment, Sharing, Roof potential, Energy to spare, Investment; after each it waits for the camera to stop (plus the radar scan on Sharing) and checks the host is inside the visible map (desktop: left of the card's padding) and that Roof potential is under 300 m.
- Node isn't installed on this laptop, so the spec was run as a Python Playwright twin with the same steps and checks:
  - this branch: 28 checks, 0 failures (Energy to spare hides the map, so it is skipped);
  - main at 6b8b4197 with the same hook: 10 failures, both bugs reproduced (Roof potential after Sharing at 492 m and tilt 55 on desktop; Investment on the phone centred at 41.40976, the host 825 px below the map).
- After the fix, CEP9 on the phone: Investment centred at 41.4044-41.4046; Roof potential 59 m up, tilt 64. Desktop Roof potential: 139-141 m, tilt 64.
- `UI/tests`: 50 passed. `research_smoke.py`: passed. Phone overlap check (the `phone-overlap.spec.js` steps, as a Python twin) at 390 x 844 and 360 x 740: no sideways scroll, no overlaps, no tiny chart text, no page errors.
