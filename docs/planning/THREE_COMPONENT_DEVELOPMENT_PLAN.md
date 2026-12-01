# Three-component development plan

**Purpose:** Turn the supplied 1–7 December 2026 proposal into a working plan grounded in this repository. This is a development specification, not a claim that the proposed models or results already exist.

## Research question and case boundary

Can demand forecasting improve collective solar investment and allocation decisions relative to fixed consumption schedules? Use CEP9 as the primary sharing-evaluation case, with A160 as a separate office/roof case. The source document's office-host demo is adapted to CEP9 because the team selected the community as the main sharing benchmark. Do not mix their capacity, generation, demand or participant records.

The team’s CEP9 correspondence reports fixed coefficients: Institut Quatre Cantons 0.30, Institut Maria Espinalt 0.13, social services at Can Felipa 0.13, Llevant fire station 0.14 and homes 0.30. It states all 108 reported panels are on the Institut roof. These reported agreement details provide a useful benchmark, but monitored hourly generation and participant demand were requested and are not yet in the workspace. Do not treat the reported 30% host allocation as measured host consumption. Preserve private correspondence and participant data outside public output.

## Three components

1. **PV engine:** reuse the existing roof and solar pipelines and PVGIS to prepare two clearly identified sizing scenarios. Actual CEP9 installed generation and hypothetical alternative systems must have separate roles. Independent measured production is preferable for validation; agreement with PVGIS is not independent validation if PVGIS is an input.
2. **Demand forecasting and participant matching:** prepare transparent schedule and measured-data baselines; evaluate XGBoost against them on held-out measured supply points and a chronological test, as supported by data. Use the GoiEner/Basque hourly series and Barcelona sector-band aggregates as complementary references, with typology transfer, imputation, unit, time and weather limits explicit. A deterministic, agreement-aware screen ranks candidate participants separately from demand forecasting. Synthetic profiles can exercise the workflow, not establish real forecasting accuracy.
3. **Investment decision engine:** use conservation-checked energy accounting and transparent financial formulas or constrained optimization. Compare host-only reference size, host-only full roof and collective fixed/predefined time-varying shares under consistent inputs. Model host-first shared surplus only where its modality is defined and verified. Batteries are optional sensitivity; private wires are future engineering scope.

## Development order and acceptance gates

| Work package | Deliverable | Gate |
| --- | --- | --- |
| 1. Freeze contracts and baseline | Versioned case/participant inventory, source and scenario manifest, unit/time/weather policy, allocation and financial input schemas. | CEP9 and A160 roles are separate; sources, eligibility and unknowns explicit; no real-case readiness gate bypassed. |
| 2. Solar input | Two CEP9 PV sizing scenarios and hourly series using a compatible weather/calendar strategy; separately preserve existing-system reference and alternative layout assumptions. | Complete, finite, nonnegative energy series; capacity, timestamps, generation role and provenance recorded; assumptions and shared-source validation limits explicit. |
| 3. Demand references | Reproducible host and 3–5 participant profiles, local aggregate checks and independent typology/annual-magnitude assumptions. | Synthetic and measured series labeled distinctly; no claim that aggregate Barcelona data measures individual buildings; time, weather and imputation reviewed. |
| 4. Forecast and match | Held-out model and simple baselines with errors, plus deterministic candidate screening/ranking. | Group-disjoint supply points and appropriate chronological test; no actual CEP9 accuracy claim without CEP9 data; rank only among candidates with eligibility and consent status identified. |
| 5. Energy scenarios | Host-only at two PV sizes, fixed agreed allocation and pre-agreed hourly variable allocation; optional separately specified host-first modality. | Hourly conservation, nonnegative bounded coefficients, no double counting; freeze forecast-derived plans before independent evaluation; no-gain case allowed. |
| 6. Financial comparison | Explicit payer/recipient cash flows, sourced tariff/cost assumptions, simple payback and NPV for eligible scenarios. | Owner revenue and participant bill savings kept separate; same data/tariffs/horizon; uncertain inputs labeled; no investment and host-only can rank first. |
| 7. UI and end-to-end | Single-workspace comparison, evidence, uncertainty, data provenance and exportable research scenario. | No fabricated outputs or automatic contract/billing/control; end-to-end regression and failure cases pass. |

**Research-only synthetic scenarios** should be isolated in a separate explicitly labeled evaluation path. Do not make them eligible as actual CEP9 supply or bypass the existing `match` readiness checks. For an investment prototype, outputs remain conditional on synthetic assumptions until admissible data and independently sourced costs are present.

## Suggested seven-day sequence

- **Day 1:** Work package 1: case-specific data contracts, weather/time and financial assumptions; review CEP9 boundaries.
- **Day 2:** Work package 2: two PV sizes and validated hourly inputs.
- **Day 3:** Work package 3: reproducible Barcelona/GoiEner-informed demand baseline and sensitivity scenarios.
- **Day 4:** Work package 4: independent demand baseline/model experiment and candidate screening.
- **Day 5:** Work package 5: conservation-checked host-only and collective allocation comparison.
- **Day 6:** Work package 6: sourced conditional cash-flow and NPV comparison; battery only if time and inputs allow.
- **Day 7:** Work package 7: integrated interface, regression/failure tests, provenance and demonstration.

If the schedule slips, prioritize energy accounting, host-only versus sharing, financial outputs, credible AI comparison, 3D presentation and then battery sensitivity. This is an estimate, not a guarantee; weather alignment and monitored data availability may change the critical path.

## Existing starting points

- `models/model_01_solar/step_02_roof_capacity/`, `models/model_01_solar/step_03_pvgis/`: existing A160 roof and hypothetical PVGIS work; see their READMEs.
- `external/breno_pipeline_snapshot/`: copied upstream CEP9, solar, GoiEner profiles, sharing and ROI methods at recorded upstream commit; review before reuse. `reports/BRENO_PIPELINE_CEP9_2026-12.md` records provenance and limitations.
- `datasets/raw/goiener/` and `datasets/raw/barcelona_electricity/energy_clean23-25_daria.csv`: local-only demand sources. GoiEner `imp-in` is imputed 2020–2021 data, mostly Basque Country; timestamps and transferability require review. The Barcelona file consists of postcode/sector six-hour aggregates, not individual-building hourly records.
- `models/model_02_demand/step_05_simulation_surrogate/`, `pipeline/models/`: existing reference-office model; preserve it. Earlier BDG2 XGBoost did not beat the primary baseline.
- `models/model_03_sharing_and_investment/step_07_energy_balance/`, `models/model_03_sharing_and_investment/step_08_impact_metrics/`: accounting and impact foundations with existing gates.
- `ui/`: owner-facing single-workspace prototype and preserved research view; decision results remain pending.

## Source

Based on the user-supplied **Roofscapes Three-Model Development Plan**, 1–7 December 2026, and the project's documented CEP9 correspondence and current repository state. The original source includes proposed filenames and model outputs; those are not treated here as existing artifacts.
