# Project pipeline

Pipeline code is organized by the steps a building's data follows. Run commands from `Pipeline/` so the step modules import correctly. Shared source and synthetic inputs live under `../Datasets/`; model artifacts and reports are under `../Models/`; the owner/research website is under `../UI/`.

| Step | Folder | Work |
| --- | --- | --- |
| 01 | `step01_select_host/` | Resolve a building, cadastral footprint and building attributes. |
| 02 | `step02_pv_capacity/` | Reconstruct the roof, obstacles and existing PV; generate panel layouts. |
| 03 | `step03_simulate_generation/` | Estimate hourly solar generation from geometry and weather. |
| 04 | `step04_read_host_demand/` | Align host solar and hourly demand; calculate self-use and surplus. |
| 05 | `step05_forecast_demand/` | Load building demand or create labeled synthetic demand profiles. |
| 06 | `step06_prices_and_battery/` | Prepare electricity prices and compare battery scenarios. |
| 07 | `step07_share_energy/` | Screen candidate buildings and calculate sharing allocations. |
| 08 | `step08_compare_investment/` | Compare financial scenarios, payback and sensitivities. |
| 09 | `step09_publish_report/` | Export owner/research view data and reports. |

## Set up and check

From the project root:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Then from this folder:

```powershell
python -m pytest tests
```

The focused Daria baseline suite is under `../Models/tests/`; website browser checks are under `../UI/tests/`.

## Demand and model status

Step 05 uses a rule fallback and Daria's aggregate GoiEner hourly shape reference for the current A160 shape experiment. A separate earlier HistGradientBoosting model estimates daily kWh; it is retained as a historical experiment at `../Models/model_02_demand/daily_demand_gradient_boosted/` and is not the active A160 estimator. The 18.5% vs. 21.4% shape comparison is a held-out GoiEner benchmark, not individual-building Barcelona validation.

Step 06's price forecaster is experimental. Sharing and investment use explicit allocation, optimization and financial scenario calculations; no neural network currently selects a building's optimal investment. See `../Project Notes/references/` for data provenance and limits.

## Outputs and data readiness

Reproducible intermediate outputs are stored in `Pipeline/data/`; published static-site inputs are in `UI/data/`. Public raw inputs and synthetic profiles are separated under `Datasets/raw/` and `Datasets/synthetic/`. Do not replace missing measured demand with synthetic demand without preserving its source label and eligibility flags.
