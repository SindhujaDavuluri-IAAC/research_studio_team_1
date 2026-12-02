# Command reference

Run from the repository root. Read each stage's README and input contracts before regenerating outputs, downloading sources or training a model. Existing artifacts live in `pipeline/models/`.

```powershell
.\.venv\Scripts\python.exe -m ui.server
.\.venv\Scripts\python.exe -m pipeline status
.\.venv\Scripts\python.exe -m pipeline --help
.\.venv\Scripts\python.exe -m pytest -q
```

## Data and rooftop

```powershell
.\.venv\Scripts\python.exe download_datasets.py --help
.\.venv\Scripts\python.exe -m pipeline audit
.\.venv\Scripts\python.exe -m pipeline prepare
.\.venv\Scripts\python.exe -m pipeline roof-feasibility
.\.venv\Scripts\python.exe -m pipeline pvgis-acquire
```

`roof-feasibility` regenerates derived A160 outputs using cached data and the frozen retrospective prediction. PVGIS acquisition downloads explicitly hypothetical sensitivity scenarios; it does not establish actual existing generation. See [roof](../models/model_01_solar/step_02_roof_capacity/README.md) and [PVGIS](../models/model_01_solar/step_03_pvgis/README.md).

## Demand and sharing

```powershell
.\.venv\Scripts\python.exe -m pipeline train
.\.venv\Scripts\python.exe -m pipeline train-office-surrogate
.\.venv\Scripts\python.exe -m pipeline predict-office --input YOUR_OFFICE_SURROGATE_FEATURE_FILE.csv
.\.venv\Scripts\python.exe -m pipeline plan-shares --input YOUR_FORECASTS.csv
.\.venv\Scripts\python.exe -m pipeline match
.\.venv\Scripts\python.exe -m pipeline impacts
```

Training can be expensive and may replace configured artifacts; preserve existing models and review the [simulation workflow](../models/model_02_demand/step_05_simulation_surrogate/README.md) first. `match` and `impacts` retain data-readiness gates and stop when required inputs are missing. See the [data contracts](DATA_CONTRACTS.md).
