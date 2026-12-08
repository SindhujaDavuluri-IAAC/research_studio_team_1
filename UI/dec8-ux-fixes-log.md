# UI fixes round, 8 Dec 2026: log

Branch `dec8-ux-fixes`, from `dec8-showcase-hourly`, one commit per task. Only UI/ changed. No pipeline numbers or data files were touched.

## Status

| Task | Status | Commit |
|---|---|---|
| 1. Start page map: remove "3D BUILDINGS" | DONE | bdb3038 |
| 2. CEP9: real plant in the monthly bars | DONE | ab19c3b |
| 3. "Change building" as a solid green button | DONE | 265aaef |
| 4. Map view toggle beside Panel orientation | DONE | 9d5850e |
| 5. Smaller intro text under the tab headings | DONE (see choice) | 2dd0e63 |
| 6. Energy to spare: Panel type + Layout toggles, new names | DONE (see notes) | 64b4d9b |
| 7. The same toggles on the Sharing tab | DONE (see notes) | 08a9412 |
| 8. Investment map: arrow heads 25% smaller | DONE (see notes) | ed6aa43 |
| 9. Partner slider above the line chart | DONE | dcb55f8, test fix 60d6077 |
| 10. Research tab shows the full project research | DONE (see notes) | 931eba1 |

No task failed, so none was reverted.

## Choices made where the brief was open

- **Task 2.** The real plant's monthly values come from the research view's "Actual" layout in `data/site_data.json`, which CEP9's owner page already loads. No values were added or copied.
  - The bars use the research view's real-plant colour (`--actual`, #d81b60) and the same hatch style.
  - CEP9 publishes no monthly figures. These months are the reported yearly total spread with our model's monthly shape, as on the research page, and the tooltip says so.
- **Task 3.** There are no CSS colour variables in owner.css, so `.back` was added to the existing active-button rule (`.seg button[aria-pressed=true]`). No new colour was introduced.
- **Task 5.** The intro paragraph was 16 px, not ~22 px. A 20% cut gives 13 px, with line height 1.6. The heading is unchanged.
- **Task 6.**
  - The toggles are one component (`HourlyCharts.layoutPicker`), shared with Task 7.
  - The state is shared with the Roof tab (`state.wp`, `state.option`), so a choice on any tab carries to the others.
  - With "As installed", Panel type is greyed with the tooltip "the real plant is fixed at 540 W".
  - The other layout names were also renamed on the research view: the layout tabs ("Commercial Standard, neat blocks"…) and one sentence in the CEP9 validation note.
  - Pipeline-written text inside `data/site_data.json` still says "540 W neat blocks". It was left unchanged because the data is regenerated only through step 09.
- **Task 7.**
  - A layout is open on Sharing when the pipeline ran its sharing: the layout fits, is not marked `not_run`, and is the main layout or has its own scenarios. Otherwise it is greyed with a lock.
  - CEP9's sharing is the real plant's agreement, so Sharing shows "As installed" only, with Neat blocks and Fill the roof locked.
  - The Production vs consumption chart uses the chosen layout's production and host demand from the hourly file, the same data as Energy to spare. The partners' demand comes from the file's main block, because that is the only place it is exported.
- **Task 8.** An ArcGIS line marker has no size setting; it scales with its line's width. The arrow head is now drawn on a second, same-colour line layer that is 3 px wide instead of 4 px (−25%), laid over the unchanged 4 px arc. In a headless browser the map was only checked at city zoom, where the head size can't be measured.
- **Task 9.**
  - On the hourly route, the title, slider and "Shared: …" line sit directly above the chart.
  - The fixed route has no slider, so its title stays with the partner list.
  - Moving the slider redraws the chart, the caption ("the N partners chosen") and the "28 buildings found within 100 m; N share…" line straight away.
