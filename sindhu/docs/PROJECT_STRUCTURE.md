# Project organization

Start with the [main README](../README.md) for the project and setup.

```text
datasets/
  raw/                     # original downloaded sources
  synthetic/               # labeled synthetic demand and simulation data
  inputs/, processed/      # case-study inputs and derived data
  metadata/, results/      # source metadata and generated outputs
models/
  model_01_solar/          # steps 02 rooftop and 03 PVGIS
  model_02_demand/         # steps 04–06, generator, baselines and surrogate
  model_03_sharing_and_investment/  # steps 07 energy balance and 08 impacts
tests/                     # grouped by model, common and UI
ui/                        # application, design references, Stitch integration
pipeline/                  # command entry point, shared code and step 01 audit
  models/                  # saved trained artifacts and manifests
config/                    # settings and case assumptions
reports/                   # results, model cards, provenance and project evidence
docs/                      # methods, contracts and development plans
external/                  # attributed external project snapshots
scripts/                   # remaining data utilities
tools/                     # development utilities and EnergyPlus engine
```

Each [model guide](../models/README.md) links to its executable stages, tests and
research evidence. Existing `pipeline.step_*` import and command paths resolve to
the relocated stage files. Saved model artifacts remain under `pipeline/models/`;
they do not belong in `datasets/`.

Large source data, derived data, engine files and model binaries may be local-only
and absent from a Git checkout. Synthetic CEP9 profiles do not establish measured
site demand or make a case eligible for real energy-sharing calculations.
