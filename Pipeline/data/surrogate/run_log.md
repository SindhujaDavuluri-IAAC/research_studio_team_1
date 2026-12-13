# AI surrogate run log

## Report: fully offline AI estimate + all of Barcelona (13 Dec 2026, night)
1. **Bulk files vs Consulta_DNPRC** (411 buildings with both: 398 Poblenou roofs + 13 studied):

   | Public services read as | Kind match | Floor area diff, median / p90 | Option match |
   |---|---|---|---|
   | school (kept) | 88.3% | 0.1% / 371% | 90.3% (studied: 13 of 13) |
   | office | 87.3% | 0.1% / 371% | 89.8% (studied: 12 of 13) |

2. **City index:** 69,911 buildings (one per plot), 319,559 building parts and 78,062 parcels, built in 97 s (140 MB). District and barri tagging from Open Data BCN: 73 barris; 2 hosts are outside every barri.
3. **Hosts estimated city-wide:** 3,962 of 3,962 (0 failed), **A 1,455, B 2,507**. 3,204 are outside Sant Martí and marked extrapolated. Floor area: 3,565 from the bulk files, 397 from a cached Consulta_DNPRC reply. 1,544 have an estimated building type (industrial or retail).

   | District | Hosts | A | B |
   |---|---|---|---|
   | Ciutat Vella | 374 | 195 | 179 |
   | Eixample | 621 | 439 | 182 |
   | Gràcia | 195 | 67 | 128 |
   | Horta-Guinardó | 180 | 34 | 146 |
   | Les Corts | 188 | 82 | 106 |
   | Nou Barris | 148 | 19 | 129 |
   | Sant Andreu | 479 | 82 | 397 |
   | Sant Martí | 758 | 263 | 495 |
   | Sants-Montjuïc | 666 | 133 | 533 |
   | Sarrià-Sant Gervasi | 351 | 141 | 210 |
   | no district | 2 | 0 | 2 |

4. **Run time:** the estimates took 7.6 min (456 s for 3,957 hosts, plus 5 in a first test), **0.12 s per host** (0.12 s after the first 200). Catastro requests sent: 0 (794 replies read from the cache, 0 fetched). The whole prompt took about 46 min.
5. **JSON:** `UI/data/ai_estimates_bcn.json` is 3.5 MB, under 8 MB, so every building keeps its own ranges. Page check (headless Chrome): no console errors. The Poblenou view opens with 400 roofs. "Show all Barcelona" loads 3,962 roofs in clusters, and the district filter works (Sants-Montjuïc: 666). The card notes show, and switching back returns to Poblenou. **Passed.**

Choices:
- Both public-services mappings were tried, although school already matched in more than 85% of buildings; school was kept.
- Plots with no use in the bulk file (169 of at least 400 m²) are left out. The 14 plots of the studied buildings are skipped.
- Results are saved after every host (not every 200), so a restart loses nothing; progress is printed every 200.
- Step 07's neighbour answers are kept in memory for the whole city run, instead of its JSON file being read and rewritten for every host. That is why it runs at 0.12 s instead of 0.7 s.
- The no-network guard blocks every socket connection with an error that step 07's `except Exception` can't swallow. A Catastro reply that isn't on disk also stops the run. Neither happened.
- The page's city view draws pins at one size: clusters with a size-by-roof variable lost their coloured circle.
- An earlier README edit (61a9f5e7) had dropped the "## Limits" heading; it is back.
- Known oddity: footprints are added up per plot, and 13 hosts sit on plots over 100,000 m² (port, campuses, industrial estates). Their estimates are far outside the training data; this is noted in the README limits.
- Tests: `tests/test_surrogate.py` 9 passed (new: host floor area from a hand-made GML with an official area and one with parts only; the no-live-request guard).