- **Task 10.**
  - The tab shows the separate research page itself, `research.html?embed=1`, in an iframe in place of the map. No text was copied.
  - `?embed` hides the research page's own top bar, opens outside links in the whole window, and keeps the EXPLORE menu as a left rail at the column's width (600–860 px).
  - Without `?embed`, research.html is unchanged.
  - On a phone, the research page sits in the tab under the evidence card.
  - The project research is CEP9's study, as in the separate view, whichever building is open.

## Checks

- UI tests: `candidates_smoke.py`, `research_smoke.py` and `test_local_links.py` all pass. The smoke test was updated for the new switches (Task 6) and the slider's new place (Task 9).
- Console errors: none on the start page or on all five tabs for CEP9 and Escola Pere IV (headless Chrome, 6 s per page). The branch before these changes gives the same result.
- Seen only in longer headless runs, before and after these changes:
  - repeated ArcGIS `[esri.views.support.Scheduler] Exception in task "overlay"` messages while the 3D map is hidden;
  - a 404 for `favicon.ico` (the site has no favicon).

# Task List B (UI round 2, 8 Dec 2026)

Same branch, one commit per task. Only UI/ changed: no pipeline run, no data file touched, no pipeline number changed.

## Status

| Task | Status | Commit |
|---|---|---|
| 1. CEP9 real plant: one style everywhere | DONE | eb22881 |
| 2. CEP9 Energy to spare: unlock the what-if options | DONE (Low / High stay locked: no data) | 198e1c3 |
| 3. Panel orientation toggle on more tabs | DONE (see notes) | b4075e2 |
| 4. Estimated costs on Roof potential and Investment | DONE (see Not run yet list) | 750df99 |
| 5. Partner slider on the Investment tab | DONE | 8c38548 |
| 6. Sharing map: same arrows as Investment | DONE | 5fac963 |
| 7. "Money the owner has made so far" on Investment, all 5 buildings | DONE (see notes) | 08b908d |
| 8. Start page: dot colours | DONE | fb55077 |

No task failed, so none was reverted.

## Options shown as "Not run yet" (data not in the exported files)

| Building | Tab | Option | What is missing |
|---|---|---|---|
| CEP9 | Energy to spare | Demand scenario Low and High | `data/hourly/cep9.json`: every layout's `scenarios` is `["base"]` only (no low / high `spare_kwh` or `totals`) |
| CEP9 | Energy to spare | Panel orientation South | `data/hourly/cep9.json`: `layouts` has no `*_south` keys |
| CEP9 | Roof potential | Estimated upfront cost and maintenance, every modelled layout | `data/site_data.json` has no `layouts` block; its `roi` is the real plant's (58.32 kWp) only. Investment shows that as installed |
| A160 | Roof potential, Investment | Estimated costs for Commercial Standard fill the roof, Residential Standard neat blocks, Residential Standard fill the roof (East-West) | `data/a160_case.json` `layouts` has only `540_neat` and the four `*_south` keys |
| All worked examples | Sharing, Investment | Panel orientation South | Shown as "Coming soon", as the brief asked |

## Choices made where the brief was open

