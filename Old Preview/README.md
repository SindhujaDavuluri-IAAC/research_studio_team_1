# Old Preview: the first version (V1)

This folder holds the first version of Rooftops RePowered, from October and November 2026. It was moved here on 8 December 2026, when `rooftops_repowered_v2` became the main project at the top of this repository.

**Nothing in this folder is used by the current pipeline or website.** It is kept for reference: to look back at earlier ideas, data runs and designs.

For the current project, start with the [main README](../README.md).

## What V1 was

Solar co-investment communities in 9 blocks of the Eixample. The pipeline read every roof (LiDAR, shade, energy), placed panels on the 10 roofs with the most energy per panel, and neighbours within 500 m bought a fixed share of the output (RD 244/2019). A 3D map of Barcelona showed the results.

The project later moved to Track 2: an office host in Poblenou that shares its spare solar with neighbours on different schedules. That is the current project.

## What is in this folder

| Item | What it is |
| --- | --- |
| [`README_V1.md`](README_V1.md) | The V1 README: the pipeline steps, quick start and status in November 2026 |
| [`CHANGES.md`](CHANGES.md) | V1 change log (clean-ups and new features, 2-4 November 2026) |
| [`pipeline/`](pipeline/README.md) | V1 Python pipeline: step 1 find the building, step 2 read the roof, step 3 panel layout, step 4 shade and yield, step 5 use and communities, `web/` export to the map |
| [`pipeline_runs_6nov/`](pipeline_runs_6nov/) | Outputs of running the V1 pipeline on the Eixample study area (added by Breno on 6 November, merged on 7 December). See below |
| [`website/`](website/README.md) | V1 3D map website: four screens (Area, Building, Sharing, How it works) on the city's 3D model |
| [`website_matchsol/`](website_matchsol/README.md) | MATCHSOL, the hourly-matching website prototype |
| `Sources, Precedents and Gaps` | V1 list of data sources and precedents (4 November 2026). A newer, checked copy is [`Project Notes/references/DARIA_SOURCES_AND_PRECEDENTS.txt`](../Project%20Notes/references/DARIA_SOURCES_AND_PRECEDENTS.txt) |
| `.gitignore` | V1 ignore rules. They now apply only inside this folder |

### `pipeline_runs_6nov/`

This was the folder `step1_find_building/step1_find_building/`. It was renamed here because it holds run outputs, not step 1 code. Its `data/` folder is what the V1 pipeline writes to `pipeline/data/`.

| Folder or file | What it is |
| --- | --- |
| `data/yield_all/`, `data/yield_all_v2/` | Step 4 results for every roof in the study area: hourly kWh, panel map and image per building (two runs) |
| `data/yield_block6/` | Step 4 results for block 6 only |
| `data/roof_test_set/` | The study area's roof list |
| `data/sharing/`, `data/communities/` | Step 5 sharing groups and co-investment communities |
| `data/energy_map/`, `data/weather/` | City energy map benchmark and the Barcelona weather year |
| `data/roof_exclusions.csv` | Roofs left out by hand (already in use, courts and so on) |
| `lluria56_*` | A run of Roger de Llúria 56 (newer than the copy in `pipeline/examples/`) |

## Where V1 went in the current project

[`Project Notes/references/WHAT_CAME_FROM_V1.md`](../Project%20Notes/references/WHAT_CAME_FROM_V1.md) lists which V1 files were kept, reworked or left out in the current pipeline.

## Running V1

V1 is not maintained. To run it anyway, follow [`README_V1.md`](README_V1.md) from inside this folder (for example `cd "Old Preview/pipeline"`).

## Older branches

The branches `Breno-Pipeline`, `sindhu-pipeline` and `neighbour-demand-a160` were not changed. Their work up to 2 December 2026 was carried into the current project, which has developed it further.
