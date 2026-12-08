# Dataset files and availability

Public-source files are organised under `Datasets/raw/`; source-derived reference inputs are in `Datasets/processed/`; generated profiles are in `Datasets/synthetic/`. The source register is `Project Notes/references/SOURCES.md` and the machine-readable inventory is `dataset_sources.json` in this folder.

Raw files that exceed GitHub's 100 MB file limit remain local and are ignored by Git: Catalonia energy certificates, BDG2 cleaned electricity time series, and the A160 LiDAR LAZ tile. Obtain these from the source URLs and provenance in the inventory. Other raw datasets are kept in publisher formats.

Raw per-meter GoiEner readings are not included. Daria's aggregate shapes and reports are retained under `Models/model_02_demand/daria_reference/`. The municipal solar map, Barcelona aggregate electricity, cadastral, PVGIS, and roof files are research inputs and still require source-specific unit, date, and license checks before analysis.

Synthetic profiles under `Datasets/synthetic/` are not measured site demand. A160 annual kWh values are assumptions, not a confirmed bill. Read each dataset README and provenance sidecar before use.

