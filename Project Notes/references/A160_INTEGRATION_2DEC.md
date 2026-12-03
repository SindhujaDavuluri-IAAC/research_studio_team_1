# A160 integration review â€” 2 December

This is a research-development record, not investment advice, a legal decision,
or a result from A160 meters. CEP9 and A160 are separate cases.

## Inputs and contract

- Team checkout: `55d0a39951faf394706bd9f65405404841e2ee6b`. The original
  pipeline passed 170 tests before changes.
- New demand inputs and their source generator were copied byte-for-byte from
  Breno's unmerged branch at `f942d10acdfffd91d81448680cf06c13011a359e`;
  this is a selective import, not a subtree merge or a claim that the branch was merged.
- The 12 A160 and 15 CEP9 building/scenario profiles each have 8,760 continuous
  hourly values; their totals match the accompanying annual assumptions within
  0.1%. Maximum peak-to-mean ratio is approximately 4.142. Values are synthetic,
  not observed meters or independent forecast-validation labels.
- The old loader changed values even when the requested UTC timestamps exactly
  matched a series spanning New Year. Exact UTC matching is now preserved;
  mismatched years stop instead of being silently shifted or filled. The step
  07 optimiser now passes the selected dataset through to candidate scoring.
- Source profiles claim `energy_sharing_eligible=true` as an assumption.
  Synthetic and simulated data remain restricted to explicit research runs;
  the original source bytes are retained. The assumed eligibility does not
  establish consent, legal eligibility, or measured demand.
- The new 2025 profiles supersede the earlier 2020â€“21 GoiEner templates for
  this experiment. The upstream team says the newer shapes use post-COVID
  GoiEner and Barcelona postcode/sector bands; they are still estimates. December
  is imputed from 2024 and some abnormal days, including the blackout, are replaced.
  Daria kept the blackout in her own cleaned-data analysis: these are different
  data treatments and must not be conflated. The postcode data is aggregate;
  it does not measure each individual building. Calendar and source handling
  remain subject to independent review.

## Isolated A160 scenario â€” not a real case

To exercise the pipeline with 2025 demand and the existing 2023 solar shape,
`python -m step04_read_host_demand.research_solar_replay` creates a cyclic,
UTC month/day/hour weather replay under `Pipeline/data/research/a160_2025_replay/`.
It preserves annual modeled solar and its 30-minute sample offset; it is **not**
2025 measured weather, actual A160 generation, or an exact interval match. The
fixed 200.88 kWp, 233,865 kWh/year rooftop scenario is hypothetical. Existing
installed PV capacity remains unverified, and rooftop/infrastructure double
counting must be checked before combining any other generation series.

Using the four synthetic profiles, the team's candidate list and the 500 m
screening mode with its 50 m margin (effective 450 m), steps 04 and 07 run in
three scenarios. Distances are listed estimates, not meter-to-meter eligibility.
The optimisation uses demand from the same year to choose and assess the plan;
these figures are an in-sample diagnostic, not validation of a forecast or AI.

| Demand assumption | Host annual kWh | Host-only solar used | Host-only surplus kWh | Selected research candidates |
| --- | ---: | ---: | ---: | --- |
| Low | 521,650 | 79.9% | 47,023 | hotel and housing |
| Base | 865,279 | 94.9% | 12,024 | hotel |
| High | 1,395,900 | 99.5% | 1,226 | hotel |

The earlier smoke test used a different demand shape and reported about 91.5%
host use with 865,311 kWh demand; the difference is expected to depend on the
hourly profile and calendar assumptions. It is not evidence that either is more
accurate. Selected candidate identities are hypothetical; they are not agreements.