## Part 3: every large non-residential roof in Barcelona (13 Dec 2026, night)
- `bcn.py hosts`: of 69,911 plots, 14,043 have at least 400 m² of footprint. Of those, 9,898 are residential or agricultural, 169 have no use and 14 are studied plots, which leaves 3,962 hosts: 1,383 public services, 1,013 industrial, 808 office and 758 retail.
- `bcn.py estimate`: `predict(find=True, catastro="local", host_area="auto")` on the city index. 3,962 estimated, 0 failed, 0 requests.
- `bcn.py write`: `UI/data/ai_estimates_bcn.json`, with the same entries as `ai_estimates.json` plus `district`, `barri`, `host_area`, `kind_estimated` and `extrapolated`; also `UI/data/ai_bulk_check.json` for the page's accuracy panel.

## Part 4: beta page (13 Dec 2026, night)
- `ai-beta.html` still opens on Poblenou. A "Show all Barcelona" switch loads the city file, and a district filter (with counts) narrows the map, list and summary.
- Pins are client-side FeatureLayers; the city layer uses FeatureReductionCluster. Clusters take the colour of their most common option, are labelled with their count, and zoom in on click.
- Card notes: "Outside the area the model was trained on", "Building type estimated" and "Floor area estimated from Catastro bulk data". The card also shows the barri and district.
- The "How accurate is it?" panel has a new table comparing the bulk files and Consulta_DNPRC for both mappings.

## Part 1: host floor area by use from the bulk files (13 Dec 2026, night)
- `local_catastro.host_use_area_estimate(refcat)` / `host_bulk(refcat)`: m² per use from the bulk Buildings file. The area is the official area (`value`) of the plot's buildings, or, when one is missing, building parts' footprint × floors above ground.
- Use mapping (ASSUMPTION): 4_1_office → office; 4_3_publicServices → school; 3_industrial and 4_2_retail → office shape with `kind_estimated`; 1_residential and 2_agriculture → not a host. Any other or missing use → office, `kind_estimated`.
- `--host-area live|bulk|auto` in `predict` (auto: the cached Consulta_DNPRC reply if there is one, else bulk; never a request). Each estimate records `host_area` and `kind_estimated`.
- Check (`bulk_check.py`, 3 min) on the 411 buildings with a cached Consulta_DNPRC reply (398 Poblenou roofs + 13 studied buildings; 2 Poblenou roofs are missing from the extract):

  | Public services → | Kind match | Floor diff median / p90 | Demand diff median / p90 | Option match | Studied buildings |
  |---|---|---|---|---|---|
  | school (kept) | 88.3% | 0.1% / 371% | 15.1% / 370% | 90.3% | 13 of 13 |
  | office | 87.3% | 0.1% / 371% | 16.7% / 418% | 89.8% | 12 of 13 |

- Choice: both mappings were run although school was already above 85% (simpler to log both than branch); school matched better and was kept.
- Why the p90 is so large: the bulk official area is the gross area of every use in the building, while Consulta_DNPRC gives each use separately and our demand rule counts only the kind's own uses. A school with flats above it, for example, gets the whole building as school floor.

## Part 2: city-wide index and districts (13 Dec 2026, night)
- `catastro_atom.py index --city`: the whole municipality from the two zips already on disk, in 97 s: 69,911 buildings on 69,911 plots, 319,559 building parts, 78,062 parcels (`atom/barcelona_city_index.pkl`, 140 MB, git-ignored). The Poblenou index file is unchanged.
- Districts and barris: Open Data BCN dataset `20170706-districtes-barris`, found through the CKAN `package_show` API. The resource `BarcelonaCiutat_Barris.json` (73 barris, last modified 12 Nov 2024) has polygons in ETRS89 / UTM 31N, the same CRS as the index, so no reprojection is needed. Saved to `atom/` (git-ignored).
- `districts.tag(x, y)`: point in polygon on each host's footprint centroid. ASSUMPTION: a point up to 50 m outside every barri (coast line) takes the nearest one. 2 of the 3,962 hosts are farther out (port / Zona Franca) and stay untagged.
- Speed fix in `local_catastro.py`: a plot with no building was found by scanning every parcel; it is now a lookup by reference (78,062 parcels in the city index).

