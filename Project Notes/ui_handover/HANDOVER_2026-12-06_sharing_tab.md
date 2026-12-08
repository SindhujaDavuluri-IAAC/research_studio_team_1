# Handover: Sharing tab charts, hourly export and neighbour radar (6–7 Dec 2026)

Branch: `dec4-showcase-hourly`, not yet merged into `main`. Main has not been touched, and the website deploys from main, so none of this is live. Preview it on a local server (see "How to run").

This note covers the 6 commits from `fcb104d` to `337ab86`. Everything shown is **modelled**: solar from step 03 and demand from step 05, which is synthetic for the worked examples and a school proxy profile for CEP9. Sharing comes from step 7. Nothing is metered.

## 1. What changed, in one paragraph each

**Step 09 hourly export** (`Pipeline/step09_publish_report/export_hourly.py`)
- Writes `UI/data/hourly/<id>.json` for each building with `"showcase": true` in `Pipeline/examples/properties.json`. It reads the list from that file and never uses a fixed list.
- Adds one field to that building's entry in `buildings.json`: `hourly`, or `hourly_missing` with the reason.
- Data comes from the step 04 host tables: main layout, default schedule, low/base/high demand.
- `run_all_properties.py` calls it at the end. A building with no run gets "Not run yet"; no data is invented.

**Production vs consumption chart** (`UI/hourly-charts.js`, Sharing tab)
- One day at a time: open weekday, closed weekend day, or August weekday (3rd full week of the month, an ASSUMPTION recorded in `SOURCES.md`).
- Three solid lines: **Production**, **Host consumption** and **Shared nearby**.
  - Host consumption is the host's whole hourly demand from step 05, night hours included.
  - Shared nearby is step 7's default route: legal, hourly coefficients, closed at weekends, default partners.
- Shading appears only where production is above host consumption, labelled **Spare solar**.
- CEP9 keeps its own two example days from `site_data.json`.

**Spare solar, every hour of the year** (same module)
- A green button opens a 365 × 24 heatmap in the lower two thirds of the map column; the map shrinks to the top third.
- The heatmap has a low/base/high switch and four layout tabs. Only the main layout is charted; the other three are shown locked.

**Neighbour radar** (`UI/sharing-radar.js`, new)
- Opening the Sharing tab turns the map top-down on the host and plays a 5-second sweep. The sweep reveals the neighbours the pipeline already chose; nothing is searched in the browser.
- Range rings: 100 m is active, 500 m is dashed and locked, and 1 km and 2 km appear as locked chips with the existing "Wider ranges available on request as a service" note.
- The sweep plays once per building per session. "Scan again" replays it, and reduced motion skips it.
- Leaving the tab restores the previous camera.

**Other**
- The empty strip above the map on desktop is gone: the header is now sticky.

## 2. Commits

| Commit | What |
|---|---|
| `fcb104d` | Step 09 hourly export (production, demand, spare) |
| `5373299` | Sharing tab: day chart + 8,760-hour chart |
| `8e0bd02` | One "Production vs consumption" chart; spare chart opens under the map |
| `1e9644c` | Step 09: shared kWh per hour from step 7; no strip above the map |
| `0ecd124` | Host consumption = step 05 demand (was self-consumed solar); spare shading |
| `337ab86` | Neighbour radar |

## 3. New data fields (all additive; nothing renamed or removed)

**`UI/data/hourly/<id>.json`**
- Every series holds 8,760 UTC hours, rounded to 0.1 kWh.
  - `production_kwh`
  - `demand_kwh[s]`: host demand from step 05; this is the "Host consumption" line.
  - `spare_kwh[s]`: max(production − demand, 0).
  - `hourly_host_used_kwh[s]` and `hourly_shared_kwh[s]`: step 7's default route.
  - `s` is low, base or high.
- `sharing_note[s]`: "Sharing not rerun yet: …". It is present only when the sharing series is missing.
- `days`: the three example days in Barcelona clock time, with the same series.
- `utc_offsets`: lets the browser place UTC hours on Barcelona clock time.
- Other fields: `totals`, `colour_kwh`, `sharing_route` and `sharing_partners`.

**How the sharing series are built.** Step 7 doesn't save hourly flows. Step 09 rebuilds them with step 7's own functions (`fixed_shares.flows`, `expand`) and the frozen coefficients, and exports them only if every member's yearly kWh matches step 7 within 1 kWh. A step 7 result from before the 4 Dec changes is **not** exported. That means a result with any of:
- no hourly coefficients;
- no top-5 partner rule;
- a money step whose export price isn't `costs.csv`'s 0.05.

