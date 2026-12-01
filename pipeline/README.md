# Pipeline entry point

Run `python -m pipeline --help` from the repository root. This package provides
the command-line entry point, shared validation and the source audit in
`step_01_data_audit/`. Saved trained artifacts remain in `pipeline/models/`.

| Model | Stages | Example command |
| --- | --- | --- |
| [01 Solar](../models/model_01_solar/README.md) | 02 rooftop capacity; 03 PVGIS | `python -m pipeline roof-feasibility` |
| [02 Demand](../models/model_02_demand/README.md) | 04 preparation; 05 benchmarks and surrogate; 06 schedules | `python -m pipeline predict-office --help` |
| [03 Sharing and investment](../models/model_03_sharing_and_investment/README.md) | 07 energy balance; 08 impacts | `python -m pipeline match --help` |

Existing `pipeline.step_*` Python imports remain supported through the package
search path. This preserves commands and serialized model class references;
no trained artifacts were moved or retrained. The numbered demand alternatives
are benchmarks and model routes, not four components that must all run.
