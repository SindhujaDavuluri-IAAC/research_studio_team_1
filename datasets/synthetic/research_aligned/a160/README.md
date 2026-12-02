# A160 hourly alignment research sensitivity

The default `retrospective_base__demand_base/` run recomputes GoiEner-derived
typology weights on the **2017 UTC timestamps of the hypothetical A160 PVGIS
scenario**, using each timestamp's Europe/Madrid civil month, weekday and hour.
It models the spring daylight-saving skip and the autumn repeated hour, then
normalizes to the documented annual demand assumptions. It does not relabel
the previously generated 2023 synthetic profile.

The PVGIS sample has a minute offset, and the importer estimates one hour's
energy from each power value. Each demand value represents the civil-clock hour
containing that sample. Treating those intervals as coincident is an explicit
approximation; exact physical overlap has not been established. Demand is not
conditioned on the 2017 weather or school holidays. The GoiEner source clock
and transfer to Barcelona are not independently validated.

This output is hypothetical, not measured and **not eligible for real-case
energy sharing or model validation**. A160 and CEP9 remain separate; this is
not a CEP9 generation profile. See the run's `provenance.json` for source hashes,
annual assumptions reference and limitations.

Reproduce the default run from the project root:

```powershell
python -m pipeline align-research-a160
```

Use `--solar-scenario` and `--demand-scenario` for other documented inputs.
