# Breno code handover — 4 December 2026

## Why this handover

This is the consolidated working repo for Roofscapes (Re)Powered. Continue model and pipeline development here; avoid parallel copies under individual/date folders. Sindhuja is currently handling the owner and research UI, while Breno is tuning the pipeline/models and Daria is maintaining the demand-profile work.

## Project goal

For an office owner in Poblenou, estimate roof PV potential, compare hourly demand with generation, identify plausible sharing partners, and compare grid, community-sharing, cable and battery investment options. The tool should later scale to other Poblenou offices and then Barcelona. Results must be clearly labelled measured, modelled, synthetic or assumption. Synthetic scenarios are not real meter data, consent, eligibility or financial advice.

## Current model and pipeline state

### Model 1 — roof and PV

- Pipeline steps 01–03 cover host selection, roof/PV capacity and hourly PV generation.
- CEP9 is the primary sharing benchmark. Its supplied installation record reports 108 × 540 W = 58.32 kWp; a separate orthophoto count of 130 is not a verified installation count.
- A160 has a separate retrospective/current feasibility study. Its existing PV capacity/specifications remain unknown. The 200.88 kWp website case is hypothetical and treats the roof as empty; it is not A160's installed capacity.
- Five public-building LiDAR runs and Poblenou school/sports screening are documented in `Project Notes/references/ALL_PROPERTIES_RESULTS_3DEC.md` and `POBLENOU_SURPLUS_HOSTS_3DEC.md`. Office candidate screening is not equivalent to a complete run of every model for every office.

### Model 2 — demand and sharing partners

- Step 05 provides typology schedules/fallbacks and a loader for teammate hourly exports. Step 07 directly screens and optimizes candidate groups; the current defensible partner fit is an hourly energy-absorption calculation, not an XGBoost claim.
- Synthetic Barcelona demand uses GoiEner/Zenodo hourly shapes with Barcelona aggregate data for local calibration/totals. Daria's report says the GoiEner type-average put 18.5% of daily use in the wrong hours on held-out GoiEner meters, versus 21.4% for the comparison schedule engine. This is a GoiEner shape benchmark, **not** building-level validation in Barcelona. Her trained gradient-boosted model did not beat the average, so the simple average remains the better-supported baseline.
- The retained Daria package and 13-typology shape table are in `Models/model_02_demand/daria_reference/`; the active pipeline adapter is `Pipeline/step05_forecast_demand/research_daria_shapes.py`.
- The shared hourly contract is `Project Notes/references/DEMAND_DATA_CONTRACT.md`. It requires building ID, typology, scenario, source, time basis, hourly kWh and reconciled annual totals. Prefer UTC for comparisons; check the 2025 calendar/DST rule (8,760 UTC hours for this use). Synthetic inputs require an explicitly labelled research run and must not bypass readiness checks for real sharing claims.
- Audit summary: `Project Notes/references/DEMAND_INPUT_AUDIT_2DEC.json`. Synthetic annual totals remain assumptions. No actual A160 bill or participant meters are available in the repo.
- Keep ML optional. Synthetic-only XGBoost/NN training could learn generator assumptions rather than real partner suitability. Compare any model against the direct hourly absorption score and simple baselines before presenting it as useful.

### Model 3 — investment decision

- Step 08 `roi.py` is an explicit financial calculation over step 04/06/07 outputs and `costs.csv`, not a trained AI decision model. It compares grid export, neighbours, battery, and (where supported) wired sharing plus battery; legal fixed-share routes use separate energy allocations.
- A160 has low/base/high synthetic runs and research comparisons. `A160_INTEGRATION_2DEC.md` records a 99-combination fixed-share comparison across 3 demand scenarios, 3 replayed price years and central/one-at-a-time cost variants. Counts are scenario wins, **not probabilities**; that comparison omits battery, fixed-share-plus-battery and private-wire cases, and must not be presented as a validated recommendation.
- Next useful coding step: extend the existing ROI outputs into a reproducible robustness/decision summary. Run the same building/layout through low/base/high demand, saved price years and sourced/assumption cost ranges; report NPV/payback by option, how often an option wins under the tested scenarios, and the values that flip the winner (e.g. installed battery price, cable/trench length, manager fee). Label win counts as scenario counts, not probability. Preserve the existing cashflow calculation and provenance; do not build a second ROI engine.
- Resolve differing energy/allocation assumptions before combining fixed shares with battery dispatch. Treat CEP9's supplied fixed shares as a benchmark input, not a learned allocation.

## Recommended next coding sequence

