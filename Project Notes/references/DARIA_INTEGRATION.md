# Daria demand update — integration record

Source: `neighbour-demand-a160`, commit `8ed9e312c6a8c2a4d6337a91c663b3783e7d2176` (2 Dec 2026). The retained reference is `Models/model_02_demand/daria_reference/`; individual meter readings were excluded per the source data handling note.

## Retained

- Aggregate hourly shape table for 13 typologies, local holiday calendar, aggregate comparison tables, cleaning report, scripts, notebooks and figures.
- A160 candidate tables are in `Datasets/raw/building_data/a160_candidates/`. The Catastro table has 55 rows including the host; it is a candidate inventory, not 55 verified neighbours or participants.
- Focused baseline tests are in `Models/tests/model_02_demand/daria_baseline/`.

## Evidence and limits

The reported 18.5% vs 21.4% shape score is a held-out GoiEner meter comparison; it is not measured building-level validation in Barcelona. Barcelona aggregate consumption informs local calibration, while GoiEner informs hourly shape. The branch's own code describes seasonal differences and thin samples for cinema and university types. Do not treat synthetic hourly output as observed demand or training data.

The active adapter is `Pipeline/step05_forecast_demand/research_daria_shapes.py`. It redistributes the existing hypothetical A160 daily totals using Daria's hourly shares; it does not implement her full annual/seasonal demand engine or resolve the conflicting annual A160 assumptions. Its output is under `Datasets/synthetic/a160_daria_shape_experiment/`, marked ineligible for real sharing and model training.

Barcelona local 2025 is represented as 8,760 UTC hourly intervals from local-year boundaries. The 2024 local leap year is 8,784 hours. Spring missing 02:00 moves to 03:00 and the autumn repeated hour is split, preserving each local-day energy total. Keep these conventions aligned when consuming any future neighbour export.

The expected low/base/high export for A160 plus 55 neighbours was not present in the copied branch. The existing neighbour files are estimates and require ID, meter/program, annual-total, timestamp, and eligibility review before use.

