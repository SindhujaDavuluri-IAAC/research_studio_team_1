# CEP9 and GoiEner: updated source review

## Scope and provenance

The team selected CEP9 as the core sharing-evaluation case and contacted the community. Reviewed the team repository `Breno-Pipeline/breno_pipeline` at commit `dd50766ab5af028ffa1b4e5e56f0b81ae6f4dc5f`. Its code, reports and example files are copied to `external/breno_pipeline_snapshot/`; this is an isolated upstream snapshot, not an integrated or independently validated model. The older `breno_research_studio_v2` checkout remains separately available.

## CEP9 update

The latest `pipeline/examples/cep9_actual.json` and `docs/SOURCES.md` explicitly **supersede** the earlier two-roof split. The CEP9 email supplied by the user confirms that all 108 panels are on Institut Quatre Cantons; Breno's records cite 58.32 kWp for that installation and treat Escola Pere IV as a separate hypothetical case. The upstream aerial annotation counts 130 rather than the reported 108, so image counts and the reported installation total should not be conflated. The private email is not copied into the repository.

The CEP9 email reports fixed shares of 0.30 host, 0.13 Institut Maria Espinalt, 0.13 social services at Can Felipa, 0.14 fire station and 0.30 households; it states they do not change at weekends or school holidays. Thirty households receive their share without a charge in exchange for community work. CEP9 expressed interest in hourly coefficients once sufficient data exist. The email does not provide a measured export percentage; the team requested monitoring data, but no participant-level measured hourly data or independent validation is included. The city administration clarified that it prepares the allocation contract and coefficient file and sends them **directly to the distributor**; new participants contact their own electricity retailer to activate self-consumption. Preserve no-double-counting and compare fixed, host-only and forecast-informed options on independent aligned demand. Upstream investment, battery and ROI outputs are modeled scenarios with their own assumptions, not observed returns. Direct wires and network-sharing eligibility are separate possibilities requiring verification.

## Demand data and model

The intended synthetic-demand reference combines local Barcelona postal-sector six-hour data with hourly shapes from the GoiEner smart-meter dataset. The term 'Bilbao dataset' here refers to a Spanish dataset dominated by Basque Country supply points, **not an entirely Bilbao or Barcelona sample**. GoiEner's Zenodo record describes `imp-in` as imputed readings from approximately March 2020–May 2021; pandemic operation may limit transferability. Its timestamp and imputation fields require inspection. The record's description says CC-BY-SA; the cited paper uses different wording, so verify licensing before redistribution. Source: https://zenodo.org/records/7362094 .

Daria's supplied 2023–2025 file is cached as `datasets/raw/barcelona_electricity/energy_clean23-25_daria.csv` (SHA-256 `beeb4f23f3deb5f7da94c2486d93e027d54bf4343628d8bced1aee8e78a6c6de`). The exact transformation, units, clock and source lineage still need her confirmation. Its 2025 data end in November; sector/postcode aggregates are not building-level meters.

The source archive and metadata live under `datasets/raw/goiener/`; `zenodo_record.json` records publisher checksums and source metadata. The downloaded `metadata.csv` and `imp-in.tzst` match the publisher's MD5 and byte counts. The archive was checked for unsafe paths and entry types, then extracted to `datasets/raw/goiener/imp-in/` (15,562 CSVs). A sample contains `timestamp`, `kWh` and `imputed`; timestamps are timezone-naive, so their meaning must be verified before alignment. Derived `hourly_shape.csv`, `daily_averages.csv` and `report.json` are in the snapshot. Breno reports a held-out-customer model improvement, but notes that much depends on contracted power, which our buildings lack. Do not equate that result with Barcelona building accuracy; review sample, features, time splits and licence. Do not train an AI model on our synthetic targets as if they were measured loads. No previous model was overwritten.

Upstream snapshot tests: **160 passed, 32 warnings** on this workstation. These tests demonstrate software behavior, not independent validation of the real CEP9 results.

## Next integration gate

1. Review the CEP9 host/participants and agreement source, request or await permissioned monitoring data; do not expose private correspondence.
2. Verify GoiEner file integrity, timestamp/timezone semantics, imputed sample flags, typology mapping, representativeness and licence. Validate Barcelona source units and transformations with Daria.
3. Generate documented typology-appropriate hourly synthetic scenarios using separate annual magnitude and within-band shape assumptions. Preserve aggregate band totals and uncertainty; validate against independent evidence where possible. Do not assume hourly observations from a six-hour aggregate.
4. Align PV and demand weather, interval and calendar assumptions; compare host-only and frozen agreed fixed-share against forecast-informed plans on independent reference demand. Clearly label synthetic sensitivity runs and keep existing actual-case supply gates intact.
5. Only then integrate reviewed results into the UI and sourced economic/community-impact comparisons.
