# Phone layout fixes (14 Dec 2026)

Branch `ux-phone-14dec`, from main 0bfead3a. Phone means a screen 500 px wide or less. The new CSS rules sit at the end of each file, inside `@media(max-width:500px)` unless noted. The new JS only acts at 500 px or less, so desktop is unchanged: screenshots at 1440 px match main on the owner view (all 4 tabs), research and AI beta.

| # | Task | Files | Status |
|---|---|---|---|
| 1 | Header links: no ↗, no wrapping, 14 px gap, 11 px text, 34 px logo; "(RE)POWERED" hidden under 380 px; at 360 px the gap is 10 px. AI beta: removed the −8 px margin that made the links overlap | owner.css, ai-beta.css, research-theme.css | done |
| 2 | Map caption: one line at the top of the map (9 px, ends in "…"). Zoom buttons and the map source switch start below it | owner.css | done |
| 3 | Map cards (legend, "Where could the value go?", the radar panel) move under the map into `#map-under-slot` at 500 px or less and move back above it. The 500 m / 1 km / 2 km chips sit in one row at the bottom left, clear of the attribution line | index.html, owner.js (new block at the end), owner.css | done |
| 4 | Monthly bars: the number only, at 9 px, with the unit once under the chart. If a label still doesn't fit, only every other month and the highest month are labelled | index.html, owner.js (`fitMonthDays`), owner.css | done |
| 5 | Charts drawn at their real width on phones, so text stays at true pixel size (at least 10 px): production vs consumption, the 8,760-hour heatmap (hours 00/06/12/18, months as one letter), money so far, and the research page charts. They redraw (200 ms debounce) when the width crosses 500 px. The layout comparison chart already did this | hourly-charts.js, owner.js (`moneySoFar`), app.js | done |
| 6 | Tabs on one scrolling row; the chosen tab scrolls into view | owner.css, owner.js (`showView`) | done |
| 7 | Studied-buildings list shows in full in the page, not in a scroll box | owner.css | done |
| 8 | Footer: the two lines stacked, 9 px | owner.css | done |
| 9 | Research step rail fades at the right edge (860 px or less) and the lit step scrolls into view. The Leaflet map at 390 px has no overlapping text | research-theme.css, app.js (`trackSteps`) | done |
| 10 | Checks (below) and `UI/tests/phone-overlap.spec.js` | tests/phone-overlap.spec.js, .gitignore | done, spec not run here |

## Changes beyond the prompt
- **Unit under the month bars** says "Labels: kWh on an average day of the month", not "kWh a month", because the numbers are average-day values. No other wording changed.
- **Research page charts** (monthly, profiles, prices, forecast, ROI, heatmap) are also drawn at their real width on phones, and use 6-hour labels there: their text was 8 px at 390 px.
- **Roof tab:** 12 px between the two big numbers, whose text boxes overlapped.
- **One-column grid** set to `minmax(0,1fr)` at 500 px or less, so the cards under the map can't push the page wider than the screen.

## Checks
- **Phone audit** (Playwright in Python with headless Chrome, the same checks as the spec): index, CEP9 on all 4 tabs, A160 Investment, research and AI beta, at 390 x 844 and 360 x 740. Every page has no sideways scroll, no overlapping text, no chart text under 9 px and no console errors.
- **`phone-overlap.spec.js`** wasn't run, because Node isn't installed on this laptop; its syntax was checked. Run it with `npx playwright test tests/phone-overlap.spec.js --trace off` from `UI/` with the local server on port 8000.
- **Tests:** `py -m pytest UI/tests -q` gives 50 passed; `research_smoke.py` passes on desktop and mobile.
- **Screenshots** are in `UI/tests/phone-shots/`, which is git-ignored.
