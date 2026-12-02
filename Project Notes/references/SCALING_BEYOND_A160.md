# From A160 to other Barcelona offices

The product goal is to assess potential rooftop solar, sharing and investment options for suitable offices across Poblenou, and eventually other buildings in Barcelona. A160 is the first development case, not a proxy for other roofs or a validated model for every address. The eight other buildings in the website catalogue are screening candidates: their address points are not verified parcels, rooftop assessments or sharing results.

## Site-specific workflow

1. Match the address to a verified building and cadastral footprint. Review roof geometry, dated LiDAR, existing solar and constraints. Separate existing generation from any proposed addition.
2. Obtain site-specific hourly PV generation and identify its role (measured existing generation or a hypothetical proposed system). Keep source, units, timestamps and assumptions.
3. Load aligned hourly host and participant demand. Label measured and synthetic profiles separately and preserve the existing eligibility checks. Bilbao-derived shapes and Barcelona aggregate consumption are not individual Barcelona meter readings.
4. Screen prospective participants and compare their hourly demand with surplus. Distance is a preliminary screen, not proof of grid eligibility or consent. Evaluate a host-only baseline even when no sharing partner is available.
5. Compare consistently defined sharing and investment cases under stated allocation, tariff and cost assumptions. Only compare equivalent accounting boundaries; assess sensitivity and report missing evidence.
6. Validate performance with independent data before describing a recommendation as reliable. CEP9 is a benchmark, subject to monitoring data becoming available; an A160 replay does not validate the wider city.

## Building input checklist

From `pipeline/`, `python -m step01_select_host.study_readiness --candidate p180` prints a draft case and its missing inputs. Substitute another ID from `website/data/candidate_offices.json`; use `--case path/to/case.json` to review a separately prepared case. The draft does not perform geocoding, retrieve data, run models or grant permission. The checklist records declared evidence; it does not verify files, engineering, contractual eligibility or model accuracy and is not connected to the production execution gates. Existing data-readiness checks remain in force.

Verified additional-generation inputs can be considered independently of unknown installed capacity if existing installations have been mapped and excluded. An assessment of existing generation itself still needs its verified specifications. `new_proposal_verified` describes a reviewed proposed input, not measured generation.

## Current development boundary

The A160 fixed-sharing and host-battery financial replays are research-only and use hypothetical PV and synthetic demand. Their driver, frozen participant plan and financial settings are A160-specific; they must not be used as results for other addresses. A site-independent research sharing runner is now available as described below, but financial generalisation, independent validation, site-specific demand and eligibility evidence remain to be completed. The battery sensitivity uses perfect price knowledge and evaluates a small set of sizes in the same scenarios, so its apparent winner is optimistic and is not an investment recommendation.

## Separate-period sharing replay

`step07_share_energy.frozen_replay.replay` is a site-independent research component for a host and any number of identified participants. It sets fixed coefficients from one period and compares them with host-only in a strictly later period. It reports per-participant use and excess and checks conservation each hour; a negative sharing benefit is retained. It does not choose participants, estimate finances, prove eligibility, validate profiles or replace the demand data loader. The caller must pass correctly aligned, consecutive whole-hour UTC values and preserve source and consent checks.

The saved A160 research solar series has a 30-minute sample offset. `python -m step07_share_energy.research_a160_frozen_replay` explicitly pairs each sample with its containing demand hour as an approximation, records the source limitations and checks the replay and demand hashes. It freezes each low/base/high plan before 1 October 2025 and evaluates the remaining hours for the three preselected A160 neighbours. The 2023 weather replay and 2025 synthetic demand do not represent matched-year site measurements; this is not exact interval overlap. Results are saved under `data/research/a160_2025_replay/frozen_temporal_replay.json`, flagged research-only and ineligible for real sharing. Synthetic temporal holdout demonstrates workflow behaviour only; validation of A160 or CEP9 requires independent site measurements.

The same run also screens every subset of those three neighbours, including no neighbours, using planning-period solar use only. It freezes that selected group and its coefficients before evaluating the later period. This is a simple energy-fit experiment: costs, fairness, consent and grid eligibility are not included. Selection is scenario-specific and is not an AI model or a recommendation.

## Reusable synthetic case runner

`pipeline/examples/research_case_a160.json` shows the case format. From `pipeline/` run:

```
python -m step07_share_energy.research_case --case examples/research_case_a160.json --out data/research/a160_2025_replay/generic_case.json
```

Create a separate case with its own building and participant IDs, site-specific solar CSV, demand contract CSV and UTC evaluation start to run another building. Relative paths are resolved from `pipeline/`. Solar must contain `time_utc,kwh`, a full consecutive year and an explicitly declared UTC timestamp convention. A naive solar timestamp may be treated as UTC only when the case explicitly records that assumption. `sample_in_containing_utc_hour` records an approximation; it does not prove interval equivalence. Demand must be complete, explicitly UTC, and available for every ID and scenario: the runner refuses missing profiles instead of silently borrowing another site's data. It records input hashes and source labels and allows synthetic profiles only for this marked research output. Exhaustive group screening is bounded to 12 guests and considers energy use only.

The A160 example matches the previous A160-specific replay's selected-group results for low, base and high demand. This checks software consistency, not accuracy. There is no ready-to-use site-specific solar or neighbour dataset for the other catalogue offices yet, so the runner must not be populated with A160 values under their names.

## Reusable finance accounting

`step08_compare_investment.research_case_finance.compare` accepts an aligned full year of PV, demand, prices and months, a frozen fixed-share plan, PV capacity, cost assumptions and guest member counts. It compares host-only and fixed sharing with the existing ROI calculation, preserves each participant's unused share and does not credit guest excess to the owner. It does not model battery dispatch, validate tariffs or identify participants.

`step08_compare_investment.research_multiyear` connects that finance calculation to a planning-year selection and frozen-share replay on a later full year. It takes separate planning/evaluation CSVs, aligned evaluation prices and explicit site and finance assumptions. Optional one-at-a-time cost sensitivities vary values from the cost book; they are not probabilities. This research runner is not connected to the website and does not establish eligibility or investment advice. A three-month holdout must not be annualised and represented as a full-year return.

To exercise the full workflow with available A160 inputs:

```
python -m step08_compare_investment.research_a160_repeated_year
python -m step08_compare_investment.research_multiyear --case data/research/a160_2025_replay/repeated_year_demo/case.json --out data/research/a160_2025_replay/repeated_year_demo/comparison.json
```

This demonstration shifts the first year's solar, demand and saved prices forward by 365 days. Every hourly solar and demand value is repeated, and weekday, holiday and weather correspondence is not established. The repeated year is only a software integration exercise, not a held-out accuracy test, future forecast or observed A160 data. The case and all generated files are marked research-only and retain source hashes. A separate, independently generated synthetic year would make a more informative scenario test, though it still would not validate real-world accuracy.
