# Model 2: demand and participant matching

[generate_cep9_goiener_synthetic.py](generate_cep9_goiener_synthetic.py)
generates the clearly labeled [CEP9 demand scenarios and typology templates](../../datasets/synthetic/cep9_goiener/README.md).
They are exploratory inputs, not CEP9 meter observations or independently
validated forecasting data.

The [A160 cluster GoiEner scenarios](../../datasets/synthetic/a160_goiener/README.md)
use the same source of hourly shapes with separately documented annual
assumptions. Generate them with `python -m pipeline synthetic-goiener-a160`.
The EnergyPlus office surrogate remains available through the explicit
`predict-office` command; it is not the default synthetic schedule.

[Research-only A160 time alignment](../../datasets/synthetic/research_aligned/a160/README.md)
recomputes the hourly schedule on a hypothetical PVGIS clock with documented
daylight-saving and PVGIS minute-offset assumptions. It is not a CEP9 case or
an input cleared for real-case sharing.

Existing implementations: [demand preparation](../../models/model_02_demand/step_04_demand_preparation/),
[XGBoost benchmark](../../models/model_02_demand/step_05_demand_xgboost/README.md), and
[EnergyPlus office surrogate](../../models/model_02_demand/step_05_simulation_surrogate/README.md).
The simulation model's measured performance and limits are in its
[model card](../../reports/simulation_surrogate/MODEL_CARD.md). Participant
matching is planned; no site-specific eligibility is implied.

Tests are in [tests/model_02_demand](../../tests/model_02_demand/).