1. **Check the shared branch state and run the existing tests** from the project root. Active pipeline regression tests are under `Pipeline/tests/`; Daria's copied baseline tests are under `Models/tests/model_02_demand/daria_baseline/`. Keep edits focused; preserve existing generated results unless a reproducible rerun replaces them.
2. **Inspect A160 end-to-end artifacts** across steps 04–09 and confirm they correspond to the current source, 2025 UTC calendar, PV replay and frozen base shares. Document any stale outputs before regenerating. See `Project Notes/references/A160_INTEGRATION_2DEC.md`.
3. **Implement the ROI robustness wrapper/report** using `roi.py`, `costs.csv` and stored scenarios. Keep low/base/high and price-year combinations explicit and reproducible; include tests for winner counts, tie handling, break-even flips and missing/invalid scenarios.
4. **Validate partner screening** by comparing step 07's optimiser with a transparent direct hourly-fit score on frozen candidate/member inputs. Include host-only and negative/no-benefit outcomes. Keep XGBoost as an optional screening accelerator only if it demonstrably agrees with the direct calculation on held-out synthetic scenarios.
5. **Record pass/fail criteria before new results**: demand-shape benchmark on held-out GoiEner meters, Barcelona aggregate totals as sanity bounds, and CEP9 monitoring/export comparison only if matching-period records arrive. Do not call synthetic replay measured validation.
6. **Scale deliberately**: run the existing roof/model steps for the remaining Poblenou office candidates using each building's own footprint, roof and input provenance. Do not copy A160's roof, demand, sharing or finance result to another office.
7. **Regenerate website data only from pipeline outputs** via step 09 once an output is ready to publish. The website reads `UI/data/`; do not hand-edit model outputs there.

## Sindhuja's current UI work

Sindhuja is updating the website separately from model tuning. Keep the existing generated-data interface intact and coordinate any schema changes before they land.

- Owner view is a map-led building study with four tabs per selected building: **Roof potential, Sharing, Investment, Research**.
- The opening camera is focused on the Poblenou study area, with visible building markers and a building search/list.
- Roof view has layout and panel-size controls, a clearer raised roof/panel overlay, monthly production graphics and a comparison with observed CEP9 panels where available.
- Sharing view uses cadastral/traceable footprints, participant labels, a red host and guest palette, proposed direction arrows and 100 m/500 m distance bands. The allocation/financial numbers still come from stored pipeline case data.
- Sharing and investment statistics have been converted into graphical comparisons; Research presents model evidence and caveats for the selected building.
- Latest map experiment: OpenStreetMap 3D Buildings is now the default visible layer, with a switch to Barcelona municipal 3D. Roof height queries and sharing highlights still rely on Barcelona's queryable layer. Roof potential also has a top-down ICGC orthophoto mode with existing panel-layout graphics. This is a flat reference overlay, not Google imagery draped on 3D roofs. No pipeline, model or simulation outputs were changed by this UI work.
- Chrome toggle checks and current UI smoke checks passed on 4 Dec. Details/screenshots: `Project Notes/ui_handover/UI_CHANGE_REPORT_2026-12-04.md` and `Project Notes/ui_handover/screenshots/after/`. The timestamped walkthrough transcript is retained at `Project Notes/ui_handover/TRANSCRIPT.md`.
- UI docs: `UI/README.md`; map service roles/limitations: `UI/data/map_source.json`.

## Key files

- `Pipeline/step01_select_host/` through `Pipeline/step09_publish_report/` — active pipeline.
- `Pipeline/tests/` — active integration and regression tests.
- `Pipeline/step05_forecast_demand/demand_dataset.py` — validate/import shared hourly demand contracts.
- `Pipeline/step07_share_energy/optimise.py` and `fixed_shares.py` — direct sharing optimisation and fixed-share cases.
- `Pipeline/step08_compare_investment/roi.py` and `costs.csv` — current investment calculations and assumptions.
- `Models/model_02_demand/daria_reference/` — Daria's aggregate demand-shape reference, not the active pipeline implementation.
- `Project Notes/references/` — source, integration, A160 and multi-building research notes.
- `UI/data/` — generated website inputs; regenerate through step 09.

## Data and interpretation guardrails

- CEP9 installation and participant-share details are sourced reports, but modeled hourly matching and savings are not measured flows.
- A160 actual PV specs and consumption are unknown. 2025 scenarios and roof-empty layouts are hypothetical.
- The 18 social homes in A160 are modeled as 18 members for scenario fees; the inventory does not establish consent or eligibility.
- OSM scene coverage is not guaranteed complete or newer everywhere. Google satellite tiles were not added; the UI uses ICGC's public orthophoto as the roof-photo reference.
- Do not use scenario counts as probabilities, synthetic data as independent validation, or ROI output as a guaranteed investment recommendation.