**`UI/data/buildings.json`**: the new fields are `hourly` and `hourly_missing`.

## 4. Where the code hooks in (read this if you edit `UI/` in parallel)

- **`UI/index.html`**: script tags `hourly-charts.js` and `sharing-radar.js`, loaded before `owner.js`.
- **`UI/owner.js`**:
  - `renderSharing()` calls `HourlyCharts.render(...)` at the top.
  - `syncMapView()` starts and stops the radar and saves and restores the camera.
  - The radar block after it contains `geoRing`, `radarCamera`, `radarData`, `startRadar` and `stopRadar`.
    - `radarData()` decides what is revealed: top partners from `agreed_hourly.community.ranking` (first `default_n`), the other eligible buildings from the case's `buildings` within 100 m, and the count from `guests.found_100m`. CEP9 uses `site_data.candidates` instead.
  - `flyTo()` sends the Sharing tab to `radarCamera()`.
  - `drawSharingMap()` delays the neighbours' 3D highlights until the scan ends.
- **`UI/owner.css`**: new rules are appended at the end, marked `hourly`, `spare-*` and `radar-*`.

## 5. How to run (PowerShell, from the repo root)

```powershell
cd Pipeline; py -m step09_publish_report.export_hourly; cd ..
cd Pipeline; py -m pytest -q tests/; cd ..
$env:PYTHONIOENCODING = 'utf-8'; py UI/tests/candidates_smoke.py; py UI/tests/research_smoke.py
cd UI; py -m http.server 8765
```

Then open http://127.0.0.1:8765/?building=cep9&tab=sharing in the browser.

**Last results:**
- pipeline: 332 passed;
- `candidates_smoke.py`: desktop, mobile and the radar section passed;
- `research_smoke.py`: passed.

The radar part of the smoke test needs the network, because the live ArcGIS map has to start. Offline it prints "Radar check skipped" instead of failing. The other checks block the network on purpose.

## 6. State of each showcase building

| Building | Day chart | Radar end text |
|---|---|---|
| CEP9 (actual case study) | 3 lines, base only | 3 eligible within 100 m · 4 members in the real community (1 beyond 100 m; 30 homes at a private location, not drawn) |
| P180 | 3 lines | 119 eligible · top 1 selected. **No dots:** the published case has no neighbour positions |
| A160 | 3 lines | 48 eligible · top 1 selected |
| Escola Bogatell | 3 lines | 19 eligible · top 3 selected |
| Escola Pere IV | 2 lines + "Sharing not rerun yet" | 28 eligible · top partners: Not run yet |

## 7. Open items, in suggested order

1. **Rerun Escola Pere IV's step 7** with the 4 Dec rules: `cd Pipeline; py run_all_properties.py --only esc_pereiv --from-step 7 --all-layouts`. It takes about 15–18 minutes. Then rerun step 09 (section 5). Its chart gets the third line and its radar gets its top partners.
2. **CEP9's money step still uses the old export price.** Rerun it at €0.05.
3. **P180's neighbour positions** are not in `p180_case.json`. Step 09's `update_roi` would need to publish `lon` / `lat` for its neighbours, as it already does for the other buildings, before the radar can draw them.
4. **Only the main layout is charted.** The other three layouts are locked in the chart tabs.
5. **Small UI points, open to change:**
   - "Spare solar" shows in the legend even on days without any.
   - With more than 8 neighbours, the 3D name labels are hidden in the radar view; hovering a dot shows the name.
   - At phone width the map legend is hidden on the Sharing tab, and the radar text panel covers the top third of the map.
   - The radar redraws every frame while the tab is open, which costs a little CPU.
6. **Pere IV's 21 May production dips at 10:00.** The dip is in the step 04 solar data itself; nobody has looked into why.

## 8. House rules that apply to this work

- **Changing `UI/data`:**
  - Regenerate `UI/data` only through step 09; never edit it by hand.
  - Add fields, never rename or remove them.
- **Writing it up:**
  - Every number gets a source in `Project Notes/references/SOURCES.md`, or is marked ASSUMPTION.
  - Label results measured / modelled / synthetic / assumption.
  - Synthetic demand and modelled sharing are not measured flows.
- **Before running or pushing:**
  - Warn before any run over 30 minutes.
  - Don't push to `main` or to a teammate's branch.

**Screenshots** are in `Project Notes/ui_handover/screenshots/after/`:
- `after-cep9-sharing-spare-chart-*.png`
- `after-p180-production-vs-consumption-*.png` and `after-esc_pereiv-production-vs-consumption-*.png`
- `after-cep9-sharing-radar-*.png` and `after-esc_pereiv-sharing-radar-*.png`