## Report: Catastro bulk download (INSPIRE ATOM) for the AI beta (13 Dec 2026, night)
1. **Download:** both from Catastro's ATOM feeds (top feed, then province 08, then the BARCELONA entry, municipality code 08900). Feeds updated 21 Aug 2026; downloaded 13 Dec 2026.
   - `A.ES.SDGC.BU.08900.zip` (buildings): 49.7 MB, 8 s.
   - `A.ES.SDGC.CP.08900.zip` (cadastral parcels): 16.9 MB, 2 s.
   - Unzipped GML: buildings 338 MB, building parts 815 MB, parcels 176 MB.
2. **Index** (Poblenou box + 200 m, built in 31 s, 9.9 MB): 5,131 buildings, 22,965 building parts and 5,691 parcels.
3. **Local vs live**, on the 164 buildings whose neighbours were searched live, rerun with `--catastro local` (no request at all):
   - same option: 164 of 164 (100%)
   - same guest count: 92% (median difference 0)
   - guest demand: median difference 0.1%
   - shared kWh: median difference 0.4 kWh (median shared 29,818 kWh)
4. **The 236 "guests estimated" buildings:** 234 now have searched neighbours (`--find-guests --catastro auto`). The other 2 failed, because their building is missing from the 21 Aug extract, and keep "Neighbours estimated, not searched".
   - Live requests: 235 Consulta_DNPRC requests for the hosts' floor area by use (1 was already cached), plus 1 building/parcel call outside the box. 9 "is Catastro open again?" probes and 1 refused request were also sent.
   - Time: 44 minutes in all, of which about 40 were waiting out Catastro's hourly limit (it reopened after 8 five-minute waits). About 0.7 s per building after that.
5. **Final map:** 400 roofs, best option **A 171, B 229**.
   - 164 searched live: A 67, B 97.
   - 234 searched on the bulk data: A 102, B 132.
   - 2 estimated: A 2.
   - Before the re-search, the map was A 177, B 223.

Choices:
- `predict`'s new option is `--catastro-data`, because `--catastro` already takes the reference. Part B has `--catastro` as asked.
- Guests need no Consulta_DNPRC request: step 07 takes a guest's floor area from its Catastro building parts, which the bulk files have. So the `"guest_area": "inspire_estimate"` flag was never needed and no guest uses it.
- A plot inside the box with no building in the extract counts as empty. 2 of the 488 candidate plots have a building live but not in the extract.
- `compare-local` gives step 07 an empty neighbour cache (`_local_compare/`), so every neighbour really comes from the local copy and not from the earlier live searches.
- The re-search puts the buildings whose host reply is already cached first, so they are not held up behind one that waits for Catastro.
- Tests: `tests/test_surrogate.py` 7 passed, including a tiny hand-made GML of 3 buildings -> index -> the 100 m query returns the right 2. Browser check: no console errors, and both card wordings and the source line are shown.


## Report: AI beta, more data + Poblenou estimates + beta page (13 Dec 2026, evening)
1. **Variants:** 20,000 in total (5,000 from before, plus 15,000 new ones with seed 1; 0 failed, 0.23 s each). Part A took about 71 minutes: 59 for the new variants, 9 for the learning curve and 3 for the final training.
2. **Learning curve** (leave one building out on the 702 real runs; % within 10% for surplus / NPV A / NPV B / payback B, then % right for the option):

   | Variants | Base inputs | With the 3 sharing inputs |
   |---|---|---|
   | 0 | 69 / 35 / 34 / 58 / 76 | 70 / 35 / 31 / 60 / 75 |
   | 500 | 82 / 52 / 47 / 66 / 88 | 86 / 54 / 51 / 69 / 87 |
   | 1,000 | 84 / 54 / 47 / 65 / 87 | 84 / 55 / 50 / 69 / 86 |
   | 2,000 | 86 / 62 / 57 / 78 / 87 | 88 / 57 / 54 / 78 / 87 |
   | 5,000 | 87 / 62 / 60 / 76 / 87 | 87 / 60 / 54 / 81 / 88 |
   | 10,000 | 87 / 64 / 59 / 80 / 87 | 86 / 63 / 58 / 79 / 88 |
   | 20,000 | 86 / 63 / 58 / 83 / 86 | 84 / 67 / 57 / 86 / 87 |

   **Did more data help NPV B? Up to about 5,000 variants, yes:** 34% with no variants, 60% with 5,000, then flat (58% with 20,000). The three sharing inputs did not help NPV B. The rule "fewest variants within 1 point of the best overall score" kept **10,000 variants with the base inputs** (75.2 vs the best 76.0).