- **Task 1.**
  - The single source is CSS: `--real-plant` (#d81b60), `--real-plant-tint` and `--real-hatch` on `:root` in owner.css. The monthly bars, the table key, the map legend and the panel-plan key use them.
  - owner.js reads `--real-plant` for the 3D and aerial map. The ArcGIS 3D view has no hatched fill, so the map draws a light pink fill, a solid pink outline, and pink north-east lines 0.6 m apart, clipped to each block. That matches the bars' -45° stripes.
  - The legend entry is now "Real plant (CEP9)". Block A (not in use) stays grey.
- **Task 2.**
  - With "As installed" picked, both panel types can be clicked: each opens that panel type's layout.
  - "what-if" sits under Neat blocks, Fill the roof and the 420 W panel type, in the South option's sub-label style. A what-if layout also gets "(what-if)" in the chart and plan titles.
  - The plan on the left always shows the real plant in the pink hatch, whatever the "Show the real plant" box on the Roof tab says.
  - The same picker on Sharing shows the what-if labels too. CEP9's Sharing still offers only As installed, as decided in round 1.
- **Task 3.**
  - Energy to spare's switch shares `state.orient` with the Roof tab and moves it.
  - Sharing and Investment show East-West selected and South locked ("Coming soon"), with no other logic, as asked.
  - **Known mismatch:** these two tabs already followed South when it was picked on the Roof tab (round 1, hourly route). If South is picked there, their numbers are South's while this switch still shows East-West. I left that logic unchanged because the brief said "no other logic"; it needs a decision.
- **Task 4.**
  - The figures are option A (the panels alone) of the layout and route shown: `capex_eur` and `year1.upkeep_eur` from step 08. These are the same numbers the Investment tab's "invest €…" and cost breakdown use.
  - A layout counts as run when the case's `layouts` block has it (main, or with its own scenarios).
  - **Pre-existing, not changed:** for a layout that is not run (A160's three above), the Investment tab still shows the main layout's money, because `layoutCase()` falls back to it. The new cost figures say "Not run yet" instead.
- **Task 5.**
  - The slider shows where the Sharing tab has one: the hourly route of a worked example with partners that can be clicked. CEP9 has no slider (its members are the real agreement), and neither do the fixed route or own cables.
  - Both sliders use `state.communityN`. Dragging the Investment slider redraws Sharing, Investment and the map straight away.
  - Every count, 0 to 5, has precomputed money (32 subsets per layout), so nothing is locked. A count without money would say "Not run yet".
  - Fixed while doing this: with 0 partners the Investment map used to fall back to the default members' arcs; it now draws none.
- **Task 6.**
  - One helper, `partnerArc()`, draws the arcs on both maps. Colour = the partner's rank in the top 5, otherwise its place in the case's neighbour list, so a partner has the same colour on both tabs.
  - The Sharing map keeps a coloured dot at each partner as the click target. Removed partners stay grey with "Type · removed".
  - During the radar scan the arcs fade in with the other overlays.
  - The legend's "Proposed link" is now "Solar link, one colour per partner".
- **Task 7.**
  - The line follows the option shown as recommended on the tab, for the route, demand scenario, layout and partners chosen.
  - Year 0 = 2021, minus the upfront cost. Each later year adds that year's cash in minus cash out (step 08's yearly `cash_in` / `cash_out`, the same run as the gain / loss chart). The line is not discounted, and the card says so.
  - It marks break-even with a dot and "Breaks even in year N (YYYY)", and draws a thin "Today (2026)" line.
  - **Straight line:** the partner subsets export year-1 money only, so with the slider moved or partners removed the line is straight: the same year-1 net gain every year. The card says so.
  - **Start year and prices:** 2021 comes from the brief (CEP9's tender is from 2021; ASSUMPTION). The research card has no past-price series; it re-discounts the same 25-year flows. All five buildings therefore use the pipeline's one price year for every year, and the card says past prices are not exported.
  - CEP9 is labelled "Actual case study"; its money is modelled from the published figures. The other four are labelled "What-if, modelled: if this roof had got panels in 2021, like CEP9".
  - On the Research tab the card is hidden in the embedded view only (`.embed #roi-card`). The separate research page still shows it, so that view keeps working.
- **Task 8.**
  - `properties.json` is in Pipeline/examples, outside the folder the site serves, so the page cannot read it. The dots use `showcase` in `data/buildings.json`, which step 09 copies from properties.json; it lists the same 5 buildings.
  - Green = `--site-green` (#173e34, the site's buttons and logo); gold = `--site-gold` (#d6ad5c, the sun marks and roof bars).
  - Both the HTML dots and the ArcGIS markers changed. The key "Full study / Screening only" shows on the start page only.

## Checks (Task List B)

- UI tests: `candidates_smoke.py` passes after every task. `research_smoke.py` and `test_local_links.py` (3) pass.
  - Smoke test updated for Task 2: CEP9's panel types are open, the layouts carry "what-if", the titles end "(what-if)", and the real plant stays on the plan.
- Console errors: none on the start page or on all five tabs for CEP9 and Escola Pere IV (headless Chrome, 6 s per page).
- Checked by hand in the browser:
  - CEP9 roof in 3D and aerial view (pink hatch);
  - CEP9 Energy to spare with 420 W what-if;
  - Pere IV Energy to spare South;
  - Pere IV and CEP9 Sharing maps (arcs, labels);
  - the Pere IV Investment slider at 0, 1, 3 and 5;
  - the money-so-far card on all 5 worked examples (scenario and slider changes);
  - start page dots.
- Seen only in longer headless runs, as before: ArcGIS `Scheduler ... "overlay"` messages while the 3D map is hidden, and the `favicon.ico` 404.

# Task List B follow-up (8 Dec 2026)

| Fix | Status | Commit |
|---|---|---|
| 1. Sharing and Investment always use East-West | DONE | f918741 |
| 2. Layouts with no money results: locked "Not run yet", no fallback | DONE | 66b5d15 |
| 3. Money made so far: say which prices it uses | DONE | 69d4eac |

No fix failed, so none was reverted.

- **Fix 1.**
  - Sharing and Investment read the East-West layout (`moneyKey()`, panel type and layout without `_south`), whatever orientation is picked. South no longer forces the hourly route or the closed-at-weekends schedule.
  - The shared orientation state is unchanged: Roof potential and Energy to spare still show South when it is picked, and the Roof tab's cost figures follow South.
  - A layout picked on Sharing or Investment keeps the roof tabs' orientation.
  - South there is locked with the tooltip "East-West only: South is a what-if on Roof potential and Energy to spare". When South is the shared pick, the note "Sharing and money use East-West, the preferred layout. South is a what-if on the roof tabs only." shows above the switch.
  - The smoke test's orientation check was updated to this rule.
- **Fix 2.**
  - Rule: a case with a `layouts` block that does not list the East-West layout, or lists it as `not_run`, has no sharing or money results for it.
  - Investment and Sharing show "Not run yet: no sharing or money results for this layout. Pick another layout above." instead of the main layout's money and sharing. The maps draw no partners for it.
  - Investment now has the Panel type + Layout switches, as Sharing does. Layouts without money are greyed with a lock and the tooltip "Not run yet".
  - In "Compare the layouts" such a layout reads "Not run yet" (it used to say "does not fit on this roof").
  - Applies to every building. Today it affects only A160: Commercial Standard fill the roof, Residential Standard neat blocks, Residential Standard fill the roof.
- **Fix 3.** Added under the chart: "Uses the tool's current price set for every year since 2021, not actual past prices." The "Cash, not discounted" note stays.
- **Checks.**
  - Smoke test passes after each fix.
  - No console errors on Investment and Sharing for A160, CEP9 and Escola Pere IV; only the known `favicon.ico` 404.

## Commit, merge and push

- The true-south experiment was committed on its own: ae50d34, "true-south experiment, not used in UI".
- `origin` = https://github.com/brenosouzasader-arch/rooftops_repowered_v2.
- **Merge:** `origin/main` (027e1d1) was merged into `dec8-ux-fixes` as 4b0877b, with no conflicts.
  - It brought in no file changes: `origin/main` only held the merge of PR #5 (our older `dec4-showcase-hourly`), already in this branch.
  - Sindhuja's fork (`upstream/main`) is at the same commit, so none of her work is waiting.
  - UI/ was unchanged by the merge, so the smoke test result from 69d4eac stands.
- **Pushed:** `dec8-ux-fixes`, with upstream tracking set.
  - `dec8-showcase-hourly` had no unpushed commits, so it was not pushed again.
  - Nothing was force-pushed, and nothing went to `main`.
- **Conflicting files left for a person:** none.
- Last commit: this log commit, on top of 4b0877b.
