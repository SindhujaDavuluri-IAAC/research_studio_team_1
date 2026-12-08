# Datasets

Data are separated by provenance and processing stage. Do not mix measured, modelled, and synthetic records without preserving their source labels and time conventions.

- `Raw/`: public source downloads and project-provided input geometry.
- `Processed/`: source-derived and validated files prepared for the pipeline, including PVGIS responses and roof geometry.
- `Synthetic/`: hypothetical demand profiles and research-only experiments.
- `Metadata/`: source register, inventory, and acquisition notes.

The raw per-meter GoiEner dataset is not included. Daria's branch retains aggregate hourly shapes and a cleaning report only. Raw files over 100 MB remain local and are ignored by Git; see [`Metadata/README.md`](Metadata/README.md).

Before using any dataset, check its source notes, units, timezone, year, license, and measured/synthetic status. Synthetic A160 totals are assumptions; they are not actual energy bills or measured building demand.
