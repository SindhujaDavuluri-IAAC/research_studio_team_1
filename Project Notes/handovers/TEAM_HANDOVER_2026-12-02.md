# Roofscapes (Re)Powered â€” team handover

**Updated:** 2 December 2026  
**Purpose:** Record the current implementation, research limitations and immediate next steps for Breno, Daria and Sindhuja.

## Project direction

We are developing a decision-support tool for a building owner to explore rooftop solar potential, compare the building's demand with generation, investigate possible energy-sharing partners and compare investment scenarios. A160 is the primary office development case; CEP9 is the benchmark for the community-sharing aspect. The intended scope is suitable offices in Poblenou first, then other Barcelona buildings as site-specific inputs become available.

The current sharing and investment outputs are **synthetic research scenarios**, not validated predictions, actual bills, signed agreements or investment advice. The owner remains the decision-maker.

## Where to find the current work

- Team branch and project folder: [sindhu-pipeline / rooftops_repowered_v2](https://github.com/iaac-maai/Rooftops_RePowered_OperableFutures2026_Team1/tree/sindhu-pipeline/rooftops_repowered_v2).
- Latest pushed snapshot: commit `ff057b9fc4a65400c2792b8ab8f9f71d057cbc02`.
- Breno's newer `Breno-Pipeline` commit `bff4058a9eef47f2f6d29b913452b24c0620f57c` was integrated into the local `Pipeline/` checkout after that snapshot. These newer changes and this handover have not yet been pushed to `sindhu-pipeline`.
- Daria's `neighbour-demand-a160` reference at commit `8ed9e312c6a8c2a4d6337a91c663b3783e7d2176` is copied into `Models/model_02_demand/daria_reference/`; see `Project Notes/references/DARIA_INTEGRATION.md`. It includes 13 aggregated hourly shape types, cleaning and calendar code, notebooks, figures, candidate tables and relevant tests. Individual meter files were not copied.
- Current integrated Breno-based work is in `Pipeline/` locally. The current website is in `UI/`. The Breno and Daria updates plus this reorganisation have not yet been pushed.
- Reorganised earlier V2 workspace: Older person-named and dated copies have now been removed; the current code is consolidated under Pipeline/.
- Useful starting points in `Pipeline/`: `Project Notes/references/SCALING_BEYOND_A160.md`, `Project Notes/references/A160_INTEGRATION_2DEC.md`, `Project Notes/references/DEMAND_DATA_CONTRACT.md`, `Pipeline/README.md` and `UI/README.md`.

This handover describes the locally integrated changes. The current folder reorganisation is local and has not been pushed to the team branch.

## Current status

### Roof and solar â€” Model 1

- The pipeline uses Catastro, ICGC LiDAR, panel-layout rules and solar simulation. Breno is continuing the panel and roof work.
- A160's existing PV is visible in the 2025 orthophoto, but its actual installed capacity, panel count, Wp, tilt and orientation remain **unknown**. Do not equate any hypothetical roof scenario with the actual installation.
- Keep two assessments separate: a retrospective layout comparison against observed panels and current additional capacity that excludes occupied areas. Do not double-count existing and proposed generation.
- The current A160 integration experiment uses a **hypothetical 200.88 kWp** configuration and a modelled 2023 solar shape replayed onto a 2025 demand calendar. This is not observed 2025 generation or confirmed installable capacity.
- The replay pairs PVGIS samples at minute 30 with the containing demand clock hour. This is an explicit approximation, not an exact interval match.

### Demand and synthetic profiles

- The synthetic hourly profiles use GoiEner/Bilbao-region meter patterns, adjusted against Barcelona aggregate electricity data. Barcelona postcode/sector consumption is measured in aggregate; the resulting individual-building profiles are synthetic.
- Available A160 profiles cover the host, NH Poblenou, Institut ITAEB and the municipal housing candidate, with low/base/high scenarios. CEP9 profiles are also included. These profiles are not building meter measurements and remain restricted to explicitly labelled research runs.
- A separate research adapter applies Daria's new within-day shapes to the existing synthetic local-day totals; it is not her full demand engine and does not replace the original profiles. The 12 resulting A160 building/scenario profiles pass the contract checks. The forthcoming contract-format export from Daria was not yet in her branch when copied.
- The newer Barcelona-fitted generator imputes December from 2024 and replaces some abnormal days, including the 28 April blackout. Daria's separately cleaned Barcelona analysis retained that real blackout; these treatments must not be conflated. Daria also identified a services/industry classification change from 24 September 2025.
- The demand contract expects a building ID, scenario, hourly kWh, explicit timestamps, source and eligibility information, with a complete year and checked totals. See `Project Notes/references/DEMAND_DATA_CONTRACT.md`. Synthetic data must not be passed off as eligible real-case demand even if an upstream file contains an optimistic flag.

### Sharing â€” Model 2

- A reusable research replay in `Pipeline/step07_share_energy/frozen_replay.py` freezes fixed sharing coefficients using an earlier period and evaluates them against a host-only baseline in a later period. It checks hourly energy conservation and allows negative results.
- `Pipeline/step07_share_energy/research_case.py` accepts a building-specific case file. It screens candidate combinations using planning-period solar use, then evaluates the selected group on later hours. It does not check consent, grid eligibility, fairness or cost, and it does not silently replace missing demand profiles.
- Breno added `Pipeline/step07_share_energy/fixed_shares.py` and an A160 owner-view case: shares are calculated from the base scenario and frozen for low and high demand. This is an assumed fixed allocation, not an agreement or hourly host priority. The A160 owner case evaluates related synthetic data in-sample; it is separate from the held-out research workflow above.
- A160's three candidates are hypothetical. A map point or distance is not proof of participation or legal eligibility.
- This partner selection is **direct calculation and optimisation**, not a trained XGBoost sharing model. XGBoost can be evaluated later as an optional screening shortcut against the direct calculation; training on synthetic profiles alone would not demonstrate real-world accuracy.

### Investment â€” Model 3

- `Pipeline/step08_compare_investment/research_case_finance.py` compares host-only and fixed-sharing finances using a full year of aligned inputs and frozen coefficients. Guest excess is kept separate from the owner's export.
- `Pipeline/step08_compare_investment/research_multiyear.py` connects planning-year selection, later-year sharing and finance, with optional one-at-a-time cost sensitivities. The comparison excludes battery options and does not establish a tariff, agreement or legal conclusion.
- Breno added A160 investment scenarios and a price-clock check. They compare explicitly labelled hypothetical cases; the owner view describes the highest modelled NPV as illustrative and not a recommendation. His fixed-share and wired cases use different allocation rules, and fixed sharing plus battery is not included in the legal-route run.
- The current A160 full-year demonstration repeats the planning year's synthetic solar and demand exactly, shifted by 365 days, and replays saved prices. It tests that the components connect; it is **not an independent holdout**, a forecast of the later year or evidence of accuracy. Cost sensitivity counts are not probabilities.
- A separate A160 battery sensitivity exists under `Pipeline/step08_compare_investment/research_battery_grid.py`. It assumes perfect price foresight. Earlier ROI outputs combining incompatible fixed-share and flexible battery allocations must not be treated as a valid comparison; the research page marks them historical.

### Website

- `UI/` is the current owner and research interface. The map includes A160, CEP9 and eight additional team-identified Poblenou offices as **screening candidates**, not completed roof studies.
- The research view has an AI/methods page and a **Synthetic replay** section with low/base/high A160 results and expandable financial assumptions. The repeated-year warning is prominent. Breno's separately generated A160 sharing and investment scenarios are also visible in the owner view, with synthetic and hypothetical limitations; they are not verified recommendations.
- `Pipeline/step09_publish_report/export_research_experiment.py` creates the research-view summary and checks source hashes. See `UI/README.md` for the update process.

## Run locally

Open a terminal in `UI/` and run:

```powershell
python -m http.server 8000
```

Open `http://localhost:8000/` for the owner view or `http://localhost:8000/research.html` for the research view. The map needs internet access and WebGL. Use the project's Python environment and installed dependencies; see `Pipeline/README.md` for setup.

From `Pipeline/`, the research demonstration can be regenerated with:

```powershell
python -m step08_compare_investment.research_a160_repeated_year
python -m step08_compare_investment.research_multiyear --case data/research/a160_2025_replay/repeated_year_demo/case.json --out data/research/a160_2025_replay/repeated_year_demo/comparison.json
python -m step09_publish_report.export_research_experiment
```

Run the pipeline tests from the same directory with `python -m pytest tests`. After Daria's integration, the active pipeline regression passed **251 tests**, and 31 copied Daria demand/step-5 reference tests passed. Owner and research views passed desktop/mobile browser checks after Breno's integration. Warnings were present; passing tests verify software behaviour, not real-world model accuracy.

## Next steps

1. **Generate a distinct synthetic evaluation year.** Preserve GoiEner/Barcelona provenance, seasonality and time-zone handling; do not simply relabel the repeated year as independent evidence. Agree how it differs from the planning year and keep the held-out period out of group selection.
2. **Complete synthetic sharing evaluation.** Compare host-only and fixed-sharing plans across low/base/high demand and different synthetic years; report changes in local use, excess and grid demand, including cases where sharing is worse. Keep participant and coefficient selection frozen before evaluation.
3. **Strengthen investment comparisons.** Connect consistent annual energy flows, aligned prices and cost assumptions for other cases; compare scenarios and sensitivities without annualising a partial year. Reconcile battery dispatch with fixed allocations before combining battery and sharing; do not mix it with the older flexible-allocation ROI.
4. **Expand from A160 to other offices.** Obtain each building's own cadastral/roof assessment and hypothetical solar profile, then create its own case and participant inputs. The candidate catalogue does not yet contain verified roof results for those offices. A160 values must not be copied to another address.
5. **Improve demand assumptions with Daria.** Confirm typology mapping, annual scales, schedules, the Barcelona cleaning choices and treatment of the services/industry relabelling. Generate synthetic scenarios with traceable sources; preserve uncertainty and keep them distinct from measured consumption.
6. **Continue roof work with Breno.** Reconcile each proposed layout with existing PV, dated LiDAR, roof constraints and the agreed generation workflow. Keep the 2025 orthophoto as reference for A160's observed panels.
7. **Use CEP9 as the sharing benchmark.** The community's shared percentages supplied by the team are Institut Quatre Cantons 30%, Institut Maria Espinalt 13%, Can Felipa social services 13%, Parc de Bombers de Llevant 14% and housing 30%. Monitoring data has been requested but may not arrive. Do not claim validation against measured generation or export without a source and matching period.
8. **Improve the research/owner interface after model work.** Connect only results that have appropriate site inputs and safeguards. Revisit the AI models research page and its descriptions when the implementation changes.

## Data availability

Four local source files exceed 100 MB and were not uploaded: the Building Data Genome electricity CSV, Catalonia energy certificates CSV, GoiEner `imp-in.tzst` and the A160 LiDAR tile. The roughly 4.4 GiB extracted GoiEner `imp-in/` meter directory was also omitted. Their locations and source guidance are documented in the branch's `rooftops_repowered_v2/DATA_AVAILABILITY.md`. The derived synthetic profiles and the research outputs used above were included. No Git LFS was used.

## Repository layout update (2 Dec 2026)

The project is now organized at repository root: Datasets (raw, processed, synthetic, metadata), Pipeline (steps and active tests), Models (model references, model tests and results), UI, Project Notes and Sites. Latest Breno code is in Pipeline/. Daria's aggregate demand baseline is in Models/model_02_demand/daria_reference/. Raw individual GoiEner meter files were excluded. Root README.md and folder READMEs are the current navigation guides. This restructuring has not been pushed to the team branch.




