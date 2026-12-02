# Step 05 — building demand profiles

This step prepares hourly building-demand estimates when meter data are unavailable. All synthetic profiles are labeled and excluded from real-world eligibility or validation claims.

## Current methods

- **Rule fallback:** `baseline_profiles.py` estimates annual use from building type and area/dwelling counts, then distributes it over the year. These totals are assumptions.
- **Barcelona calibration:** `bcn_data.py` and `barcelona_pseudo_demand.py` use public aggregate electricity data to inform local scale and time patterns. They do not produce individual metered building data.
- **Daria hourly shapes:** `research_daria_shapes.py` applies GoiEner type-average hourly shares to existing synthetic A160 daily totals. The resulting comparison is in `Datasets/synthetic/a160_daria_shape_experiment/`. It is not independent validation.
- **Historical daily ML experiment:** `train_profile_model.py` trains a scikit-learn `HistGradientBoostingRegressor` from GoiEner features. Its artifact and report are kept in `Models/model_02_demand/daily_demand_gradient_boosted/`; it is not the active A160 demand estimator because target-building contracted power is unavailable.

Daria's held-out comparison reports 18.5% share-of-day error for a GoiEner type-average hourly shape versus 21.4% for the comparison schedule engine. Her gradient-boosted shape experiment did not beat the average. This benchmark does not establish accuracy for individual Barcelona buildings. See [`DARIA_INTEGRATION.md`](../../Project%20Notes/references/DARIA_INTEGRATION.md).

## Run

From `Pipeline/`, inspect the available command options:

```powershell
python -m step05_forecast_demand.research_daria_shapes --help
python -m step05_forecast_demand.train_profile_model --help
```

Training the historical daily-demand experiment requires the GoiEner metadata and hourly series supplied separately; individual meter readings are not distributed in this repository. By default, its output is written to `Models/model_02_demand/daily_demand_gradient_boosted/`.

## Data contract and limits

Use the shared hourly demand contract before loading any teammate export: building ID, typology, scenario, source label, time basis, and complete hourly kWh series with a reconciled annual total. Validate the year and DST conversion against the PV series before any same-hour sharing analysis. Never use these synthetic or modeled profiles as proof of consent, meter readings, or forecast accuracy.
