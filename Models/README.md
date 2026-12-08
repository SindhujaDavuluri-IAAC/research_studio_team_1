# Models

The executable model steps live in [`Pipeline`](../Pipeline/README.md), where input checks, run commands, and outputs stay together. This folder keeps model-specific reference implementations, test material, and evaluation results without duplicating the active pipeline code.

| Model | Current implementation | Status |
| --- | --- | --- |
| `model_01_solar` | `Pipeline/step02_pv_capacity/` and `Pipeline/step03_simulate_generation/` | Geometry and PV yield calculations; not a trained AI model. |
| `model_02_demand` | `Pipeline/step05_forecast_demand/`; Daria reference and a historical daily-demand artifact in this folder | The active hourly shape is GoiEner type average calibrated with Barcelona aggregates. The earlier daily-use model is experimental and not used for A160 because its target-building inputs are missing. |
| `model_03_sharing_and_investment` | `Pipeline/step07_share_energy/` and `Pipeline/step08_compare_investment/` | Allocation/optimisation and financial scenario calculations; no autonomous agreement or transaction. |

`tests/` contains reference/model-specific checks; the active end-to-end pipeline test suite remains in `Pipeline/tests/` to keep its execution context intact. `results/` holds research comparisons. Other generated step outputs remain under `Pipeline/data/` because the pipeline reads and writes them there.