Steps 04â€“08 were also exercised with a separate proxy-office placeholder. That
smoke test exposed an important incompatibility: legal-mode partner selection
uses fixed shares, while the battery agent allocates flexibly as a wired system.
The latter cannot be used to calculate a fixed-share legal ROI. The CLI now
blocks that combination. The incompatible ROI diagnostic generated during this
check was removed. Resolve the
allocation and tariff assumptions, then rerun all options on consistent energy
flows before updating the website. Battery costs and the applicable connection,
tariff, metering and compensation terms require independent review.

## Fixed-share financial research comparison

`python -m step08_compare_investment.research_fixed_comparison` now compares
**only** no investment, host-only and a fixed-share host-plus-hotel scenario, using the same
hourly allocation for energy and finance. A coefficient plan is generated from
the synthetic base year and saved before the low/base/high comparison. The hotel
was selected by the earlier in-sample screen; this is not an independent test.

The run in `Pipeline/data/research/a160_2025_replay/fixed_comparison/` contains
the frozen plan, per-case results and source hashes. It covers three demand
scenarios, three saved price-year profiles, and central plus one-at-a-time
low/high cost variants relevant to these options: 99 combinations. Counts of which option has higher NPV
are scenario counts, **not probabilities or a recommendation**. Coefficients
apply to all generation, not merely host surplus. Unused guest shares are not
credited to the host. A 10% guest discount, the 200.88 kWp hypothetical system,
cost-book values and the commercial use of PVPC are assumptions requiring review.
Prices, like solar, are explicitly replayed by UTC calendar hour; they are not
an A160 tariff bill. Battery, fixed-share-plus-battery and private-wire scenarios
are not included. Do not copy these results into the owner-facing site as
validated returns; model consent, network rules and billing first.

## Owner-facing A160 chain (2 Dec, later the same day)

The team then decided to show A160 on the website, with every number labelled. Decisions [Breno, 2 Dec 2026]:

1. **Shares: host-first rule (ASSUMPTION, no agreement exists).** Host share = Î£ min(host use, solar) / Î£ solar;
   the guests split the rest in proportion to their use in sunny hours, Î£ min(use, solar). Set on **base** and
   frozen for low and high (`fixed_shares --rule host_first`, then `--shares-from`). Label
   `assumed_fixed_coefficients`: accepted on the legal route; flexible battery-agent results are still refused there.
   The website says "assumed shares (host-first rule)"; CEP9 keeps "agreed shares [CEP9]".
2. **Prices on A160's own clock.** The shared price file starts 2023-01-01 00:30 UTC, A160's hours start
   2024-12-31 23:30 UTC; prices are read row by row, so every price would have been an hour off. Steps 06-08 now
   stop on such a mismatch (`prices.check_clock`). `step06_prices_and_battery.replay_prices` rebuilds the prices
   from REE's file on the host's hours, moving each price year by whole weeks (weekdays kept). `--calendar-replay`
   is a fallback for when REE's file is missing (weekdays shift: ASSUMPTION). Also fixed: `prices.to_solar_year`
   took the first hour's year (2024) and moved 2025 prices by 52 weeks; it now takes the middle hour's year.
3. **All members kept:** A160 host, NH hotel, 18 social-rent homes (18 members for the legal fee), ITAEB
   (`candidates --all-members`).
4. **The 200.88 kWp plant is hypothetical** (roof treated as empty, real PV size unknown, no existing-PV output
   added). The website says so on the Roof, Sharing and Investment tabs.
5. The website opens on the **base** demand scenario, with a low / base / high switch.

