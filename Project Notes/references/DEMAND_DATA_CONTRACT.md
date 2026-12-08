# Demand data contract (2 Dec 2026)

## Integration update: 2 Dec â€” research safeguards

The upstream Barcelona-fitted files have `energy_sharing_eligible=true` as an
**assumption**, but their origin and provenance identify them as synthetic.
The loader requires `--allow-ineligible-demand` for synthetic or simulated
profiles regardless of that flag, solely for separately labeled research runs.
It does not establish participant consent, physical eligibility or verified
real-case inputs. Original upstream files and flags remain unchanged.

UTC demand must cover the solar timestamps. The loader no longer silently
shifts a UTC year or fills a missing UTC hour. PVGIS samples at a minute offset;
pairing a sample with its containing demand hour is an approximation, not exact
interval overlap. The optional `step04_read_host_demand.research_solar_replay`
creates a separately labeled 2023-to-2025 weather replay for A160 research
only; see [integration review](A160_INTEGRATION_2DEC.md). Local-clock input
remains an approximate legacy route and requires review of daylight saving.

When a matching `.provenance.json` exists, annual totals are checked against its
`annual_assumptions` with a 0.1% tolerance. Missing provenance is reported as a
warning, not proof that the annual total or source is verified.

For whoever builds the hourly consumption dataset that fills the demand gaps. The same file feeds the pipeline's host (step 04) and guests (step 07). If it follows this page, it drops in with no code changes. Sindhuja's synthetic file `datasets/synthetic/a160_goiener/hourly_demand_scenarios.csv` (rooftops_repowered_v2) already passes as it is.

## The file

One long CSV (UTF-8, comma-separated), **one row per building, scenario and hour**.

| Column | Required | Meaning |
|---|---|---|
| `building_id` | yes | Your id for the building (e.g. `NH_POBLENOU`). The pipeline maps it with a `dataset_id` column in its candidate list (`Pipeline/examples/a160_members.csv`) or `--dataset-id` for the host. |
| `scenario` | recommended | `low`, `base`, `high`, â€¦ The pipeline picks one with `--dataset-scenario` (default `base`). Missing = `base`. |
| a time column | yes, exactly one | `timestamp_utc`: UTC, hour **start**, e.g. `2023-01-01T00:00Z`. **Preferred.** |
| | | `timestamp_local`: Barcelona wall-clock time **with** summer time (Europe/Madrid), hour start. |
| | | `timestamp_nominal_local`: local clock labels **without** summer-time handling (what the synthetic files have). Accepted, with a warning that summer hours may be one hour off. |
| `demand_kwh` | yes | kWh used **in that hour** (energy, not power). Whole building as metered at its supply point. |
| `data_origin` | yes | Where the numbers come from: `MEASURED` (a real meter), `SYNTHETIC_â€¦`, `SIMULATED_â€¦`, or `MODELED` / `MODELLED_â€¦`. The original label is kept (`demand_source` = `dataset:<data_origin>:<scenario>`). Modeled data is restricted to explicitly labelled research runs even if the source marks it eligible. |
| `energy_sharing_eligible` | yes | `true` only if the series may be used for real sharing results. `false` rows are **refused** unless a run passes `--allow-ineligible-demand` (what-ifs and tests). |
| `source_typology` | optional | `office`, `education`, `household`, `hospitality`, â€¦ (for the report). |
| `hypothetical`, `training_eligible` | optional | Kept as written; not used by the pipeline yet. |

**Per building and scenario:**
- 8,760 hours (8,784 in a leap year), no duplicates, no gaps, no empty or negative values.
- UTC hourly labels must cover the solar year. Cross-year replay is not automatic.

## Provenance (a separate JSON next to the CSV)

For every building and scenario: the yearly kWh, where it comes from (URL or document), and how it was derived. This is the format of `provenance.json` in the synthetic folder. Every number on the website must be checkable (`Project Notes/references/SOURCES.md`). A series without provenance can be loaded, but is reported as unsourced.

## Check it before sending

From `breno_Pipeline\pipeline`:

```
python -m step05_forecast_demand.demand_dataset check C:\path\to\hourly_demand_scenarios.csv
```

It prints one line per building and scenario: rows, kWh a year, peak hour, origin, the sharing flag, and every problem it finds:
- **errors** (the series is not used): wrong row count, gaps, duplicate hours, empty or negative values, a year summing to zero, a peak hour over 25 Ã— the mean hour (a likely unit error: Wh instead of kWh);
- **warnings:** nominal local time.

## How the pipeline uses it

```
python -m step04_read_host_demand.host_table --solar data\pv\a160_blocks_hourly.csv --dataset C:\path\to\hourly_demand_scenarios.csv --dataset-id A160 --dataset-scenario base --building-id a160 --out data\host\a160
python -m step07_share_energy.candidates --host-dir data\host\a160 --lat 41.39920581 --lon 2.19309956 --candidates-csv examples\a160_members.csv --legal-mode --dataset C:\path\to\hourly_demand_scenarios.csv --dataset-scenario base --out data\neighbours\a160
```

- **Fallback:** a building not in the dataset keeps the step 05 estimate (the candidate list's yearly kWh or floor area, spread with the trained hourly shape of its type).
- **Recorded:** the source of every building is written in `demand_hourly.csv` and `shortlist.csv`.
- **Join rate:** dataset values are used as they are. The homes join rate is not applied, because the dataset is the building's own total.

## Smoke test on the synthetic A160 file (2 Dec 2026, with `--allow-ineligible-demand`)

| | Yearly kWh (dataset, base) | Use of A160's spare solar (540 W neat, 233,865 kWh a year) |
|---|---|---|
| A160 office (host) | 865,311 | uses 91.5% of the solar itself; **19,790 kWh** spare a year |
| NH Barcelona Diagonal Poblenou (105 m) | 803,027 | could take 19,449 kWh |
| Institut ITAEB (235 m) | 101,731 | could take 3,126 kWh |
| Municipal housing, 18 homes (199 m) | 41,549 | could take 2,990 kWh |

With an office using this much, A160 has little to share. The hotel alone could take almost all of the spare solar. Measured office demand would change this most, so it is the first gap worth filling.

