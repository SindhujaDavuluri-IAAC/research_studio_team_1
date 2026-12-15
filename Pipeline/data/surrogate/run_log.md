# AI surrogate run log

## Learning curve remade (15 Dec 2026)

- `py -m surrogate.learning_curve` on the 1,494 real runs of 24 buildings with 0 to 26,500 variants (31 min). The 26,500 end points match `metrics.json` exactly (NPV A 67.8, NPV B 53.5, payback B 81.7, option 93.0). The script used to reuse any score already in `learning_curve.csv`; it now reuses one only if it was made from the same real runs and buildings.

## Merge main + PR (14 Dec 2026)

- **Merge:** `git merge --no-edit origin/main` (main at its PR #40 merge, 32 commits) into `ai-more-buildings-14dec`: no conflicts. Main changed 18 files (UI code, logs, tests, `.gitignore`), none of which the branch had changed.
- **Left off the website:** `off_pamplona86` and `off_tanger43` (4 panels each, rejected for training): their entries in `UI/data/buildings.json` and `UI/data/candidate_offices.json`, and their 12 `UI/data/` files (owner, case, 8 coefficient files; they had no `UI/data/hourly/` files). Their `Pipeline/data/` outputs and `excluded_buildings.json` entries stay, as the record of why they were rejected.
  - They don't come back as AI pins: neither plot (2533306DF3823D, 2337306DF3823G) is in `ai_estimates.json` or `ai_estimates_bcn.json`, so the AI page needs no list of its own. They simply no longer show as grey studied squares.
  - Choice: the two shared files were staged from their committed versions minus these entries, so the runner's uncommitted label edits in the working copies stay out of the commit (as before).
- **Removed:** `variants_rejected_14dec.csv` (in git history).
- **`hybrid.py`:** first line now says it is an experiment that failed its check on 14 Dec and isn't used.
- **Large files:** the branch adds no committed file over 20 MB. The two over 20 MB in the tree (`energy_clean23-25_daria.csv`, 40 MB; `barcelona_buildings.gml.zip`, 50 MB) have been on main since 3 Dec.
- **Tests:** `test_surrogate.py` 13 passed; `UI/tests` 58 passed (50 + main's new ones); `research_smoke.py` passed.
- **Headless browser:** the 4 new buildings open on `index.html` labelled "Screening only, not a worked example", no console errors; Pamplona and Tànger no longer listed. `ai-beta.html`: footer "1,494 runs of 24 studied buildings and 26,500 simulated variants", accuracy panel 100 / 87 / 68 / 53 / 82 / 93, Poblenou A 176 / B 212 and all-Barcelona views load, no console errors. `research.html` loads, no errors.
- **Numbers checked for the PR:** `metrics.json` (after, 24 buildings) and the metrics file from before chunk 5 (20 buildings) match the prompt's table. The prompt's hybrid figures (35% / 48%) are the version with the weekend schedule added; the lookup specified in chunk B got 24% / 41%. The PR gives both.

## Hybrid model: AI energy, roi.py money (14 Dec 2026)

Chunk B. **Stopped at step 2: the formula check failed**, as the prompt says to. No model, estimate file or page changed; `predict.py` is untouched.

**What was built:** `surrogate/hybrid.py`. It turns yearly flows into NPV A, NPV B and payback with roi.py's own `build_option` (25-year cash flows, degradation, escalation, upkeep, inverter replacement, discount rate), `grid_income` and `connection_terms`, and the values in `costs.csv`. roi.py prices every hour, so each yearly kWh gets an effective price: the pipeline's year-1 EUR divided by the yearly kWh, per run (ASSUMPTION). Five rates: A own use, A grid, B host own use, B guest sales, B grid. In option B the host's own use is yearly − shared − grid, because on the fixed-share routes the host only gets its share each hour.

**Step 2 check:** the pipeline's own flows for all 1,494 real runs of the 24 buildings (1,247 with an option B), with its own cable length and member count. Rates are medians looked up by kind × demand case × route × grid rule (roi.py's simplified-compensation limit: under it capped compensation, over it the market price), falling back to coarser groups under 6 runs (ASSUMPTION).

| Rates used | NPV A within 5% or €1,000 | NPV B within 5% or €1,000 |
|---|---|---|
| Group medians, as the prompt specifies | **24.4%** | **41.1%** |
| Same groups + weekend schedule | 34.9% | 47.6% |
| Each building's own medians (upper bound, not available for a new roof) | 67.1% | 74.7% |
| Each run's own rates (formula check) | 99.8% | 99.8% |

Needed: 95%. Where it misses:
- **The formula is right.** With each run's own rates it matches 99.8% of runs; the misses are the 3 old Mar Bella runs made with older costs (panels €1,061/kWp, compensation €0.06/kWh).
- **The rates vary too much between runs.** p10–p90 spread as a share of the median: A own use 18%, B own use 15%, B guest sales 49%, A grid 74%, B grid 123%. They depend on how each building's hourly demand lines up with the sun and the hourly prices, which a yearly lookup can't see.
- **NPV magnifies the error.** NPV is a small difference between large sums (A160: €649,000 of 25-year income, NPV €118,000), so a 4% error in the own-use price becomes about 20% in NPV. Median NPV error: A 12.4%, B 7.3%.
- **Worst cases:** over 100 kWp (market price for exports), NPV A is within 5% in only 15% of runs (compensation: 37%). Wired NPV B: 20% (legal 64%, legal hourly 42%).

**So:** steps 3–6 were not run, the hybrid isn't used for any target, and `models/meta.json` is unchanged. `hybrid_check.csv` has the per-run comparison. To pass, the rates would have to come from something that sees the hourly match (for example learned per building like the flows, or computed from the kind's hourly demand shape against the roof's PV profile and the prices), which is a separate piece of work.

## Roof-size models on 24 buildings (14 Dec 2026)

Chunk A: the three roof sub-models (`surrogate/roof_shape.py`) rescored on the 24 training buildings (the 20 + Ramon Turró 133, Ciutat de Granada 47, Roc Boronat 99, Avinguda Litoral 49; off_pamplona86 and off_tanger43 stay excluded). About 20 min in all, most of it the Barcelona refresh.

**Scores:** mean absolute % error of each ratio, each building left out in turn (the same measure `roof_models.json` has always stored).

| Sub-model | Median rule (24) | Current, from 20 buildings (on 24) | Best new, from 24 | Kept |
|---|---|---|---|---|
| Usable m² / footprint m² | 71.6 | 64.49 (gradient boosting) | 64.53 (ridge) | current (20 buildings): the new one is not lower |
| kWp / usable m² | 34.9 | 32.98 (gradient boosting) | 32.84 (gradient boosting) | **new (24 buildings)** |
| kWh / kWp (LiDAR roofs) | 5.7 | 5.7 (median rule) | 5.7 (median; gradient boosting 7.1, ridge 6.3) | median rule, as before |

- How "current on 24" is scored (choice): its own leave-one-out error on the 20 buildings, plus the frozen 20-building model on the 4 new ones, which it never saw. Refitting it on 24 would just be the new model.
- The current models did badly on the new buildings' usable area (122% error on the 4), but a 24-building model doesn't do better overall, so it stays.
- The kWp model's gain is small (0.14 points). It was kept because the rule only asks for a lower error.
- `roof_models.json` now records per sub-model which buildings it was trained on and the 24-building check.
- The size ranges (kWp and yearly kWh factors) and the kWh/kWp median already used all 24 buildings since chunk 5, because `predict.py` computes them live from the studied buildings.

**Refresh** (offline, 0 Catastro requests, 0 failures), model version 3ed220ba:
- Poblenou: 388 roofs, A 176 / B 212 (before A 184 / B 204). 10 roofs changed option (9 A to B). kWp changed on 387 roofs; median change +1.4 kWp (+2.6%), median size of the change 5.5 kWp. 111 s.
- Barcelona: 3,949 roofs, A 1,716 / B 2,233 (before A 1,749 / B 2,200). 91 roofs changed option (62 A to B). Median change −0.1 kWp (−0.2%), median size of the change 3.9 kWp. 837 s (0.21 s per roof).
- The accuracy panel is unchanged: it shows the energy and money models' scores, which this chunk doesn't touch.
- Headless check of `ai-beta.html`, Poblenou and all-Barcelona views: no console errors. `test_surrogate.py`: 13 passed.

## 4 pre-checked buildings (14 Dec 2026)

Four roofs that passed the roof pre-check, run one per chunk. No variants and no retraining until chunk 5.

### Report: chunks 1-5 (14 Dec 2026, evening)

1. **Buildings and minutes** (full pipeline, all 4 layouts, 72 runs each, LiDAR roofs):

| Chunk | Id | Kind | kWp full run (pre-check) | Minutes |
|---|---|---|---|---|
| 1 | ind_ramonturro133 | industrial, run as an office | 123.12 (141.48) | 29.1 |
| 2 | off_ciutatdegranada47 | office | 71.28 (108.0) | 26.7 |
| 3 | ind_rocboronat99 | industrial, run as an office | 45.36 (88.56) | 21.2 |
| 4 | ind_litoral49 | industrial, run as an office | 248.4 (265.68) | 21.0 |

   The full run reports its main layout (540 W neat blocks); the pre-check reported the best 540 W layout (fill the roof). Usable roof area is the same in both. All 4 are over 20 kWp and kept. None failed.

2. **Data:** `real_runs.csv` 1,566 rows (+288, 72 per building; 1,494 used in training, because the two 4-panel offices stay excluded). 1,500 new variants (`make_variants --start 25000 --max-variants 1500 --seed 4 --bases` the 4 new buildings), numbered 25,000-26,499, 0 failed: Litoral 396, Roc Boronat 386, Granada 363, Ramon Turró 355. 26,500 variants in all. `features.py` rerun on both files.

3. **Before / after** (% within 10%, each building left out in turn; final settings: all variants, base inputs):

| | Self-use | Surplus | NPV A | NPV B | Payback B | Option right |
|---|---|---|---|---|---|---|
| Before: current models, old 20 buildings | 99.5 | 88.1 | 67.3 | 52.1 | 78.7 | 90.0 |
| After: old 20 buildings | 99.8 | 88.9 | 64.7 | 50.9 | 78.4 | 92.6 |
| After: all 24 | 99.8 | 87.2 | 67.8 | 53.5 | 81.7 | 93.0 |
| Current models on the 4 new buildings (never seen) | 100 | 81.9 | 81.3 | 64.8 | 94.8 | 93.1 |
| After: the 4 new buildings, each left out | 100 | 79.9 | 80.9 | 63.0 | 93.7 | 94.8 |

   - **Kept: the new models.** Option accuracy on the old 20 rises 2.6 points; the largest drop is NPV A, -2.6 points (NPV B -1.2, payback B -0.3), all inside the 3-point limit.
   - Option right per new building, left out: Ramon Turró 88.9%, Granada 97.2%, Roc Boronat 93.1%, Litoral 100%.
   - Final training `py -m surrogate.train --no-extra` (187 s) and quantile models `py -m surrogate.quantiles` (208 s). Calibrated 10-90 coverage: NPV A 79.7%, NPV B 79.6%, payback B 79.8%.
   - Roof sub-models (`roof_shape.py`) were not retrained; `predict` keeps the 20-building ones.

4. **Beta estimates refreshed** offline (0 Catastro requests, 0 failures), model version d5d1d1f9: Poblenou 388 roofs, A 184 / B 204 (before: 392, A 185 / B 207); Barcelona 3,949 roofs, A 1,749 / B 2,200 (before: 3,953, A 1,739 / B 2,214). The 4 new buildings left the AI map (they are studied buildings now). The page footer reads "1,494 runs of 24 studied buildings and 26,500 simulated variants"; the "How accurate is it?" panel shows the new numbers; headless check: no console errors.

5. Tests: `test_surrogate.py` 13 passed.


**Chunk 1: Carrer de Ramon Turró 133 (plot 3033518DF3833C), id `ind_ramonturro133`**
- Catastro INSPIRE use industrial. It runs as an office on its covered floor area: `"floor": "covered"`, 4,138 m² = footprint x floors from the INSPIRE building parts (ASSUMPTION, as for the other industrial picks).
- Added to `surrogate/extra_properties.json`, and to `UI/data/candidate_offices.json` (the runner needs its name, address and pin), then run with `py run_all_properties.py --config surrogate/extra_properties.json --only ind_ramonturro133 --all-layouts` (through `surrogate.run_extra`, 40 min limit).
- Result: done in 29.1 min, LiDAR roof, all 4 layouts fit, 72 runs (4 layouts x low/base/high x typical/closed at weekends x 3 sharing routes).
- kWp: 123.12 in the full run (main layout 540 W neat, 228 panels, 146,124 kWh a year, 1,187 kWh/kWp) against 141.48 in the pre-check (the best 540 W layout, fill the roof, 262 panels). Usable roof 907 m² in both. Over 20 kWp, so it is kept as a training building.
- Committed: the same kinds of files as Pamplona 86 (host summaries and hourly files, neighbour shortlists and legal lists, PV hourly files and yield, ROI and sharing summaries, the website's owner, case and coefficient files), for all 4 layouts: 264 files, none over 20 MB. Shared files: only its new entries in `status.json`, `extra_runs.json`, `buildings.json`, `candidate_offices.json`, `offices_demand_inputs.csv` and `offices_demand_cases.csv`.
- The runner again switched the "Worked example" labels of 8 studied buildings in `buildings.json` and 6 in `candidate_offices.json`; those changes were left out, so the labels are unchanged.
- Not committed: charts, cashflows, the Catastro cache, the hourly demand dataset (over 20 MB) and its provenance file, the step 01 map and the roof files.

**Chunk 2: Carrer de Ciutat de Granada 47 (plot 2934608DF3823D), id `off_ciutatdegranada47`**
- Catastro use office (Consulta_DNPRC office floor 4,638 m²). Added to `surrogate/extra_properties.json` and `UI/data/candidate_offices.json`, run through `surrogate.run_extra`.
- First attempt paused by hand at 16:11 (36 of 72 results) and stopped at 16:53, because the runner's limit counts clock time and the pause had used it up. Its partial files were overwritten by a clean rerun.
- Choice: the rerun (and chunks 3-4) used a 60-minute limit instead of 40, because the paused run was pacing to about 40-45 min and would likely have been cut off. In the end every run took under 27 min.
- Result: done in 26.7 min, LiDAR roof, all 4 layouts fit, 72 runs.
- kWp: 71.28 in the full run (main layout 540 W neat, 132 panels, 90,204 kWh a year) against 108.0 in the pre-check (540 W fill the roof, 200 panels). Usable roof 735 m² in both. Over 20 kWp: kept.
- Committed: the same kinds of files as chunk 1, and only its new entries in the shared files. "Worked example" labels unchanged.

**Chunk 3: Carrer de Roc Boronat 99 (plot 2739616DF3823H), id `ind_rocboronat99`**
- Catastro INSPIRE use industrial, run as an office on its covered floor area, 2,956 m² (ASSUMPTION).
- Result: done in 21.2 min, LiDAR roof, all 4 layouts fit, 72 runs.
- kWp: 45.36 in the full run (540 W neat, 84 panels, 55,070 kWh a year) against 88.56 in the pre-check (540 W fill the roof, 164 panels). Usable roof 556 m² in both. Over 20 kWp: kept.
- Committed as chunk 1; "Worked example" labels unchanged.

**Chunk 4: Avinguda Litoral 49 (plot 3529801DF3832H), id `ind_litoral49`**
- Catastro INSPIRE use industrial, run as an office on its covered floor area, 1,844 m² (one floor; ASSUMPTION).
- Result: done in 21.0 min, LiDAR roof, all 4 layouts fit, 72 runs.
- kWp: 248.4 in the full run (540 W neat, 460 panels, 337,224 kWh a year, against 178,868 kWh of base demand, so 239,486 kWh is spare) against 265.68 in the pre-check (540 W fill the roof, 492 panels). Usable roof 1,719 m² in both. Over 20 kWp: kept.
- Committed as chunk 1; "Worked example" labels unchanged.


**Chunk 5: variants, retrain and score**
- The prompt for chunk 5 was only a one-line description ("makes variants, retrains and scores"), so it follows the group 1 steps and keep rule: collect, variants from the new buildings only, retrain, before/after leave one building out, keep the new models only if NPV B or option accuracy improves and no target drops more than 3 points on the old 20, and if kept refresh both beta files offline. Results in the report above.
- Choice: 1,500 variants, as for group 1.
- The models were committed first, then both estimate files rewritten, so their `model_version` is the commit that holds the new models.
- Not committed: `real_footprints.json` (a cache), the runner's edits to `status.json`, `buildings.json` and `candidate_offices.json` beyond the 4 buildings' entries, the hourly demand datasets, the Catastro cache and the console logs.

## Restore + roof pre-check (14 Dec 2026)

No full pipeline run, no new training building.

**Fix 1: training data back to the kept models' state**
- `variants.csv` holds exactly variants 0-24,999 again (written through a temp file). The 1,500 variants built on `off_pamplona86` and `off_tanger43` (25,000-26,499) are in `variants_rejected_14dec.csv`. Neither file is git-ignored, so both are committed (the prompt's rule: commit them unless ignored).
- `surrogate/excluded_buildings.json` lists the two offices ("4 panels (2.16 kWp); retrain rejected 14 Dec"), read by `surrogate/excluded.py`. Their real runs stay in `real_runs.csv` and on the website. `train.load` drops them (real runs and any variant built on them), so `train.py` and `quantiles.py` skip them; `roof_shape.real_buildings` and the kWp / kWh range rule (`predict.real_ratios`, used by the Poblenou and city writers) skip them too. `train.py --include-excluded` puts them back.
- Choice: `train.py` also got `--out DIR` (metrics, charts and models written there, inputs still read from data/surrogate), so the check could train into a temp folder without touching `models/`.
- **Check** (retrain with the final settings: 25,000 variants, no extra or shape inputs; leave one building out, 20 buildings, 1,206 real runs; 281 s):

| % within 10% | Current metrics.json | Retrained | Difference |
|---|---|---|---|
| Self-use | 99.5 | 99.5 | 0 |
| Surplus | 88.1 | 88.1 | 0 |
| NPV A | 67.3 | 67.3 | 0 |
| NPV B | 52.1 | 52.1 | 0 |
| Payback B | 78.7 | 78.7 | 0 |
| Option right | 90.0 | 90.0 | 0 |

  All within 0.5 points (identical), so the restore is right. `models/` and `metrics.json` weren't touched, and the beta estimate files weren't rewritten.
- kWp range for roof 2037101DF3823E (estimate 600.6 kWp): 192.5-1,874.2 kWp, the same as published (it would have been 147-2,450 kWp with the two offices in). `real_footprints.json` gained the two offices' footprints during group 1; it is a cache, left uncommitted.
- Test: `test_training_rows_skip_excluded_buildings`.

**Fix 2: roof pre-check** (`py -m surrogate.precheck_roof <refcat> ...` -> `precheck.csv`)
- It calls `run_all_properties.run_building` itself, so steps 01-03 are the full run's own code and settings (Catastro roofs, step 02 `read_roof` at 540 W with the roof treated as empty, step 03 `shade_yield` East-West neat and fill at 420 and 540 W, `combine_roofs`). Inside a `with` block it stops where step 05 would start, skips the step 09 website export and the website's pending marks. Catastro outlines come from the local bulk index (live only if a plot is missing; none was).
- Reported kWp and panels: the best 540 W layout (neat or fill). Outputs go to `data/roof/pre_<refcat>*` and `data/pv/pre_<refcat>_blocks*`, run data that isn't committed. 5-70 s a plot.
- PASS needs kWp >= 20 and usable/footprint >= 0.15 (both ASSUMPTIONS, set so the 4-panel roofs fail). They are strict: 3 of the 20 studied roofs would fail too (esc_acacies 14.0 kWp, sa65 18.4 kWp, esc_marbella usable/footprint 0.149).
- The 4 group-1 plots, all FAIL as required:

| Plot | Address | Footprint m2 | Usable m2 | Panels | kWp | Result |
|---|---|---|---|---|---|---|
| 3342303DF3834C | Lope de Vega 125 | 745.8 | none | 0 | 0 | FAIL: no usable roof found |
| 2636203DF3823F | Badajoz 121 | 2,312.6 | none | 0 | 0 | FAIL: no usable roof found |
| 2533306DF3823D | Pamplona 86 | 865.5 | 80.8 (0.093) | 4 | 2.16 | FAIL: kWp and usable share too low |
| 2337306DF3823G | Tanger 43 | 1,816.2 | 22.8 (0.013) | 4 | 2.16 | FAIL: kWp and usable share too low |

- `pick_next --n 6 --precheck`: candidates in ranking order with the same mix (at least 2 offices, at least 1 sports or industrial), only PASS kept. 33 roofs checked, 27 FAIL (19 with no usable roof, 8 too small), all listed with reasons in `next_picks.json` under `precheck.fails`. Distance is to the el Poblenou barri centroid.

| Plot | Address | Kind | Pre-check kWp | Footprint m2 | Distance to Poblenou | Uncertainty |
|---|---|---|---|---|---|---|
| 3529801DF3832H | Avinguda Litoral 49 | industrial | 265.7 | 1,844 | 771 m | 0.82 |
| 3135313DF3833E | Passatge de Masoliver 24 | industrial | 20.5 | 714 | 324 m | 0.76 |
| 2739616DF3823H | Carrer de Roc Boronat 99 | industrial | 88.6 | 770 | 622 m | 0.66 |
| 3033518DF3833C | Carrer de Ramon Turro 133 | industrial | 141.5 | 1,078 | 481 m | 0.59 |
| 2934608DF3823D | Carrer de Ciutat de Granada 47 (+1) | office | 108.0 | 4,362 | 455 m | 0.26 |
| 2332111DF3823A | Carrer d'Almogavers 86 (+1) | office | 116.6 | 1,086 | 1,235 m | 0.25 |

- Notes: Ciutat de Granada 47 is the third group-1 substitute stopped on request earlier; it passes. Masoliver 24 passes only just (20.52 kWp, the same size as esc_marbella). The industrial roofs would run as offices on their covered floor (ASSUMPTION, as before). None of the 6 was run.

**Tests:** `test_surrogate.py` 13 passed.

## Report: group 1 of the 6 more training buildings (14 Dec 2026)

Stopped at two buildings on request ("do only two buildings for now"). Group 2 hasn't been run.

**Buildings and minutes** (full pipeline, all layouts):

| Id | Plot | Kind | Result | Minutes |
|---|---|---|---|---|
| off_lopedevega125 | 3342303DF3834C | office | failed: no usable roof (LiDAR reads the whole 725 m² roof as one raised obstacle, no flat surface) | 0.1 |
| off_badajoz121 | 2636203DF3823F | office | failed: no usable roof (the whole 2,313 m² roof is one obstacle) | 0.2 |
| off_pamplona86 | 2533306DF3823D | office | done: 36 runs, 4 panels (2.16 kWp) on 81 m² usable | 12.8 |
| off_tanger43 | 2337306DF3823G | office | done: 36 runs, 4 panels (2.16 kWp) on 23 m² usable | 12.9 |
| off_ciutatdegranada47 | 2934608DF3823D | office | stopped by hand after it started (only two buildings wanted); its files are left out | - |

- Substitutes: after the two failures, the next most uncertain offices inside the LiDAR tiles were tried in order. Tànger 43 (uncertainty 0.274, 1,050 m from the el Poblenou centroid) was first; Ciutat de Granada 47 was next.
- The failed and stopped buildings were taken back out of `extra_properties.json`, `candidate_offices.json` and `status.json`. They stay on the AI map. Only Pamplona 86 and Tànger 43 were added to the shared files, and the other buildings' "Worked example" labels are unchanged.
- Committed: their outputs that `collect_runs.py` reads, their website files, and only their new rows in `offices_demand_inputs.csv` and `offices_demand_cases.csv`. Not committed: `offices_hourly_demand_scenarios.csv` (28 MB, over 20 MB) and its provenance, charts, cashflows, the Catastro cache, and the closed-weekend schedule files.
- Why their AI estimates were so uncertain: both roofs fit only 4 panels. The AI, sizing the roof from the footprint, expected far more.

**Data:** `real_runs.csv` 1,278 rows (+36 per building). 1,500 new variants (seed 3, numbered 25,000-26,499), drawn only from the two new offices (new `--bases` option in `make_variants.py`), 0 failed. 26,500 variants in all.

**Before / after** (% within 10%, each building left out in turn; final settings: all variants, base inputs):

| | Self-use | Surplus | NPV A | NPV B | Payback B | Option right |
|---|---|---|---|---|---|---|
| Before: current models, old 20 buildings | 99.5 | 88.1 | 67.3 | 52.1 | 78.7 | 90.0 |
| After: old 20 buildings | 99.8 | 88.1 | 59.9 | 43.5 | 74.1 | 90.6 |
| After: all 22 | 99.8 | 87.7 | 60.7 | 43.0 | 73.2 | 91.2 |
| Current models on the 2 new offices (never seen) | 100 | 81.9 | 75.0 | 0 | 75.0 | 100 |
| After: the 2 new offices, each left out | 100 | 81.9 | 75.0 | 0 | 0 | 100 |

- **Kept: the current models.** Option accuracy improves (+0.7), but on the old 20 NPV A drops 7.5 points, NPV B 8.6 and payback B 4.6, all more than the 3-point limit.
- Likely reason: the 1,500 new variants are all scaled copies of two 2.16 kWp roofs (about 1-4 kWp), so the per-kWp NPV models learn from many tiny systems whose money barely moves.
- On the 2 new offices, NPV B is never within 10%, for the old and new models alike. With 2 kWp shared, NPV B is a few hundred euros, so small absolute errors are large in %.
- Models, quantile ranges, both beta estimate files and the accuracy panel are unchanged.
- **Caution for the next retrain:** `variants.csv` now holds the 1,500 tiny-roof variants. Running `train` on all variants reproduces the "after" numbers above, not the kept models. The kept models used variants 0-24,999 and the 1,206 runs of the old 20 buildings.
- `roof_shape.py` was rerun with the 22 buildings: the usable-area model's error rose to 277-333% because of these two roofs. The previous roof sub-models (20 buildings) were restored and are still the ones `predict` uses. `roof_shapes.csv` now also lists the 2 offices.
- The 2 offices left the AI map: they are studied buildings now (grey squares). Poblenou 392 roofs (A 185 / B 207), Barcelona 3,953 (A 1,739 / B 2,214). Every other entry is unchanged.
- Re-running the writers would also widen every roof's kWp and yearly-kWh range, because the range rule reads all real buildings and these two roofs fit far less than their footprint suggests (one example: 193-1,874 kWp becomes 147-2,450 kWp). The published ranges were kept as they were, since the models weren't changed. The wider ranges will come with the next accepted retrain.
- Tests: `test_surrogate.py` 12 passed.

## 6 more training buildings: picks and groups (14 Dec 2026)

- Branch `ai-more-buildings-14dec`, from `origin/main` (PR #34 was merged at 11:26).
- Picks: from the Part 1 uncertainty ranking (`pick_next.py`, rerun on the current estimates), 4 offices and 2 industrial buildings.
  - Kept: industrial 3147501DF3834G and 3848611DF3834H, offices 2636203DF3823F and 3147505DF3834G.
  - Dropped: industrial 2732501DF3823D (Carrer d'Alaba 64) and 3334512DF3833C (Passatge de Bori 10). In their place, the next 2 most uncertain eligible offices inside the LiDAR tiles: 2533306DF3823D (Carrer de Pamplona 86, uncertainty 0.597) and 3342303DF3834C (Carrer de Lope de Vega 125, 0.428).
- Groups by distance to the centroid of the barri "el Poblenou" (Open Data BCN boundaries in `data/surrogate/atom/`, EPSG:25831 centroid 433327, 4583468): group 1 = the 3 closest, group 2 = the other 3. The list is also in `data/surrogate/more_buildings_picks.json`.

| Group | Id | Plot | Kind | Address | Footprint | Uncertainty | Distance |
|---|---|---|---|---|---|---|---|
| 1 | off_lopedevega125 | 3342303DF3834C | office | Carrer de Lope de Vega 125 | 746 m² | 0.428 | 658 m |
| 1 | off_badajoz121 | 2636203DF3823F | office | Carrer de Badajoz 121 | 2,313 m² | 1.008 | 800 m |
| 1 | off_pamplona86 | 2533306DF3823D | office | Carrer de Pamplona 86 | 866 m² | 0.597 | 963 m |
| 2 | off_bolivia197 | 3147505DF3834G | office | Carrer de Bolívia 197 | 1,172 m² | 0.977 | 1,140 m |
| 2 | ind_espronceda190 | 3147501DF3834G | industrial | Carrer d'Espronceda 190 | 1,926 m² | 1.05 | 1,172 m |
| 2 | ind_treball95 | 3848611DF3834H | industrial | Carrer del Treball 95 | 981 m² | 1.13 | 1,316 m |

- ASSUMPTION: the 2 industrial buildings run as offices on their covered floor area (`"floor": "covered"`), the same office shape the AI uses for industrial roofs.
- Offices run with step 05's office rule: Consulta_DNPRC OFICINA floor area, which is small on these plots (133-451 m² for 3 of the 4). Their demand rows go to `Pipeline/examples/offices_demand_inputs.csv`, the offices' version of `hosts_demand_inputs.csv`.
- Group 1 is therefore 3 offices; both industrial buildings are in group 2.

## Report: street addresses on the AI beta (14 Dec 2026)

1. **Address source:** Catastro's INSPIRE Addresses bulk download, found on the INSPIRE download page next to Buildings and Parcels.
   - Top feed: `https://www.catastro.hacienda.gob.es/INSPIRE/Addresses/ES.SDGC.AD.atom.xml`, then province 08, then 08900-BARCELONA.
   - Zip: `https://www.catastro.hacienda.gob.es/INSPIRE/Addresses/08/08900-BARCELONA/A.ES.SDGC.AD.08900.zip`, 3.7 MB (130 MB of GML unzipped), feed date 21 Aug 2026, downloaded 14 Dec 2026 into `data/surrogate/atom/` (git-ignored).
   - It holds 90,233 addresses on 76,293 plots, of which 7,494 plots have more than one address. Parsing takes 2 s. None of the fallbacks were needed.
2. **Coverage:** Poblenou 393 of 394 roofs have an address (99.7%); Barcelona 3,949 of 3,955 (99.8%). The 6 without one keep "Catastro <ref>": 31458C6DF3834E, 1995727DF3819F, 6425701DF2862E, and three rural-cadastre plots (08900A…), which have no street address.
   - Choices (ASSUMPTION):
     - The connector ("de", "d'", "del", "dels", "de la", "de l'") is added after Carrer and Passatge only. Avenues and squares keep the bare name ("Avinguda Diagonal").
     - The 9 Catastro names that put the article last ("RD PORT, DEL") are turned round ("Ronda del Port").
     - Catastro's names carry no accents ("Carrer d'Alaba", "Carrer de Bolivia"). The search box ignores accents, so typing "bolívia" still finds them.
     - "Carrer de Treball" should be "Carrer del Treball". Catastro's name has no article, so this rule can't know.
     - Lettered or numbered streets (Zona Franca) take no connector: "Carrer E Zona Franca".
3. **Roof size:** `footprint_m2` was the right field.
   - For each of the top 50, the plot holds a single Catastro building, and its outline equals the union of its building parts (checked against the plot area and the official area `value`, which differ widely).
   - So no entry was re-estimated. Catastro itself draws one building outline over whole sites: port terminals, Zona Franca, the Fira, Montjuïc.
   - 34 roofs over 30,000 m² (ASSUMPTION) are now flagged `check_size`, with "Very large site: estimate may cover several buildings" on the card (0 in Poblenou).
   - Top 10 by size (the same before and after, since nothing was changed):

| # | Address | Plot | District | Footprint m² |
|---|---|---|---|---|
| 1 | Ronda del Port 424, 08039 (+10) | 8465401DF2786E | Sants-Montjuïc | 531,770 |
| 2 | Moll Adossat 1, 08039 | 1185901DF3718E | (none) | 432,735 |
| 3 | Ronda del Port 89, 08039 (+4) | 0591301DF3709B | Sants-Montjuïc | 350,326 |
| 4 | Avinguda Moll de l'Energia 1, 08040 (+1) | 9365508DF2796E | Sants-Montjuïc | 338,672 |
| 5 | Carrer E Zona Franca 41, 08040 (+1) | 6666101DF2766F | Sants-Montjuïc | 287,733 |
| 6 | Carrer A Zona Franca 61, 08040 | 7870716DF2777B | Sants-Montjuïc | 263,203 |
| 7 | Moll Pescadors 1, 08039 (+6) | 2204301DF3820C | Ciutat Vella | 163,549 |
| 8 | Avinguda Numero 3 1, 08040 | 7870744DF2777B | Sants-Montjuïc | 146,835 |
| 9 | Ronda del Port 599, 08039 (+2) | 8465419DF2786E | Sants-Montjuïc | 141,646 |
| 10 | Moll Espanya 2U, 08039 | 1813202DF3811D | Ciutat Vella | 139,838 |

4. **Page:** the list and card title show the address ("Carrer de Pallars 78, 08018 · 5,816 m² · B"). The card shows the plot reference in small grey text, and the list adds the district when "All districts" is shown. A search box above the list filters by address or reference: "Pallars" gives 23 Poblenou roofs.
   - Headless Chrome check: no console errors (not even the ICGC aerial layer, which this page doesn't load).
   - Tests: `test_surrogate.py` 12 passed (new: two addresses on one plot give one label with "(+1)").

## Report: per-building ranges and the next buildings to study (14 Dec 2026)

Only Part 1 of the "improve the AI in about 3 hours" prompt was run; the user stopped it there. No new building went through the full pipeline, and the models were not retrained.

1. **Range coverage**, with each studied building left out (share of real runs inside the 10-90 range, target about 80%):

| Target | Raw quantile models | Widened by the calibrated margin |
|---|---|---|
| Surplus kWh | 69.7% | 80.0% |
| NPV A | 36.8% | 79.1% |
| NPV B | 56.7% | 79.6% |
| Payback B | 55.0% | 79.4% |

   - The raw ranges are too narrow, so each is widened by a margin c on the size-free scale: the 80th percentile of how far the left-out runs fell outside the raw range. Each building's own margin came from the other buildings only, so the "widened" column is a fair check.
   - Both beta files were re-estimated offline (0 Catastro requests): Poblenou 400 roofs in 76 s, Barcelona 3,962 in 698 s (slower than before: 8 extra models per roof). The card now shows each roof's own "range X–Y" for surplus, NPV A, NPV B and payback B. The estimates themselves did not change: Poblenou A 185 / B 209, Barcelona A 1,739 / B 2,216.
   - Some ranges are wide: a surplus range can start at 0 when the 10th-percentile model can't rule out the building using all its own solar, and the giant plots (over 20,000 m²) get very wide NPV B ranges.
2. **The 6 picks** (`pick_next.py`, `data/surrogate/next_picks.json`), most uncertain first (NPV B range width / NPV B):

| Plot | Kind it would run as | Footprint | NPV B range (estimate) | Uncertainty | Address |
|---|---|---|---|---|---|
| 3848611DF3834H | industrial (office on covered floor) | 981 m² | €2,400–48,400 (€40,700) | 1.13 | Carrer del Treball 95 |
| 2732501DF3823D | industrial | 890 m² | €2,300–42,600 (€36,900) | 1.09 | Carrer d'Àlaba 64 |
| 3147501DF3834G | industrial | 1,926 m² | €9,300–112,900 (€98,200) | 1.05 | Carrer d'Espronceda 190 |
| 3334512DF3833C | industrial | 880 m² | €5,600–33,800 (€27,700) | 1.02 | Passatge de Bori 10 |
| 2636203DF3823F | office | 2,313 m² | €30,400–155,900 (€124,500) | 1.01 | Carrer de Badajoz 121 |
| 3147505DF3834G | office | 1,172 m² | €9,800–60,100 (€51,500) | 0.98 | Carrer de Bolívia 197 |

   - Why these: of the 394 Poblenou roofs, 283 were eligible (170 industrial, 98 office, 15 sports). Left out: 93 with no office, sports or teaching floor in Consulta_DNPRC, 10 outside the LiDAR tiles, 3 over 6,000 m², 2 whose neighbours weren't searched, 2 with no guests (no NPV B) and 1 pool.
   - The rule asked for at least 2 offices and at least 1 sports centre or industrial building; the two most uncertain offices, then the most uncertain sports or industrial roof, then the next 3 of any kind. Industrial roofs dominate because they are the most uncertain.
   - Industrial buildings would run as offices on their covered floor (`"floor": "covered"`), the same office shape the AI uses for them (ASSUMPTION).
   - Minutes: not run (stopped after Part 1).
3. **Before/after:** not done (Parts 2 and 3 not run).
4. **A/B split on both maps:** unchanged by this part. Poblenou 394 roofs, A 185 / B 209; Barcelona 3,955 roofs, A 1,739 / B 2,216.
- Tests: `test_surrogate.py` 11 passed (new: quantile ranges are ordered, p10 ≤ estimate ≤ p90). Headless Chrome check of the beta page: no console errors.

## Report: AI accuracy steps 1 + 2, more real buildings and roof shape (14 Dec 2026)

**Update, 14 Dec 2026:** the 7 schools' website files are now committed (06e79d0b): `UI/data/<id>_owner.json`, `<id>_case.json`, their hourly coefficient files, and their entries in `buildings.json` and `candidate_offices.json`. The runner had also switched the existing buildings' "Worked example" marks off in those two files; that part was not committed. The schools now show as grey "studied" squares on the beta page.

**Update, 14 Dec 2026 (demand inputs):** committed in e57ff14f: the 7 schools' rows in `Pipeline/examples/hosts_demand_inputs.csv` (7 rows added, nothing else changed) and `Datasets/synthetic/hosts_pseudo_demand_bcn_2025/hosts_demand_cases.csv` (21 rows added: low/base/high per school, nothing else changed, 16 KB). **Not committed:**
- `hosts_hourly_demand_scenarios.csv`: the diff is only the schools' 183,960 added rows, but the file is 31.7 MB, over the 20 MB limit.
- `hosts_hourly_demand_scenarios.provenance.json` (25 KB): besides the schools' 21 added entries, its total `"rows"` changes from 131,400 to 315,360, so the diff is not just added rows, and that total describes the hourly file that is not committed.
- Consequence: on a fresh checkout `hosts_demand_cases.csv` lists the 7 schools, but their hourly demand rows are not in the dataset. The surrogate doesn't need them (it reads `data/host/<id>_base/demand_hourly.csv`, committed); re-running the schools through the full pipeline regenerates them.
- Also not committed, as asked: the run charts, cashflow CSVs and `Pipeline/data/neighbours/catastro_cache.json`.

1. **New buildings:** all 7 schools ran through the full pipeline with no failures. Minutes: esc_fluvia 21.8, esc_provencals 19.8, ins_frontmaritim 22.5, ins_icaria 19.9, esc_acacies 23.3, esc_catalonia 19.5, ins_poblenou 22.9 (150 min in all).
2. **real_runs.csv:** 1,206 rows (was 702), 72 for each new school. The 13 earlier buildings are unchanged.
3. **Roof sub-models vs medians** (each building left out, mean absolute % error, 20 buildings):
   - usable m2 / footprint: median 58.9%, HGB 52.9%: **HGB kept**
   - kWp / usable m2: median 38.1%, HGB 35.2%: **HGB kept**
   - kWh / kWp: median 6.0%, best model (ridge) 6.8%: **median kept**
4. **Before / after, % within 10% with each building left out:**

| | Self-use | Surplus | NPV A | NPV B | Payback B | Option right |
|---|---|---|---|---|---|---|
| Before: old models, old 13 buildings | 100 | 86.8 | 64.1 | 58.7 | 79.7 | 86.9 |
| After: old 13 buildings only | 100 | 86.6 | 69.7 | 62.4 | 77.2 | 87.9 |
| After: all 20 buildings | 99.5 | 88.1 | 67.3 | 52.1 | 78.7 | 90.0 |
| Before: old models on the 7 new schools (never seen) | 97.6 | 84.3 | 41.1 | 32.8 | 64.4 | 87.9 |
| After: the 7 new schools, each left out | 98.8 | 90.1 | 64.1 | 40.7 | 80.4 | 92.9 |

   - **Kept: the new models**, trained on all 25,000 variants with the base inputs and no shape inputs. NPV B (+3.7) and option accuracy (+1.0) improve on the old 13, and no target drops more than 3 points (payback B -2.5 is the largest drop).
   - The four settings tried, on the old 13 buildings (self-use / surplus / NPV A / NPV B / payback B / option):

| Setting | Old 13 | All 20 |
|---|---|---|
| 10,000 variants, no shape | 100 / 85.2 / 65.4 / 58.3 / 84.6 / 90.3 | 99.8 / 86.0 / 59.5 / 47.2 / 79.4 / 91.5 |
| 10,000 variants, shape | 100 / 86.5 / 60.4 / 55.6 / 85.2 / 90.3 | 100 / 87.1 / 54.6 / 46.7 / 81.5 / 91.4 |
| **all 25,000 variants, no shape (kept)** | 100 / 86.6 / 69.7 / 62.4 / 77.2 / 87.9 | 99.5 / 88.1 / 67.3 / 52.1 / 78.7 / 90.0 |
| all 25,000 variants, shape | 100 / 87.6 / 64.7 / 61.2 / 79.1 / 87.3 | 99.7 / 88.3 / 57.3 / 51.7 / 81.4 / 90.0 |

   - "10,000 with shape" fails the keep rule (NPV A -3.7). Of the other three, the kept one has the best mean of the five scores on all 20 buildings (75.2, against 72.7 and 73.7). So the shape features are used for the roof size (point 3) but not as inputs to the main models.
5. **Beta estimates refreshed**, offline, with no Catastro request:
   - Poblenou: 394 roofs, A 185 / B 209 (was 400, A 171 / B 229). The best option changed for 22 of the 394.
   - Barcelona: 3,955 roofs, A 1,739 / B 2,216 (was 3,962, A 1,455 / B 2,507). The best option changed for 394 of the 3,955.
   - The 7 new schools are now training buildings, so they were taken off the AI pins (6 were in the Poblenou list, all 7 in the Barcelona list). They aren't added as grey "studied" squares on the committed branch, because their pages (`UI/data/<id>_owner.json`, `_case.json`, the `buildings.json` entries) are left uncommitted as asked.
   - The page footer now reads "Trained on 1,206 runs of 20 studied buildings and 25,000 simulated variants"; the "How accurate is it?" panel takes the new numbers from the JSON. Headless Chrome check: no console errors; the Poblenou view, the all-Barcelona view, the district filter and the card all load.
   - Tests: `test_surrogate.py` 10 passed.

## Part 3: retrain and compare (14 Dec 2026)
- `make_variants --start 20000 --max-variants 5000 --seed 2`: 5,000 new variants, 0 failed, 1,216 s (0.24 s each); 25,000 in all. The new schools are bases automatically, because the variant pool reads its bases from `real_runs.csv`.
- First attempt failed at the first save: `variants.csv` now has the feature columns that `make_variants` didn't know about. Fixed: the saver keeps extra columns (new rows blank until `features.py` runs). The file was written via a temp file, so nothing was lost.
- `features.py`: the first 5,000 variants (seed 0) have no saved guest list, and replaying their draw against the bigger guest pool gave different guests (4,700 changed guest shares, and 710 zero-guest variants got guests). Fixed: those variants keep their saved guest share (and "no guests"); checked equal to the committed file for all 20,000 earlier rows.
- Settings compared with `--no-extra` (the final setting): 10,000 or all variants, with or without shape inputs. The "before" on the 7 new schools trains the old setting (old 13 buildings' runs, the same 10,000 variants) and tests on the 7 schools' 504 runs.
- Final training: `py -m surrogate.train --no-extra` (all variants), 206 s. GroupKFold on real runs: option 90.6%, NPV B 48.3%, NPV A 60.1%.
- Re-estimate: `surrogate/refresh_estimates.py` re-runs each Poblenou roof with the same data it had before (cached live searches for 158, the local bulk copy for 234, median guests for 2), 62 s; the previous file is kept as `_poblenou_estimates_prev.jsonl`. Barcelona: `_bcn_estimates.jsonl` moved to `_bcn_estimates_prev.jsonl` and `bcn estimate` rerun, 358 s (0.09 s per roof). Both: 0 Catastro requests, 0 failures.
- The "trained on" building count in both JSON files was hard-coded as 13; it's now read from `metrics.json`. The schema test compared against 702 runs; it now compares against `metrics.json`.

## Part 1: seven new schools through the full pipeline (14 Dec 2026)
- Config: `Pipeline/surrogate/extra_properties.json` (new file; `examples/properties.json` unchanged). Driver: `py -m surrogate.run_extra`, which runs `run_all_properties.py --config surrogate/extra_properties.json --all-layouts --only <id>` one building at a time, with a 90 min cap each.
- The runner needs an entry per building in `UI/data/candidate_offices.json`, so 7 entries were added there on this branch only (commit 0b58a556).
- esc_acacies appears twice in `poblenou_host_candidates.csv`; the first row's plot (3641802DF3834B) was used.
- The 3 pools (cem_jupiter, cem_novaicaria, cem_bacderoda) were left out as asked.
- Minutes per building, all finished with status "done" and LiDAR roofs: esc_fluvia 21.8 (172.8 kWp), esc_provencals 19.8 (27.0 kWp), ins_frontmaritim 22.5 (75.6 kWp), ins_icaria 19.9 (207.4 kWp), esc_acacies 23.3 (9.7 kWp), esc_catalonia 19.5 (79.9 kWp), ins_poblenou 22.9 (37.8 kWp). Total 149.7 min, no failures.
- Committed (ed4f7ef0): only what `collect_runs.py` and `make_variants.py` read for the 7 schools: `roi/*/roi_summary.json`, the sharing summaries, `host/*/host_summary.json`, `host/*_base/demand_hourly.csv` and `pv_hourly.csv`, the PV yield and hourly files, the guest `shortlist.csv` and `candidate_buildings.geojson`, `run_all/status.json` and `surrogate/extra_runs.json` (1,787 files, about 21 MB).
- **Left uncommitted on purpose:**
  - the website files the runner wrote (`UI/data/<id>_owner.json`, `<id>_case.json` and the other new `UI/data/` files);
  - the runner's edits to tracked files: `UI/data/buildings.json`, `UI/data/candidate_offices.json` (status marks after the run), `Pipeline/examples/hosts_demand_inputs.csv`, `Pipeline/data/neighbours/catastro_cache.json` and the 3 files under `Datasets/synthetic/hosts_pseudo_demand_bcn_2025/`;
  - the other run outputs (charts, cashflow CSVs, battery, prices, research, roof and step 01 folders, about 1.2 GB).
- `collect_runs.py` rerun: 1,206 rows (was 702). New rows: 72 for each new school (they have no `legal_fee0` runs, which collect_runs skips anyway). Old buildings unchanged: a160, cem_bogatell, cem_marbella, esc_bogatell, esc_pereiv, incubadora_165, p180 84 each; esc_marbella 24; atrium_22, mediatic, one_parc, sa65, smart22 18 each. 0 folders unreadable.
- `features.py` rerun. The new schools add guests to the pooled guest list, which changed the replayed guests of the first 5,000 variants (they predate the `guest_ids` column). `features.py` now keeps those variants' saved guest daytime share instead of replaying them against a different pool.

## Part 2: roof shape inputs from the bulk file (14 Dec 2026)
- `surrogate/roof_shape.py`: `roof_features(refcat)` from the local Catastro index (Poblenou, then city): footprint, perimeter, compactness, main axis angle (0-90), rectangle fill, max floors, number of parts, share of the footprint in the tallest part. Shapes of the 20 real buildings: `roof_shapes.csv`.
- Most Poblenou roofs come out at an axis angle near 45 degrees (the Cerdà grid), so the angle carries little information here.
- Sub-models, leave one building out on the 20 real buildings, mean absolute % error (lower is better):

| Ratio | Median (today) | HGB | Ridge | Kept |
|---|---|---|---|---|
| usable m2 / footprint | 58.9% | 52.9% | 58.5% | HGB |
| kWp / usable m2 | 38.1% | 35.2% | 44.4% | HGB |
| kWh / kWp (LiDAR roofs) | 6.0% | 8.6% | 6.8% | no, median stays |

- HGB settings (ASSUMPTION, small for 20 buildings): 60 trees, learning rate 0.08, 4 leaves, 3 buildings per leaf. Predictions are clamped to the range seen in the 20 buildings.
- `predict.py` uses the kept sub-models when the roof is in a local index, and the medians otherwise; the printed assumptions say which.
- The variant generator needed no change: a variant scales a real roof's own kWp and PV profile, so it never used the medians. Each variant gets its base roof's shape inputs.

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
