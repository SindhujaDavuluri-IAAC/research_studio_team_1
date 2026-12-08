# Barcelona pseudo demand, Poblenou postcodes only (08005 + 08018), 2025

Made on 2 Dec 2026 by `Pipeline/step05_forecast_demand/barcelona_pseudo_demand.py --postal 08005 08018` (V2 repo, PR #1, commit 9cd8b46). Same method as `../a160_pseudo_demand_bcn_2025/`, but fitted to the two Poblenou postcodes instead of the whole city.

**Use the whole-city version by default.** In Open Data BCN (consum-electricitat-bcn) the household kWh for 08005 + 08018 drop from July 2025, which looks like lost coverage, not real behaviour. This folder is kept only to compare against the city fit.

Synthetic data, not meters. Hourly shapes come from GoiEner (Zenodo 7362094, mostly Basque Country); the 6-hour band totals come from Barcelona Open Data. `report.json` lists the members used and left out.
