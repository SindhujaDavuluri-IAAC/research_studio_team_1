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

## Owner schedule: "Closed at weekends" (4 Dec 2026)

`owner_schedule.py` reshapes one host's synthetic year to the owner's opening days, keeping the yearly kWh
(modelled, still synthetic). Open days keep their shape; closed days become a flat base load of 35% of an open day
of the same month (low 25%, high 45%; ASSUMPTION, see SOURCES.md); then the year is rescaled to its old total.
Defaults: offices closed Saturday, Sunday and Barcelona holidays, open in August; schools also closed in July and
August; CEP9 is not rescheduled. Guests typed office or school follow the same schedule (step 07 `candidates.py --guest-schedule closed_weekends`); homes and others keep their typical shapes. `run_all_properties.py` writes the file to
`..\Datasets\synthetic\schedules_bcn_2025\<ID>_closed_weekends.csv` and runs steps 04-08 on it in
`<tag>__closed_<scenario>` folders.

    py -m step05_forecast_demand.owner_schedule --dataset ..\Datasets\synthetic\offices_pseudo_demand_bcn_2025\offices_hourly_demand_scenarios.csv --building-id P180 --kind office --out ..\Datasets\synthetic\schedules_bcn_2025\P180_closed_weekends.csv

## Data contract and limits

Use the shared hourly demand contract before loading any teammate export: building ID, typology, scenario, source label, time basis, and complete hourly kWh series with a reconciled annual total. Validate the year and DST conversion against the PV series before any same-hour sharing analysis. Never use these synthetic or modeled profiles as proof of consent, meter readings, or forecast accuracy.