3. **Final leave-one-building-out metrics vs the previous run** (MAE / within 10%):

   | Target | Previous (5,000 variants) | Final (10,000 variants) |
   |---|---|---|
   | Self-use share | 0.01 / 100% | 0.01 / 100% |
   | Surplus kWh | 1,601 / 87% | 1,444 / 87% |
   | Shared kWh | 4,500 / 66% | 4,987 / 64% |
   | kWh to the grid | 5,430 / 43% | 4,802 / 44% |
   | NPV A | 5,391 / 65% | 4,537 / 64% |
   | NPV B | 15,614 / 51% | 13,153 / 59% |
   | Payback A | 0.32 / 98% | 0.27 / 99% |
   | Payback B | 1.34 / 69% | 1.11 / 80% |
   | Option right | 86.5% | 86.9% |
4. **Part B:** 3,889 plots in the box. 2,405 plots were under 400 m2, 290 had no building, 169 had a footprint under 400 m2, 522 had another main use and 15 were the studied buildings. That left 488 buildings, and the 400 largest were estimated. None failed and none was left out.
   - **164 with the real neighbour search** (`--find-guests`): 145 from this machine's requests and 19 from the teammate's cache zip. Best option A 67, B 97.
   - **236 with neighbours estimated, not searched** (median guests of the real searches, taken as offices): Catastro's hourly limit refused this address from about 19:50 for the rest of the evening, and no further request was sent. Best option A 110, B 126.
   - **On the map:** A 177, B 223.
   - The P180 / Pere IV check needed live requests. With Catastro off-limits it ran on the Catastro values already on disk (no request) and matched the pipeline's option for both: P180 A, Pere IV B.
5. **The beta page, locally:** from `UI/`, run `py -m http.server 8000`, then open http://localhost:8000/ai-beta.html (or follow "AI estimate (beta) ↗" in the header of index.html).

## Part A: more data (13 Dec 2026, evening)
- `make_variants.py` got `--start` (first variant number) and a `guest_ids` column. Batch 2: `--start 5000 --max-variants 15000 --seed 1`, 15,000 new variants in 3,548 s, none failed. Pipeline labels in all 20,000: A 9,895, C 6,534, B 3,571.
- `features.py` adds three inputs: PV share on weekends and holidays, estimated surplus share, and the guests' daytime share. The first batch's guests were replayed from seed 0; the replay matched every variant's guest count (20,000 of 20,000).
- Choice: "open at weekends" copies Friday's hours onto the weekend in step 05's rule shape (the simpler option); a sports host takes the office shape.
- Finding: the PV share on weekends and holidays is almost the same for every roof (32.5-32.6%), so it carries almost no information.
- The estimated surplus is fed to the model as a share of the yearly PV (size-free), like the targets.
- Learning curve: nested subsets (first N variants in a fixed shuffled order, seed 0). Overall score = mean of the 5 numbers. It took 550 s.
- The ± bands now come from the leave-one-building-out errors on the real runs, not GroupKFold (as Part B asked).

