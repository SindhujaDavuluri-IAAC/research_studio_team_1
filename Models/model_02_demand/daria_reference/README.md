# Daria's neighbour-demand baseline (reference package)

This is the separate demand baseline copied from Daria's `neighbour-demand-a160` branch. It estimates hourly loads from schedules, building use/area, Barcelona local time, holidays, and weather. It is not the active A160 pipeline; the active adapter is in `Pipeline/step05_forecast_demand/`.

## Run the reference model

Install dependencies once from the project root with `python -m pip install -r requirements.txt`. Then run commands from `Models/model_02_demand/daria_reference/pipeline/`:

```powershell
python -m demand.weather --year 2024
python -m demand.run --neighbours ..\..\..\..\Datasets\raw\building_data\a160_candidates\neighbours_example.csv --year 2024
python -m pytest ..\..\..\..\Models\tests\model_02_demand\daria_baseline
```

The 13-type hourly share table is in `demand/data/hourly_shapes_barcelona.csv`. Its local-clock shape is a reference input; Daria reports a held-out GoiEner shape error of 18.5% for the type average, versus 21.4% for the comparison schedule engine. This is not a building-level Barcelona validation. Seasonal differences, thin cinema/university samples, and the synthetic nature of the A160 profiles remain material limits.

## Candidate inputs

Candidate program tables are kept in `Datasets/raw/building_data/a160_candidates/`. The Catastro table has 55 rows including the host and is not evidence that 55 neighbours agreed to participate. Raw per-meter GoiEner readings are intentionally excluded. See `Project Notes/references/DARIA_INTEGRATION.md` for provenance, DST handling, and caveats.



