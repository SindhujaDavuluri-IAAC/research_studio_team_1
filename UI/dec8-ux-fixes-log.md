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
