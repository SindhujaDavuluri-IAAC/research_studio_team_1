# Research tab, part 2 (12 Dec 2026): log

Branch `research-tab-part2-12dec`, from `main` at 4ff0eafa (PR #22 merged; PR #23 not included). One commit per task.
The repo path in the prompt (`C:\Users\breno\OneDrive\Desktop\...`) does not exist on this laptop; the work was done in
`C:\Users\breno\rooftops_repowered_v2`, which has the same origin.

| Task | What changed | Where |
|---|---|---|
| 1 | "How the program is built (system architecture)" drop-down after the pipeline list: four columns (Open data sources, Python pipeline steps 01-09 with the AI badge on 05 and `run_all_properties.py`, Data files, Website) joined by arrows, HTML/CSS boxes, one column under 700 px, caption under it. | `research.html` after the "AI marks a step" line (~l. 89); `research-theme.css` `.arch*` (end of file) |
| 2 | Card "Our research is built on two real properties" before `#s1-map-card`: CEP9 (chip reported) and A160 (chip modelled) side by side, stacked under 700 px; names filled from `PROJECT` via `data-project`. | `research.html` `#projects-card`; `app.js` `start()` (first lines); `research-theme.css` `.projects-*` |
| 3 | " (yellow)" removed from every CEP9 roof display name: 14 in `Pipeline/examples/cep9_actual.json`, 11 in `site_data.json`, 5 in `cep9_owner.json`; `update_roof.refresh_actual_blocks` no longer writes the roof colour into names/groups (the `roof` key stays "yellow"); app.js sentence now "on the Institut roof", and the step 02 detected sentence says "Institut roof" instead of "yellow roof". `grep -rn "(yellow)" UI` finds nothing. | `app.js` validation (~l. 765); `Pipeline/step09_publish_report/update_roof.py` l. 47-60 |
| 4 | Grey block A: key text, tooltip ("Separate system, not in CEP9 108 panels"), `assumption` note under the panel plan (shown only on "As installed"), and the same one-line wording in the owner tool's 3D popup, SVG tooltip and key. | `app.js` ~l. 655, 857-870; `research.html` `#block-a-note`; `owner.js` l. 2544-2670 |
| 5 | Step 01 run for Escola Pere IV, Escola Bogatell and P180 (`Pipeline/data/step01/<id>_building.json`, LiDAR tiles present, no download). Each footprint overlaps its `<id>_owner.json` outline by 99.7-99.9%. `step01.properties` now has 5 records, each with an `id`. `app.js property()` looks records up by id; screening buildings keep the owner.json fallback. All 5 worked-example cards show Address in Catastro, Building height and Roof shape. | `app.js` `property()` (~l. 197); `export_site_data.py` `read_properties` / `property_records`; new `step09_publish_report/refresh_properties.py`; step 09 README |
| 6 | `#host-option` lists "C · Add a battery"; the summary sentence names the chosen option. | `research.html` ~l. 258; `latest-host-runs.js` `render()` |
| 7 | Section 4 renamed "How is energy shared with neighbours" (rail, eyebrow, h2, both card eyebrows; id `neighbours` kept). The match card shows CEP9's 5 members only, with 3 buttons: Actual · fixed shares (reported; `D.agreed`, `roi.legal_fee0`) with the 30/13/13/14/30 table; Modelled · own cables (`D.sharing.typical.without`, `roi.wired`, cable length from `cable_m_source`); Modelled · hourly coefficients (`D.agreed_hourly`, `roi.legal_hourly`). 4 stats in `SHARE_COL` colours and one stacked bar per member (used + to the grid). Group bars, "How are groups selected?", "What each building adds" and "View exact group comparison values" removed; `D.match` stays in the data. New footnote "Building use is an estimate, not meter data." | `research.html` `#neighbours`; `app.js` `match()` (~l. 415-500); `research-theme.css` (buttons wrap on phones) |

Tests: `Pipeline` `python -m pytest -q` 459 passed; `UI/tests/research_smoke.py` desktop and mobile passed;
`UI/tests/test_local_links.py` 3 passed. Checked in Chrome at 1400 and 390 px: no console errors from the page
(the only console error is the test script itself blocking Google Fonts).

## CHECK for Breno

- [ ] **Task 1:** in the code, OpenStreetMap is the **address fallback** (Nominatim in `step01_select_host/geocode.py`), not a source of heights. The heights come from LiDAR. The box says "OpenStreetMap Nominatim (address fallback)".
- [ ] **Task 1:** prices come from REE's REData API (`apidatos.ree.es`), not ESIOS, so the box says "REE REData PVPC prices".
- [ ] **Task 2:** the CEP9 and A160 texts are typed in `research.html` as the prompt gave them. Only the project names come from `PROJECT`.
- [ ] **Task 3:** `update_roof.py` now builds names without any roof colour, so a later rerun would also drop "(red)" from Escola Pere IV names. The "(red)" names already in `cep9_actual.json` are unchanged.
- [ ] **Task 4:** "22 panels" is typed in the note. It matches `cep9_actual.json` block A (20 + 2 panels).
- [ ] **Task 5:** I did **not** run the full `export_site_data.py`. It rebuilds the whole `site_data.json` and would overwrite the later CEP9 refreshes. Instead, the new `refresh_properties` rewrites only `step01.properties`, with the same record shape. `export_site_data --property` now also takes `id=path`, so a full export keeps the ids.
- [ ] **Task 5:** the new records were run without `--heritage`, so "Heritage protected" shows "—" for Pere IV, Bogatell and P180 (inside the "Building records" drop-down).
- [ ] **Task 5:** P180's Catastro address is "CL PALLARS 178"; its outline overlaps p180_owner.json by 99.8%.
- [ ] **Task 6:** the prompt says every case has `options.C` on legal, legal_hourly and wired. It does, but three cases (CEM La Mar Bella, CEM Bogatell, Escola La Mar Bella) have no `legal_hourly` run, only `legal_fee0`. So on the default route they show "Not available" for every option, not just C.
- [ ] **Task 6:** `B+C` exists only on the wired route and is not added.
- [ ] **Task 7, "Owner earns":** this is `roi.<run>.options.B.cash_in[0]` (year 1, option B). For Actual (`roi.legal_fee0`) that includes €5,037 of guest sales, while `D.agreed.guest_price_share_of_grid` is 0 (power given for free). Team to confirm which the Actual button should show.
- [ ] **Task 7, Own cables "Owner earns":** `roi.wired` gives €8,143 in year 1, while `D.sharing.typical.without.owner_total_eur` gives €8,117. The grid income differs: €37 against €11.
- [ ] **Task 7, Own cables per member:** "to the grid" is not modelled per member, so each bar says "to grid — (not modelled)".
- [ ] **Task 7, chips:** the `reported` chip is on the Actual button and on the shares table. The kWh under the real split are still modelled, and their chips say so.
- [ ] **Task 7, Can Felipa:** the page's member name is "Can Felipa civic centre" (`MEMBER` in app.js); the task 2 text says "Can Felipa social services".
- [ ] **Overlap with PR #23, `#host-option`:** both branches add the same option C line.
- [ ] **Overlap with PR #23, `site_data.json`:** the file is one line, so merging both PRs will conflict on it. After the merge, rerun `refresh_properties` (task 5) and keep PR #23's other data.
- [ ] **Overlap with PR #23, step 07 rerun:** PR #23 reran step 07 for the `D.match` figures, which this page no longer shows.
- [ ] **Overlap with PR #23, step 01 records:** PR #23's `cep9_real_blocks` copies A160 fields into `step01.properties`. Check that the `id` fields survive.

## Follow-up 12 Dec

| Fix | What changed | Where |
|---|---|---|
| 1 | Actual · fixed shares, "Owner earns": the big value is the owner's year-1 money without the sales to members (total − `year1.guest_sales_eur`, both from the data: €2,323). Under it: "€7,360 if members paid for their share". Note with chip `reported`: "CEP9 members get their share for free (CEP9 chair, email 27 Nov 2026)." The two modelled buttons are unchanged. | `app.js` `match()`, Owner earns stat; `research-theme.css` `.stat-alt`, `.stat-note` |
| 2 | "Owner earns" on all three buttons comes from `roi.<run>.options.B.year1` only (own use + sales to members + grid income), added up as the Investment tab does (`owner.js` `moneySoFar`). The sharing summary (`D.sharing.typical.without.owner_total_eur`) is not used for this stat. The two sources differed only in grid income: €37 in `roi.wired` against €11 in the sharing summary. | `app.js` `match()`, `yr1` |
| 3 | The CEP9 member is shown as "Can Felipa (social services)": display names only; the id `can_felipa` is unchanged. | see the grep below |
| 4 | Own cables per member: the grid part stays "not modelled". No change. | - |

Fix 3, files changed (number of names replaced): `UI/app.js` (1, `MEMBER`), `UI/research.html` (1, title block), `UI/data/site_data.json` (6), `UI/data/cep9_sharing.geojson` (1), `Pipeline/examples/cep9_members.csv` (1), `Pipeline/step01_select_host/cases/cep9.json` (1), `cases/cep9_map.geojson` (1), `cases/cep9_next_door.json` (1), `Pipeline/data/neighbours/cep9/candidate_buildings.geojson` (1).

`grep -rn "Can Felipa" UI Pipeline --include=*.js --include=*.html --include=*.json --include=*.csv --include=*.py` after the change:
- `UI/app.js:327`, `:1044`, `:1067`: code comments ("Can Felipa, Maria Espinalt, ...").
- `UI/app.js:332`: `MEMBER.can_felipa.name` "Can Felipa (social services)".
- `UI/research.html:156`: title block, "Can Felipa (social services)".
- `UI/data/site_data.json` (one line): 6 × "Can Felipa (social services)", plus the existing prose "Can Felipa 10 m", "Can Felipa is heritage level C ...".
- `Pipeline/examples/cep9_members.csv:3`: "Can Felipa (social services)".
- `Pipeline/step01_select_host/cases/cep9.json:71`: name; `:244`, `:249`: prose ("Can Felipa 0.13", "Can Felipa and the fire station ...").
- `Pipeline/step01_select_host/cases/cep9_next_door.json:87`: name.
- `Pipeline/step01_select_host/known_gaps.json:29`: prose "Can Felipa (a CEP9 member, not a host) is level C."

Tests: `research_smoke.py` desktop and mobile passed; `test_local_links.py` 3 passed; `Pipeline` `pytest -q` 459 passed (a `.csv` changed).

### CHECK for Breno (follow-up)
- [ ] **Fix 2:** the prompt gives €8,117 for `D.roi.wired`, but `roi.wired` option B year 1 adds up to €8,143 (own use 5,380 + sales to members 2,726 + grid income 37). The Investment tab's CEP9 own-cables money uses this €8,143 too. €8,117 is the sharing summary (`owner_total_eur`, grid income 11). The page now shows €8,143, from `roi.wired` only.
- [ ] **Fix 1:** the paid total (€7,360) and the sales to members (€5,037) are both `roi.legal_fee0` option B year 1. The free-share figure (€2,323) is own use €2,076 + grid income €246.
- [ ] **Fix 3:** the prose mentions of "Can Felipa" (heritage note, distances, shares) are left as they are. Only the member's display name changed.
- [ ] Step 01 in part 2 also wrote `Pipeline/data/step01/esc_bogatell_building.geojson` (a side output of `find_building`). It is untracked and not committed.
