# Model 02 — hourly building demand

## Active research input

Daria's GoiEner type-average hourly shares and Barcelona comparison materials are retained in `daria_reference/`. Her best held-out hourly-shape result was the simple average; the gradient-boosted alternative did not improve it. The A160 adapter redistributes hypothetical daily totals using those shapes. It is not measured building consumption or independent Barcelona validation.

## Historical machine-learning experiment

`daily_demand_gradient_boosted/` stores the scikit-learn daily-use model, its hourly and daily aggregate tables, and held-out report. This model is not used in the current website or A160 sharing calculations. Its contracted-power feature is not available for target buildings, and it must not be described as the active hourly forecast.

Model implementation lives in `Pipeline/step05_forecast_demand/`; focused Daria baseline tests live in `Models/tests/model_02_demand/daria_baseline/`. The 18.5% vs 21.4% score is a held-out GoiEner shape comparison, not building-level Barcelona accuracy.
