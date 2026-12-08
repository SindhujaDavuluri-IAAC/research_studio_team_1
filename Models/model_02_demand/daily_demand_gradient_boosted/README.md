# Daily demand model — historical experiment

Trained with scikit-learn `HistGradientBoostingRegressor` on GoiEner building-meter data. The target is average daily kWh; features include building type, month, weekday/weekend, and contracted power. The stored report evaluates a held-out sample of 592 supply points.

The saved model is an experiment, not the current A160 demand estimator. The target buildings do not have the contracted-power input required by this model. The current hourly research profile uses Daria's type-average shapes with synthetic daily totals.

Files: `model.joblib` is the fitted estimator; `daily_averages.csv` and `hourly_shape.csv` are aggregate profile tables; `report.json` contains the held-out results. To reproduce, supply the GoiEner metadata and hourly series separately and run `python -m step05_forecast_demand.train_profile_model` from `Pipeline/`.
