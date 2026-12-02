# Pipeline selection and duplicate review

This document records which implementation to use now, what remains a reference,
and the evidence behind that choice. It does not claim head-to-head performance
where no common evaluation exists.

| Area | Current project route | Evidence and remaining work |
| --- | --- | --- |
| A160 roof | `models/model_01_solar/step_02_roof_capacity/` | V1-derived code already adapted to A160's separate retrospective and additional-PV protocols. No common independent rooftop benchmark establishes that it outperforms Breno's newer route. |
| Solar generation | `models/model_01_solar/step_03_pvgis/` | Official PVGIS acquisition/import, provenance and actual-versus-hypothetical safeguards. Breno's shade/yield code remains a reference; no matched independent evaluation selects a winner. |
| Synthetic demand | `models/model_02_demand/generate_cep9_goiener_synthetic.py` with the upstream GoiEner profile tables | Uses Breno's hourly shapes, with separately documented annual assumptions. Synthetic demand is not observed CEP9 demand and is not an independent model-validation target. |
| Measured-demand benchmark | `step_05_demand_baseline_hour_of_week/` | On the existing held-out BDG2 buildings, this baseline beat this project's XGBoost on hourly MAE. Retain the seasonal and XGBoost benchmarks for reproducibility. BDG2 is not Barcelona validation. |
| Office simulation surrogate | `step_05_simulation_surrogate/` | The XGBoost surrogate beat both baseline models on held-out simulated office configurations; this demonstrates simulation approximation, not measured building accuracy. |
| GoiEner demand model | `pipeline/models/references/breno_goiener/model.joblib` and the upstream training code | Breno reports daily MAE 27.05 versus 46.37 kWh/day baseline on held-out GoiEner supply points. This is not directly comparable to hourly BDG2 or EnergyPlus errors, and contracted power, temporal assumptions and transfer to Barcelona need review. The model is a research candidate, not the current active CEP9 forecaster. |
| Sharing and impact | `models/model_03_sharing_and_investment/` | Current conservation checks and readiness gates are the project route. Breno's agreed-share, candidate, finance and battery routines remain reference implementations until comparable scenario and agreement checks establish a reason to adopt them. |

The upstream copy is a **reference**, not a second automatically running
pipeline. Its derived hourly profiles are an active input to the synthetic
generator. Keep its benchmark methods and tests for comparison; algorithms that
solve different problems or support different validation baselines are not
duplicates merely because they have similar names.

## Duplicate removed

The `breno_pipeline/` subtree inside `external/breno_pipeline_latest/` duplicated
the retained `external/breno_pipeline_snapshot/` at upstream commit
`dd50766ab5af028ffa1b4e5e56f0b81ae6f4dc5f`: 337 non-cache files compared
byte-for-byte. The only other model file matched the SHA-256 of the retained
`pipeline/models/references/breno_goiener/model.joblib`. Its upstream `.gitignore`
was not needed for execution. The nested copy was removed; the latest checkout's
distinct top-level roof pipeline and websites remain. Because that checkout
tracks the removed subtree, Git inside it will show those files as deleted.

The earlier `breno_research_studio_v2/` checkout is a different revision with
potentially unique research material and remains a reference, not a selected
executable. Removing more methods or claiming the best real-world model requires
the same inputs, units, held-out data, metrics and scope for each candidate.
