# Breno pipeline and CEP9 reference

## Repository integration

Breno's pipeline is synced from commit `bff4058a9eef47f2f6d29b913452b24c0620f57c` (3 Dec 2026). The selected implementation is integrated under `Pipeline/`; the matching owner and research site is under `UI/`. The retained Daria adapter remains under step 05. No separate upstream clone is retained.

## CEP9 facts and limits

- CEP9 is the primary sharing case. The team has contacted the community; participant-level measured hourly data are not included.
- The supplied email reports 108 installed panels, all on Institut Quatre Cantons, and fixed allocation shares. An upstream aerial annotation counted 130; do not treat that image count as installed count.
- Reported capacity is 58.32 kWp. The real plant is 108 panels in blocks B, C and D; the 22-panel block A seen on the aerial photo is not in use and not counted (4 Dec 2026; ASSUMPTION: likely a separate or inactive system).
- The reported shares are 30% host, 13% Institut Maria Espinalt, 13% social services at Can Felipa, 14% fire station and 30% households. These are reported agreement inputs, not measured hourly energy flows.
- Results from ROI, batteries, direct wires and sharing remain scenario calculations. Legal eligibility, distributor implementation and financial returns require verification.

## Demand data interpretation

The synthetic demand approach combines Barcelona consumption totals with GoiEner hourly shapes. GoiEner is a Spanish dataset dominated by Basque Country supply points, not a Barcelona building-meter dataset. It is used for hourly shape only; Barcelona data informs local totals and seasonality. Daria's shape comparison reported 18.5% daily-use share assigned to wrong hours for a GoiEner held-out type average versus 21.4% for the comparison schedule engine. This is not validation of individual Barcelona buildings.

See `Datasets/metadata/` for source inventory and `Project Notes/references/DARIA_INTEGRATION.md` for the data contract, DST, year alignment and model caveats. Source: https://zenodo.org/records/7362094.
