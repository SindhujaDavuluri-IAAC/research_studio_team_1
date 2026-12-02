# A160 cluster: GoiEner-based synthetic demand

`hourly_demand_scenarios.csv` has low, base and high **hypothetical** annual
electricity scenarios for A160 (office), ITAEB (education), CDG95_97 (housing)
and NH_POBLENOU (hospitality). Each has 8,760 nominal 2023 hourly labels.
The hourly shapes are derived from Breno's GoiEner tables, not from the US
office simulation or Swiss neighbour model. GoiEner is predominantly Basque
Country, not Barcelona-specific.

Annual kWh targets are reused from the prior A160 literature-assumptions
package; no hourly profile from that package is used. They depend on assumed
areas, buildings and benchmarks and are **not actual consumption**, validated
site estimates or statistical confidence intervals. Check the source links and
derivation notes for every scenario in `provenance.json`. The three scenarios
for a typology have the same normalized hourly shape and different annual
scales. No holidays, weather response or building-specific schedules are modeled.

The time labels are nominal local clock hours with no timezone or daylight
saving time treatment. **Do not join to PVGIS or use these data for real-case
energy sharing or independent model validation.** These profiles are separate
from CEP9. Alignment, input eligibility and site-specific validation remain
necessary before a comparison can be claimed.

Regenerate from the project root:

```powershell
python -m pipeline synthetic-goiener-a160
```