Commands (from `Pipeline\`, for `s` in low, base, high; `$ds` = `..\Datasets\synthetic\a160_pseudo_demand_bcn_2025\a160_hourly_demand_scenarios.csv`):

```
python -m step04_read_host_demand.host_table --solar data\research\a160_2025_replay\hypothetical_solar_2025_replay.csv --host-kind office --building-id A160 --dataset $ds --dataset-id A160 --dataset-scenario $s --allow-ineligible-demand --out data\host\a160_$s
python -m step06_prices_and_battery.replay_prices --host-dir data\host\a160_base --out data\prices\a160_2025
python -m step07_share_energy.candidates --host-dir data\host\a160_$s --lat 41.39920581 --lon 2.19309956 --candidates-csv examples\a160_members.csv --max-distance 300 --join-rate 1 --all-members --dataset $ds --dataset-scenario $s --allow-ineligible-demand --out data\neighbours\a160_$s
python -m step06_prices_and_battery.battery_size --host-dir data\host\a160_$s --prices-dir data\prices\a160_2025 --compare-types --out data\battery\a160_$s
python -m step07_share_energy.fixed_shares --host-dir data\host\a160_base --neighbours-dir data\neighbours\a160_base --prices-dir data\prices\a160_2025 --rule host_first --out data\sharing\a160_base_fixed
python -m step07_share_energy.fixed_shares --host-dir data\host\a160_$s --neighbours-dir data\neighbours\a160_$s --prices-dir data\prices\a160_2025 --shares-from data\sharing\a160_base_fixed\fixed_share_summary.json --out data\sharing\a160_${s}_fixed     (low and high)
python -m step07_share_energy.battery_agent --host-dir data\host\a160_$s --neighbours-dir data\neighbours\a160_$s --prices-dir data\prices\a160_2025 --out data\sharing\a160_$s
python -m step08_compare_investment.roi --host-dir data\host\a160_$s --battery-dir data\battery\a160_$s --match-dir data\neighbours\a160_$s --sharing-dir data\sharing\a160_${s}_fixed --prices-dir data\prices\a160_2025 --kwp 200.88 --connection legal --out data\roi\a160_${s}_legal
    (the same with --manager-fee-eur-per-member 0 --out data\roi\a160_${s}_legal_fee0;
     and --sharing-dir data\sharing\a160_$s --connection wired --out data\roi\a160_${s}_wired)
python -m step09_publish_report.update_roi --case a160 --scenarios low base high --default-scenario base --building a160 --text examples\a160_site_text.json
```

**Frozen shares (base):** host 0.9486, NH hotel 0.0375, ITAEB 0.0098, 18 homes 0.0041. On base the guests use all
of their shares; the host's unused share (9,259 kWh) goes to the grid.

**25-year NPV, â‚¬ (typical-year prices, 5% discount; hypothetical 200.88 kWp; synthetic demand):**

| Scenario | Route | A grid | B neighbours | C battery | B+C | Recommended |
|---|---|---:|---:|---:|---:|---|
| low | Legal, â‚¬25 fee | 64,024 | 60,196 | 59,052 (5 kWh) | â€” | A |
| low | Legal, no fee | 64,024 | 67,596 | 59,052 (5 kWh) | â€” | B |
| low | Own cables | 64,024 | âˆ’29,349 | 59,052 (5 kWh) | âˆ’39,805 (10 kWh) | A |
| base | Legal, â‚¬25 fee | 94,699 | 87,093 | 90,379 (5 kWh) | â€” | A |
| base | Legal, no fee | 94,699 | 94,493 | 90,379 (5 kWh) | â€” | A |
| base | Own cables | 94,699 | âˆ’24,349 | 90,379 (5 kWh) | âˆ’35,166 (10 kWh) | A |
| high | Legal, â‚¬25 fee | 102,658 | 93,110 | 97,465 (5 kWh) | â€” | A |
| high | Legal, no fee | 102,658 | 100,509 | 97,465 (5 kWh) | â€” | A |
| high | Own cables | 102,658 | âˆ’23,246 | 97,465 (5 kWh) | âˆ’34,063 (10 kWh) | A |

No B+C on the legal route (team decision). The host uses 80-100% of the solar itself, so sharing has little to
work with. Only with low demand and no legal fee do neighbours beat the grid. Own cables cost more than they earn.

### CEP9 side run on the contract dataset (not on the website)

CEP9 stays the website benchmark on its school estimate. As a check, the same legal-route chain was run on
`cep9_hourly_demand_scenarios.csv` (base), with the same 108-panel solar replayed to 2025, kWp 58.32 and CEP9's real
shares (`data\*\cep9_contract*`, `data\prices\cep9_2025`). Yearly host use is the same (108,700 kWh) and self-use
almost the same (55.5% vs 55.9%), but every option gains about â‚¬6-7k NPV:

| Run | A | B | C | REF | Recommended |
|---|---:|---:|---:|---:|---|
| Legal â‚¬25, benchmark â†’ contract | 19,952 â†’ 26,571 (+6,619) | 15,464 â†’ 21,582 (+6,118) | 11,833 â†’ 18,707 (+6,874) | âˆ’55,870 â†’ âˆ’53,836 (+2,034) | A â†’ A |
| Legal no fee, benchmark â†’ contract | 19,952 â†’ 26,571 (+6,619) | 27,444 â†’ 33,562 (+6,118) | 11,833 â†’ 18,707 (+6,874) | âˆ’43,890 â†’ âˆ’41,856 (+2,034) | B â†’ B |

Why: the benchmark school uses almost nothing in July and August, so its exports then hit the monthly
compensation cap (the host's grid bill): â‚¬505 a year lost. The contract profile spreads the same yearly use more
evenly, so only â‚¬6 is lost. The recommendation does not change.

## Daria's neighbour model â€” useful attributes, separate baseline

Reviewed [Daria's exact commit](https://github.com/iaac-maai/Rooftops_RePowered_OperableFutures2026_Team1/tree/302bcd03c8c4fd28db2b9dc47f2ce8e612ff0946/Pipeline/demand).
Useful inputs include program/consumer and building IDs, use type, floor area,
number of meters or dwellings, location, source of area, weekday/Saturday/Sunday
opening hours, holidays and August closures, optional annual/monthly bills,
and weather sensitivity. These can improve candidate identification and a
transparent schedule baseline; actual meter and consent information still needs
to be sourced. Multiple programs can share one building, so do not equate one
building with one meter or silently sum overlapping floors.

The schedule/intensity model starts from CEA/Swiss standards adapted to Spanish
and Barcelona assumptions. Its reported 2025 tests compare postcode-sector
aggregates, not independent hourly consumption of the listed neighbours.
Treat the schedules as a separate baseline, not GoiEner training labels or
measured A160 profiles. Daria identified a services/industry relabeling from
24 September 2025; preserve that limitation when interpreting sector comparisons.
Her candidate IDs and locations need crosswalk and site verification before
adding them to the three A160 candidates already selected.

## Proposed evaluation gates before new independent results

These are research thresholds proposed for team review, not achieved scores:

1. **Data integrity:** 100% complete, unique hourly UTC values and annual totals
   within 0.1% of the declared benchmark; flag DST and sampling assumptions.
2. **Demand:** on held-out GoiEner supply points, compare like-for-like hourly
   MAE against a schedule baseline; target at least 5% improvement overall,
   and report each typology and worst subgroup. Use group-disjoint and
   chronological splits. Barcelona aggregate checks do not replace site validation.
3. **CEP9:** once matched-year monitored generation and export arrive, target
   modeled annual generation within 10% and export share within 5 percentage
   points of the measured value; report hourly error as well. The often-mentioned
   ~12% export is unconfirmed until the monitoring source and period are supplied.
4. **Sharing:** conserve energy in every hour, enforce fixed agreed coefficients,
   and compare against host-only using a plan frozen before evaluation. A negative
   benefit is a valid result. No participant should be labeled eligible solely
   from a mapped distance.
5. **Investment:** compare consistent flows across low/base/high demand, the
   three price years and sourced cost ranges; report NPV, losses and assumptions
   rather than a single guaranteed winner. Sensitivity ranges are not confidence
   intervals or probabilities unless a defensible probability model is supplied.