## Part B: Poblenou estimates (13 Dec 2026, evening)
- Catastro replies are cached by a stand-in for `requests.get` handed to the step 01 / step 05 modules (`catastro_cache.py`). No existing file was changed.
- Catastro refused requests ("Ha superado el limite de peticiones por hora") after about 7,500 requests: about 3,000 for the building search and 4,500 for the neighbour searches of 150 buildings. It was still refusing more than 2 hours later. A refusal inside step 07's search is counted as a failure of that building, because step 07 skips a plot whose request fails and would otherwise drop guests without a word.
- `prefetch_catastro.py` and `prefetch_todo.csv` (255 buildings, halves a and b) were added so a teammate could fetch half b. Their zip held 275 replies, which fully cover 19 half-b buildings. Those 19 were estimated from the cache with no request.
- The other 236 buildings were estimated offline (`estimate-without-search`): footprint and use from the building search, covered floor from the cached building parts (step 05's `covered_floor`), median guests, and kind = office (ASSUMPTION). 0 Catastro requests were sent.
- Choice: kWp and yearly kWh ranges are a factor (80th percentile of the log error with each studied building left out: ×/÷ 3.4 for kWp, 3.7 for kWh), because a ± in percent went below zero. The footprint rule is off several-fold for SA65 and Escola La Mar Bella.
- Choice: names are Catastro's tax address (Consulta_DNPRC `ldt`), or "Catastro <ref>" when it is not cached.

## Part C: beta page (13 Dec 2026, evening)
- New files: `UI/ai-beta.html`, `ai-beta.js` and `ai-beta.css`, plus `UI/data/ai_estimates.json` and `ai_learning_curve.png`. The only edit to an existing file is one header link in `UI/index.html`.
- Colours: `option-labels.js` holds option names only, no colours, so the page uses the site's gold (#d59c37) for A and dark green (#1b493b) for B. The studied buildings are pale grey squares (#d3d9d5) with a dark outline. Checked in OKLab with simulated colour blindness: every pair is at least 18 apart (gold/grey was 13 with the first grey, so it was changed).
- The map uses the same ArcGIS 4.33 script and the same Esri vector-tile ground as index.html, in 2D (MapView).
- Browser check: headless Chrome via Playwright, served with `py -m http.server`. No console errors, 400 buildings in the list, the A and B cards filled, and the index.html header link present. Zoom buttons moved to the top right, off the caption.
- Tests: `tests/test_surrogate.py` 6 passed. UI tests (`UI/tests/test_local_links.py`, `test_no_step_words.py`) 36 passed. The other files in `UI/tests` are smoke scripts, not pytest tests.


## Earlier report (13 Dec 2026, 5,000 variants)
1. **Rows:** `real_runs.csv` 702 (13 buildings; CEP9 and the 87 `*_legal_fee0` runs left out). `variants.csv` 5,000 (0 failed).
2. **Seconds per variant:** 0.24 mean (0.23 median, 0.37 max); step 04 0.09, step 07 0.06, step 08 0.06. 5,000 variants took about 20 minutes.
3. **Metrics** (real rows; MAE / share within 10%):

   | Target | GroupKFold (5 folds by building) | Leave one building out |
   |---|---|---|
   | self_use_share | 0.01 / 100% | 0.01 / 100% |
   | surplus_kwh | 1,371 / 87% | 1,601 / 87% |
   | shared_kwh | 4,950 / 57% | 4,500 / 66% |
   | grid_kwh | 5,640 / 45% | 5,430 / 43% |
   | npv_a (EUR) | 5,821 / 58% | 5,391 / 65% |
   | npv_b (EUR) | 16,323 / 46% | 15,614 / 51% |
   | payback_a (y) | 0.36 / 97% | 0.32 / 98% |
   | payback_b (y) | 1.31 / 71% | 1.34 / 69% |
   | recommended (A or B, argmax NPV) | 87% right | 86% right (always-B baseline 52%) |

   On all 5,702 rows (real + variants), GroupKFold: option 96% right; surplus 98% and payback B 90% within 10%. Before the relabelling (A/B/C labels from step 08) the option was 72% / 76% right on the real rows and 63% on all rows; see "Rerun: option = argmax NPV" below.
4. **P180 and Pere IV** (estimate from Catastro inputs + median guests vs the pipeline's main layout, base, open weekends, legal run):
   - P180: kWp 110.1 vs 97.2; self-use 1.00 vs 1.00; surplus 514 vs 137 kWh; NPV A EUR 92,128 vs 95,616; payback A 6.7 vs 6.2 y; option A vs A. The real run has no guests, so B has nothing to compare against (estimate NPV B 90,956, payback 6.8).
   - Escola Pere IV: kWp 99.0 vs 108.0; self-use 0.47 vs 0.43; surplus 66,567 vs 78,475 kWh; NPV A 22,760 vs 20,505; NPV B 59,573 vs 60,917; payback B 7.8 vs 7.9 y; option B vs B (was C before the relabelling). With `--find-guests` (real 100 m neighbours) it is also B.
5. **predict.py run time:** 1.3-1.6 s (Catastro footprint + uses + models); about 9 s with `--find-guests`.

Tests: `tests/test_surrogate.py` 1 passed. Existing tests (none import `surrogate`): 490 passed, 6 failed. The 6 failures are all `test_export_hourly.py::test_partners_demand_is_the_sum_of_the_default_partners`: they need `data/neighbours/*_legal/demand_hourly.csv`, which `.gitignore` (line 32) keeps out of git, so a fresh worktree lacks them. They are not caused by this branch.


## Setup (13 Dec 2026)
- The checkout named in the task (`OneDrive\Desktop\Rooftops_RePowered_OperableFutures2026_Team1`) does not exist. Used `C:\Users\breno\rooftops_repowered_v2` (same `origin`), worktree at `C:\Users\breno\Rooftops_surrogate` on branch `ai-surrogate` from `origin/main` (50f0bd56).
- Interpreter: `py` (Python 3.14, scikit-learn 1.9.1, pandas 3.1.1). No new venv. Run with `PYTHONUTF8=1` because `status.json` has non-ASCII names and Windows defaults to cp1252.

## Step 1: collect_runs.py
- 792 ROI folders on disk (the task said about 450). 702 rows written to `real_runs.csv` across 13 buildings.
- Skipped: CEP9 (3 folders, fixed split); `*_legal_fee0` (87 folders, a fee sensitivity run, not one of the three routes the task names). Simpler option: leave them out.
- Unreadable folders: none.
- Choices made:
  - Run identity comes from the folder name `<building>[__<wp>_<max|neat>[_south]][__closed]_<demand>_<route>`. Runs with no layout in the name use the building's `main_layout` from `run_all/status.json`.
  - `panels` and `azimuth_deg` come from the `data/pv/<building>_*yield.json` variant whose kWp matches the run's kWp (every run matched).
  - `usable_m2` and `floor_m2` are per building (from `status.json`), so the `_south` roof-part runs share the main roof's usable m2.
  - `self_use_share` = host self-consumed / generation (host alone). `surplus_kwh` = host surplus. `shared_kwh` = used by all buildings minus used by the host, from the run's own sharing summary (`fixed_share_summary.json` for legal / legal_hourly, `battery_agent_summary.json` without battery for wired). `grid_kwh` = generation minus used by all buildings.
  - Payback = simple payback (`simple_payback_y`), as in `status.json`.
  - Guests by kind = number of guest buildings per use type (office, shop, school, home). `guest_members` counts each dwelling in a home block. `guest_demand_kwh` = sum of the guests' yearly use from the sharing summary.
  - `npv_b` / `payback_b` are blank when the run had no guests (189 rows).
- Recommended option in real runs: B 364, A 338, C 0.

## Step 2: make_variants.py, 5-variant timing (13 Dec 2026)
- Command: `PYTHONUTF8=1 py -m surrogate.make_variants --max-variants 5 --seed 0 --timing`
- Each variant: the hourly PV of a real base run (legal route, base demand, open weekends) x a scale 0.5-2.0 (ASSUMPTION: linear, shading unchanged) -> step 04 `host_table.run` with a demand = on-disk hourly shape (a real host's `demand_hourly.csv`, same kind and weekend schedule) x floor m2 x step 05 kWh/m2 (`office_demand.KWH_PER_M2`, `use_demand.USES`) -> step 07 `fixed_shares.main` (legal route, `--rule host_first`) on 0-8 guests sampled from the base building's step 07 candidates -> step 08 `roi.main` (legal, with the base building's step 06 battery folder). Steps 07 and 08 keep their logic in `main()`, so they are called in-process with their own `sys.argv`; no existing file was edited.
- First attempt hung before any variant: the clock check read the wrong column, no demand shapes loaded and `draw()` looped forever. Fixed (and the loop removed) before timing.
- Seconds per variant: 0.26, 0.22, 0.25, 0.27, 0.20 (mean 0.24 s). Per step: write inputs 0.02, step 04 0.09, guests 0.01, step 07 0.07, step 08 0.06. Plus about 0.7 s once per run for imports and loading the pool. Nothing near 3 s, so `--max-variants` stays at 2000.
- Estimated total for 2000 variants: about 8 minutes (well inside `--max-hours 4`).
- Notes for the full run:
  - Guests are sampled from the base run's step 07 candidate folder that has `demand_hourly.csv` (the wired-route list, up to 5 candidates), so draws above 5 are capped (variant 0 drew 7 and got 5) and buildings with no candidates get 0 (variant 1, one_parc). Widening the pool (e.g. the legal lists that carry hourly demand) is a later choice.
  - Keeping the base building's step 06 battery result lets step 08 still pick option C (variant 1 did). Step 3 will train A vs B only, as the task says.
- Stopped here on request; the full variant run and steps 3-5 are not done yet.

## Step 2: full variant run (13 Dec 2026, second session)
- Changes asked for: guests 0-5 (was 0-8), drawn from every building's `shortlist.csv` pooled; option C kept as a label and counted.
- Pool: 449 distinct guests (home 216, shop 182, office 35, school 16), first copy of each `building_id` across all `data/neighbours/*/shortlist.csv`. The legal lists' `demand_hourly.csv` files are git-ignored (`.gitignore` line 32) and so absent from this worktree, so each guest's hourly use is rebuilt with step 07's own `candidates.demand_for` (yearly kWh x step 05 shape). Check: rebuilt vs the on-disk file for guest 2636211DF3823F differs by at most 0.00005 kWh an hour. Typical-week guests only; the closed-at-weekends guest schedule is not applied (ASSUMPTION). A pooled guest keeps the distance it had to its own host (ASSUMPTION; only the wired cable uses it, and the variants use the legal route).
- A first 5,000 run with the 42 guests that had hourly files was stopped at 1,200 variants and thrown away when the bigger pool was found.
- Command: `PYTHONUTF8=1 py -u -m surrogate.make_variants --max-variants 5000 --max-hours 4 --seed 0 --timing`
- Result: 5,000 variants, 0 failed, mean 0.24 s per variant (median 0.23, max 0.37), about 20 minutes in all.
- Guests per variant: 0: 850, 1: 840, 2: 826, 3: 800, 4: 831, 5: 853. Kind: office 1,704, sports 1,672, school 1,624. Weekend: closed 2,520, open 2,480.
- **Recommended option in the variants: A 2,527, C 1,624, B 849.** C comes from keeping the base building's step 06 battery result (its battery size and price) while the host demand and PV change; real runs never pick C. The classifier is trained on all three labels.
- Pipeline behaviour seen and kept as it is: with one fixed yearly share (`host_first`), a variant with a large roof and a single guest can have option B well below A, because the host gets a smaller fixed share than it would use alone (variant test: own use EUR 17.9k -> 13.2k a year, grid income 10.5k -> 1.0k).

## Step 3: train.py (13 Dec 2026)
- Features: kind, weekend, route, kWp, kWh/kWp, floor m2, demand/production ratio, guests by kind (office, shop, school, home, other), guests' yearly demand. Route was added to the brief's list: real runs cover three routes with the same building inputs, and the route is the user's own choice.
- Each numeric target is learnt on a size-free scale (kWh as a share of the yearly PV kWh, NPV per kWp) and turned back afterwards.
- Leave one building out also drops that building's variants from training (they carry its PV profile).
- matplotlib (optional in requirements.txt) is not installed in this Python, so the charts are drawn with Pillow (already used by the pipeline) instead of installing anything.
- Payback is capped at 25 years (the panel life step 08 uses). Uncapped, the variants' simple payback B ran to 26,000 years (478 variants above 25), giving a payback B MAE of 23.6 years on all rows; capped, 0.52.
- Model settings are hand-picked, not tuned (ASSUMPTION). About 3 minutes.

## Step 4: predict.py (13 Dec 2026)
- Footprint from step 01 `catastro.buildings_for_refcat`; floor area and uses from `run_all_properties.demand_floor` (the floor rules run_all uses for step 05); kind guessed from the Catastro uses unless `--kind`.
- Medians of the real buildings (ASSUMPTIONS, printed): usable/footprint 0.721, kWp per usable m2 0.0966, kWh/kWp 1,265 (LiDAR runs). Real footprints fetched once into `real_footprints.json`.
- `--find-guests` uses step 07 `candidates.from_catastro` (every candidate within 100 m counted) with its own copy of the Catastro cache (`data/surrogate/catastro_cache.json`, not committed), so step 07's tracked cache is not changed.
- +/- range: 80th percentile of the GroupKFold error on each model's scale.

## Step 5: README and test (13 Dec 2026)
- `Pipeline/surrogate/README.md` for teammates; `Pipeline/tests/test_surrogate.py` builds 20 variants from Escola Pere IV, trains in a temp folder and checks predict returns every target (offline, about 13 s).
- Not committed: `_make_variants.log`, `_train.log` (console logs) and the Catastro cache copy.

## Rerun: option = argmax NPV, steps 3-5 only (13 Dec 2026)
- Asked for: (1) the recommended option relabelled as argmax(NPV A, NPV B) for every row, C dropped; (2) NPV A, NPV B and shared kWh trained as ratios (NPV per kWp; shared and surplus kWh as a share of the yearly kWh) and multiplied back in predict.py.
- (2) was already how step 3 worked (`train.TARGETS`: surplus, shared and grid kWh per yearly kWh, NPV A and B per kWp; `predict.estimate` multiplies back with `from_scale`). No change was needed, and the numeric models are byte-for-byte the same (only `recommended.joblib` changed).
- (1) `train.option_label`: B if NPV B > NPV A, else A (no guests means A; a tie means A). On the 702 real runs this equals the pipeline's own recommendation in every row (A 338, B 364). In the variants only the 1,624 C rows change: 1,180 become A, 444 become B (A 3,707, B 1,293). `predict` now says A outright when there are no guests.
- No new variants. Training took about 3 minutes.

| Option accuracy | Before (A/B/C) | After (argmax NPV, A/B) |
|---|---|---|
| GroupKFold, all 5,702 rows | 63.2% | 95.7% |
| GroupKFold, real rows | 72.4% | 86.6% |
| Leave one building out, real rows | 75.9% | 86.5% |

| Leave one building out, by building | Before | After |
|---|---|---|
| a160 | 79.8% | 75.0% |
| atrium_22 | 94.4% | 94.4% |
| cem_bogatell | 44.0% | 79.8% |
| cem_marbella | 100% | 100% |
| esc_bogatell | 71.4% | 71.4% |
| esc_marbella | 41.7% | 75.0% |
| esc_pereiv | 92.9% | 100% |
| incubadora_165 | 71.4% | 76.2% |
| mediatic, one_parc, sa65, smart22 | 100% | 100% |
| p180 | 57.1% | 92.9% |

- The numeric targets are unchanged (same MAE and within-10% values in both blocks, checked against the previous `metrics.json`).
- The inputs that matter most for the option are now the guests' total demand (0.27), the demand ratio (0.23) and kWp (0.10). Before, they were kWp, the demand ratio and kWh/kWp.
- Predict check: P180 A (pipeline A); Escola Pere IV B (pipeline B; it was C before). Run time 1.3-1.6 s, or 8.7 s with `--find-guests`.
- Tests: `test_surrogate.py` 1 passed; existing tests 490 passed, 6 failed (the same git-ignored `demand_hourly.csv` files as before).
