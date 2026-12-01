# GoiEner-based synthetic demand profiles

These are exploratory research inputs, not measured Barcelona or CEP9 demand.
`hourly_demand_scenarios.csv` contains one nominal 2023 year for each of five
CEP9 participant groups, with low, base and high annual-demand assumptions.
`hourly_typology_templates.csv` contains normalized annual hourly shapes for all
ten available upstream typologies, including office and hospitality. Multiply
the annual fractions by an explicitly justified annual kWh assumption to obtain
an illustrative profile; the templates do not themselves contain kWh.

The hourly shapes and relative monthly and weekday levels come from Breno's
GoiEner-derived tables in `external/breno_pipeline_snapshot/pipeline/examples/demand_model/`.
The source is [GoiEner smart meters data](https://doi.org/10.5281/zenodo.7362094),
Quesada Granja et al. (2022), collected under the EU WHY project. It contains
Spanish meters, primarily in the Basque Country, not specifically Bilbao or
Barcelona. The derived profiles do not establish Barcelona-specific behavior.
The source page describes the data as CC BY-SA but its rights field says CC BY
4.0; check the applicable license with the publisher before redistribution.

| CEP9 group | Analog | Base annual kWh | Important limitation |
| --- | --- | ---: | --- |
| Institut Quatre Cantons | education | 108,700 | 2018 Barcelona municipal school average, not site metering |
| Institut Maria Espinalt | education | 108,700 | Same school average and same normalized shape |
| Can Felipa social services | health/social | 85,100 | Whole civic-centre benchmark applied to a service within it; boundaries differ |
| Llevant fire station | other | 172,800 | Fire-station annual benchmark; heterogeneous `other` shape is a weak proxy for 24-hour operation |
| 30 households | household | 82,950 | 30 assumed households × 2,765 kWh nonthermal electricity; excludes heating, hot water and common services |

The benchmark figures come from the upstream CEP9 reference and the municipal
and IDAE publications linked in `provenance.json`. They are assumptions, not
measured totals for these participants. The low and high cases multiply the
base by 0.75 and 1.25; they are illustrative magnitude sensitivities, not
confidence intervals, and all three retain the same shape. There are no explicit
school holidays, site-specific operating schedules, or weather effects.

The timestamps are nominal local clock labels, without time zone or daylight
saving time treatment. **Do not join them to PVGIS, use them as measured CEP9
profiles, use them as independent forecast validation, or run real-case sharing
calculations from them.** Align timezone and daylight saving handling and satisfy
the project's readiness checks before any paired hourly analysis. The data also
does not establish the CEP9 participant allocation or verify eligibility.

The raw locally downloaded `imp-in` archive contains imputed observations from
2020–21. Upstream processing assumes the original times are UTC; that assumption
still needs verification. Source hashes, exact assumptions, targets and output
hashes are recorded in `provenance.json`.

Regenerate from the project root:

```powershell
python models/model_02_demand/generate_cep9_goiener_synthetic.py
```
