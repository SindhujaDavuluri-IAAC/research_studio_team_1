# All properties: roof, sharing and investment results (3 Dec 2026, v2)

> **Superseded on 4 Dec 2026 (history only).** Since then: no manager fee (€0 default; "an owner may charge members a fee; the tool doesn't assume one"), no 40% join rate (every flat of a home building counts), the "Closed at weekends" schedule and hourly sharing coefficients (default route "Legal, hourly coefficients"), neighbours ranked by kWh absorbed with a top-N community. The €25-fee and join-rate numbers below are kept as history. Current results: [SHOWCASE_RESULTS_4DEC.md](SHOWCASE_RESULTS_4DEC.md).

Screening results for the 10 office properties on the owner website (UI/index.html), plus the 5 schools and sports centres added as surplus hosts (see the section below), with the team's decisions of
3 Dec 2026 (v2):
- Every roof except CEP9's is **treated as empty**: existing panels are not looked for or shown (ASSUMPTION).
- Only main roofs are used; lower roofs are counted as "terraces (not used)".
- Guests are searched within **100 m only**, for both routes. Since 4 Dec 2026 the 100 m is measured **edge to edge**
  (host outline to each plot's building outlines), and the legal route has **no 5-guest limit** (see below).
- Option C (battery) is always worked out.

**Every office number is a screening estimate: synthetic demand, hypothetical panels, not measured.**

## Results table

All values are for the base scenario. NPV is over 25 years at a 5% discount, with typical-year prices and costs.csv
as it is.
- **Options:** A = panels only (own use, surplus to the grid); B = with neighbours; C = with a battery.
- **Legal route:** fixed shares by the host-first rule (ASSUMPTION), shown with the €25 manager fee and with no fee.
  No B+C on this route.
- **Wired route:** own cables, with battery_agent matching.

Demand is in MWh a year.

| Property | Catastro ref (roofs) | Usable m² | Terraces (not used) m² | Panels / kWp (layout) | kWh a year (kWh/kWp) | Office floor m² | Demand low / base / high | On-site share | Surplus kWh | Guests within 100 m | Left after guests, kWh | Best, legal €25 fee | Best, legal no fee | Best, wired | Payback (best) | Roof source |
|---|---|---:|---:|---|---|---:|---|---:|---:|---|---:|---|---|---|---:|---|
| **CEP9** (as now; real plant) | 3241428DF3834A | 577.2 (Institut, real-plant run) | — | 108 / 58.32 (real) | 77,404 (1,327) | — (school 1,811.7 m²) | 108.7 (one value) | 55.9% | 34,154 | 4 members (fixed list; 30 homes location private) | 1,571 | A, 19,952 (B 15,464; C 11,833) | **B, 27,444** (A 19,952; C 11,833) | A, 19,952 (B −46,101; B+C −56,134) | 9.0 (B, no fee) | LiDAR |
| **A160** (as now) | 2635601DF3823F | 1,324.2 | 190.2 | 372 / 200.88 (540 neat) | 233,865 (1,164) | — (GoiEner-fitted scenarios) | 522 / 865 / 1,396 | 94.9% | 12,024 | 3 (fixed list, 105–235 m) | 9,259 (host's unused legal share) | A, 94,699 (B 87,093; C 90,379) | A, 94,699 (B 94,493) | A, 94,699 (B −24,349; B+C −35,166) | 8.9 | LiDAR |
| Pallars 180 (P180) | 2936566DF3823F (1) | 755.5 | 507.2 | 180 / 97.2 (540 neat) | 131,290 (1,351) | 9,351 | 739 / 907 / 1,075 | 99.9% | 137 | 57 found, 5 shortlisted | 0 | A, 80,171 (B 76,122; C 74,769) | A, 80,171 (B 79,645) | A, 80,171 (B 27,324; B+C 16,507) | 7.3 | LiDAR |
| Sancho de Ávila 65 (SA65) | 2436212DF3823E (1) | 227.5 | 0 | 34 / 18.36 (**540 fill**: no neat block fits) | 23,322 (1,270) | 6,122 | 484 / 594 / 704 | 100% | 0 | 13 found, 0 shortlisted | 0 | A, 12,709 (C 7,298) | A, 12,709 | A, 12,709 (C 7,298) | 7.9 | LiDAR |
| ATRIUM 22@ Business Park | 3843802DF3834D (4 towers) | 3,253.3 | 1,268.9 | 594 / 320.76 (540 neat) | 393,433 (1,227) | 31,069 | 2,454 / 3,014 / 3,573 | 99.9% | 321 | 9 found, 5 shortlisted | 0 | A, 192,324 (B 94,860; C 186,994) | A, 192,324 (B 191,756) | A, 192,324 (B 94,365; B+C 83,548) | 8.3 | LiDAR |
| Smart 22@ | 3448947DF3834G + 3448948DF3834G (2) | 1,101.7 | 327.0 | 66 / 35.64 (540 neat) | 42,711 (1,198) | 17,828 | 1,408 / 1,729 / 2,050 | 100% | 0 | 18 found, 0 shortlisted | 0 | A, 19,999 (C 14,592) | A, 19,999 | A, 19,999 (C 14,592) | 8.5 | LiDAR |
| One Parc Central | 31458B5DF3834E (1) | 1,190.8 | 109.8 | 64 / 34.56 (540 neat) | 40,710 (1,178) | 27,802 | 2,196 / 2,697 / 3,197 | 100% | 0 | 5 found, 0 shortlisted | 0 | A, 18,554 (C 13,146) | A, 18,554 | A, 18,554 (C 13,146) | 8.6 | LiDAR |
| MediaTIC | 2739621DF3823H (1) | 1,365.8 | 0 | 186 / 100.44 (540 neat) | 135,376 (1,348) | 11,269 | 890 / 1,093 / 1,296 | 100% | 18 | 8 found, 5 shortlisted | 0 | A, 82,062 (B 79,445; C 76,669) | A, 82,062 (B 81,559) | A, 82,062 (B 6,321; B+C −4,495) | 7.4 | LiDAR |
| Almogàvers 100 (A100) | 2332512DF3823C | — | — | — | — | 0 in Catastro | **PENDING** (step 02): no usable roof found. The ICGC LiDAR (2021–2023) has building points on only 2% of the footprint, so the building is probably newer than the scan. Catastro also lists only shop 1,554 m² + storage 1,723 m² (2 floors, 1950) | | | | | | | | | — |
| Incubadora Almogàvers 165 | 2636210DF3823F (1) | 811.0 | 0 | 176 / 95.04 (540 neat) | 115,075 | 0 in Catastro | **PENDING** (step 05): Catastro lists no office floor area (storage 3,381 m², parking 1,080 m²), so there is no demand estimate yet. The roof result is shown on the website | | | | | | | | | LiDAR |

"Found" means Catastro plots within 100 m that were scored. "Shortlisted" means those that could take some of the
surplus (up to 5).

**Same in every scenario.** All six run offices use 99.9–100% of their solar themselves in low, base and high, so
the best option is **A** on every route and in every scenario. A battery (C) always loses about €5,300–5,400 NPV against A.
Guests (B) never beat A: there is at most 321 kWh a year to share.

**500 m search: none needed.** No office has solar left after its 100 m guests (data/run_all/needs_500m.json is
empty; file removed 4 Dec 2026). **Dropped (4 Dec 2026):** no 500 m / 1 km / 2 km search will be run or coded; only 100 m is searched. Wider ranges are available on request as a service (Spanish rules allow up to 5 km for solar up to 5 MW, RDL 7/2026).

### CEP9: before and after

Option B was **not missing**. site_data.json already had B on both legal runs, with CEP9's real split (host 0.30,
30 homes 0.30, Maria Espinalt 0.13, Can Felipa 0.13, fire station 0.14, `verified_fixed_coefficients`,
"CEP9, email from Cesar Ochoa, 27 Nov 2026"). The new legal-route check accepts it, so nothing was rerun. CEP9's
roof, demand and 58.32 kWp are unchanged. The only change is which legal run the website opens on.

| CEP9, legal route | Before (3 Dec v1 table / website default) | After |
|---|---|---|
| Run shown | "Legal, €25 fee" | **"Legal, no fee"** (`default_conn: legal_fee0`): CEP9 pays no manager fee |
| Best option | A, sell to the grid: NPV €19,952, payback 9.7 yr | **B, the community: NPV €27,444, payback 9.0 yr** |
| B with the €25 fee | €15,464 (shown as an alternative) | unchanged, still one click away |

The €27k at a €25 fee and €39k at €0 from the 27 Nov ROI could not be found in any file in this repo. The closest
record is the 2 Dec side run on CEP9's contract demand file, with B at €33,562 and no fee
(A160_INTEGRATION_2DEC.md). That run is not on the website.

### Flags

1. **Neat layouts at Smart 22@ and One Parc look low.** Their usable roof is speckled: LiDAR sees existing
   arrays, pergolas or other clutter as rough cells, and with panel detection off those stay obstacles. One Parc
   fits 64 neat panels against 264 (142.6 kWp, 154,676 kWh) with "fill the roof". Detection used only to clear
   existing panels in "empty" mode would turn those cells back into roof. That is a team decision, not made here.
2. **SA65:** no neat block fits (847 m² of the 1,271 m² roof reads as obstacles), so its main result is the
   540 W "fill" layout. The website opens on "fill" for SA65.
3. **ATRIUM:** Catastro has the four towers (5, 7, 9 and 12 floors) as one building. Each tower is read as its own
   roof and they are added together. The 1-floor podium (1,269 m²) counts as a terrace.
4. **Smart 22@:** two office plots. A third volume (plot 3448949, built 2023) has no use in Catastro yet and is
   left out.
5. **MediaTIC:** the map point is 1 m outside the plot; plot 2739621DF3823H is used.
6. **P180** now uses the roof treated as empty: 180 panels, 97.2 kWp, 131,290 kWh, from the approved empty-roof run
   of 3 Dec. Panel detection was on in that run. The 7 other offices are read with `--no-existing-check`.
7. **P180, demand rerun on the empty layout:** 99.9% on-site, 137 kWh surplus. Option A: NPV €80,171,
   payback 7.3 yr (it was €6,509 on the 14-panel free-roof layout).
8. **Legal route:** the members are the base scenario's 100 m shortlist, frozen for low and high (the host-first
   shares are frozen too). The wired route uses each scenario's own shortlist.

## Schools and sports centres as surplus hosts (3 Dec 2026)

Five municipal buildings are on the website as "School / Sports centre · surplus host candidate". The full detail is in
POBLENOU_SURPLUS_HOSTS_3DEC.md, section 4 (one table per building, 4 layouts each). All 5 are on LiDAR. Each has 4 layouts
(neat / fill × 540 W / 420 W), and the website opens on "Legal, no fee" (ASSUMPTION, CEP9 precedent). **Screening estimate:
synthetic demand, roof treated as empty, not measured.**

| Building | Main layout: panels / kWp | kWh a year | Used on site | Surplus kWh | Guests within 100 m | Best: legal, no fee | Best: legal, €25 fee | Best: wired |
|---|---|---:|---:|---:|---|---|---|---|
| CEM La Mar Bella | 1,156 / 624.24 (neat 540) | 855,713 | 18.1% | 700,487 | 0 | A −€148,201 | A −€148,201 | A −€148,201 |
| CEM Bogatell | 48 / 25.92 (neat 540) | 34,138 | 34.3% | 22,445 | 0 | A €475, 12.5 yr | A €475 | A €475 |
| Escola Bogatell | 316 / 170.64 (neat 540) | 216,691 | 32.5% | 146,256 | 9 found, 5 share | A −€17,726 | A −€17,726 | A −€17,726 |
| Escola Pere IV | 184 / 99.36 (neat 540) | 125,565 | 45.7% | 68,141 | 12 found, 5 share | **B €43,624, 9.1 yr** | A €19,312, 10.8 yr | A €19,312 |
| Escola La Mar Bella | 40 / 21.6 (**fill 540**: no neat block fits) | 26,417 | 95.0% | 1,319 | 90 found, 5 share | A €12,804, 8.3 yr | A €12,804 | A €12,804 |

**Superseded on 4 Dec 2026 by the table in "Sharing fixes" below.**

Sports centres: sports electricity use per m² unconfirmed (ASSUMPTION). The 500 m search for the two sports centres
(404 and 385 plots within 500 m) is not run. **Dropped (4 Dec 2026):** no 500 m / 1 km / 2 km search will be run or coded; only 100 m is searched. Wider ranges are available on request as a service (Spanish rules allow up to 5 km for solar up to 5 MW, RDL 7/2026).

## Sharing fixes (4 Dec 2026)

Full detail, before/after tables and the explanation are in POBLENOU_SURPLUS_HOSTS_3DEC.md, section 5.

1. **Edge-to-edge 100 m** (both routes, every building): CEM Bogatell finds the 2 buildings it missed (legal B
   €14,095, no fee). Offices find more buildings, but their money does not change.
2. **No 5-guest limit on the legal route**: guests are added best fit first until under 5% of the solar goes to the
   grid (ASSUMPTION), or the candidates run out. The wired route keeps its 5 closest. Escola Bogatell: B (no fee)
   −€35k → **+€69k**. The offices and Escola La Mar Bella already send under 5% to the grid, so they get no legal
   guests (their best option was already A).
3. **Why B lost at Escola Bogatell**: not an accounting error. Fixed shares gave the school the same 32.5% every
   hour, so it used 21,575 kWh less of its own solar, and the 5 guests' unused 82,017 kWh is credited on their own
   bills, not the owner's. Explained in one line on the Sharing tab.

**Fee members (fixed later on 4 Dec):** the €25 fee now counts round(flats × 0.4) members per estimated home building
(at least 1), matching the 40% join rate in the demand (ASSUMPTION). Before, it counted every flat. Escola Bogatell:
1,078 → 437 members (€26,950 → €10,925 a year); Escola Pere IV: 789 → 321. B on the €25 route improves (−€310,386 →
−€84,531 and −€232,170 → −€67,270) but A stays best there. No-fee results and the table below are unchanged.

Base scenario, main layout (synthetic demand, roofs treated as empty):

| Building (main layout) | Guests, legal / wired | kWh shared a year, legal / wired | Legal, no fee | Legal, €25 fee (ASSUMPTION) | Wired |
|---|---|---|---|---|---|
| Complex Esportiu Municipal La Mar Bella (neat 540) | 0 / 0 | 0 / 0 | A −€148,201, 16.1 yr | A −€148,201, 16.1 yr | A −€148,201, 16.1 yr |
| Complex Esportiu Municipal Bogatell (neat 540) | 2 / 2 | 22,342 / 21,751 | B €14,095, 8.6 yr | B €13,038, 8.8 yr | A €475, 12.5 yr |
| Escola Bogatell (neat 540) | 19 / 5 | 142,362 / 25,511 | B €69,446, 9.3 yr | A −€17,726, 14.0 yr | B −€16,657, 13.8 yr |
| Escola Pere IV (neat 540) | 28 / 5 | 66,423 / 49,312 | B €45,834, 9.0 yr | A €19,312, 10.8 yr | B €21,190, 11.2 yr |
| Escola La Mar Bella (fill 540) | 0 / 5 | 0 / 1,267 | A €12,804, 8.3 yr | A €12,804, 8.3 yr | A €12,804, 8.3 yr |
| Sancho de Ávila 65 (SA65) (fill 540) | 0 / 0 | 0 / 0 | A €12,709, 7.9 yr | A €12,709, 7.9 yr | A €12,709, 7.9 yr |
| Pallars 180 (P180) (neat 540) | 0 / 5 | 0 / 137 | A €80,171, 7.3 yr | A €80,171, 7.3 yr | A €80,171, 7.3 yr |
| ATRIUM 22@ Business Park (neat 540) | 0 / 5 | 0 / 322 | A €192,324, 8.3 yr | A €192,324, 8.3 yr | A €192,324, 8.3 yr |
| Smart 22@ (neat 540) | 0 / 0 | 0 / 0 | A €19,999, 8.5 yr | A €19,999, 8.5 yr | A €19,999, 8.5 yr |
| One Parc Central (neat 540) | 0 / 0 | 0 / 0 | A €18,554, 8.6 yr | A €18,554, 8.6 yr | A €18,554, 8.6 yr |
| MediaTIC (neat 540) | 0 / 5 | 0 / 18 | A €82,062, 7.4 yr | A €82,062, 7.4 yr | A €82,062, 7.4 yr |

## Commands (PowerShell, from Pipeline\)

```powershell
py run_all_properties.py --only sa65 p180 atrium_22 smart22 one_parc mediatic a100 incubadora_165
py run_all_properties.py --only cem_marbella cem_bogatell esc_bogatell esc_pereiv esc_marbella --from-step 2 --layouts all
py run_all_properties.py --only cem_marbella cem_bogatell esc_bogatell esc_pereiv esc_marbella --from-step 7 --layouts all
py run_all_properties.py --only sa65 p180 atrium_22 smart22 one_parc mediatic --from-step 7
```

`--from-step 7` reuses steps 04-06 and reruns the neighbours and everything after (4 Dec 2026: 32 min for all).
`--routes legal` reruns only the legal route (7 min for all).

`--layouts all` runs steps 04–08 for the 4 layouts (neat / fill × 540 W / 420 W); a layout already on disk is reused
unless named. `--layouts 540_neat` reruns only that one.

`run_all_properties.py` reads `examples\properties.json` (Catastro plots per building) and
`UI\data\candidate_offices.json` (name, address, pin). It writes every command it runs to
`data\run_all\<id>\commands.txt`, a log to `data\run_all\<id>\log.txt`, and a summary to
`data\run_all\status.json`. To add a building: add it to both files, then run
`py run_all_properties.py --only <id>`. `--from-step 4` reuses the roofs already read.

For one building (SA65) the runner runs:

```powershell
py -m step02_pv_capacity.read_roof --lat 41.39984 --lon 2.1905819 --footprint data/roof/sa65_footprint.geojson --name sa65 --out data/roof/sa65 --panel-wp 540 --roof-state empty --no-existing-check
py -m step03_simulate_generation.shade_yield --lat 41.39984 --lon 2.1905819 --footprint data/roof/sa65_footprint.geojson --usable data/roof/sa65_usable.geojson --panel cep9_540 --compare-wp 420,540 --layout neat --orient eastwest --name sa65 --out data/pv/sa65_blocks
py -m step05_forecast_demand.office_demand
py -m step04_read_host_demand.research_solar_replay --solar data/pv/sa65_blocks_hourly_540_max.csv --dataset ../Datasets/synthetic/offices_pseudo_demand_bcn_2025/offices_hourly_demand_scenarios.csv --building-id SA65 --dest data/research/sa65_2025_replay --case "Sancho de Ávila 65 (SA65) screening office; synthetic demand, hypothetical panels"
py -m step04_read_host_demand.host_table --solar data/research/sa65_2025_replay/hypothetical_solar_2025_replay.csv --host-kind office --building-id SA65 --dataset ../Datasets/synthetic/offices_pseudo_demand_bcn_2025/offices_hourly_demand_scenarios.csv --dataset-id SA65 --dataset-scenario base --allow-ineligible-demand --out data/host/sa65_base      (and low, high)
py -m step06_prices_and_battery.replay_prices --host-dir data/host/sa65_base --out data/prices/sa65_2025
py -m step07_share_energy.candidates --host-dir data/host/sa65_base --lat 41.399551 --lon 2.1909519 --host-refcat 2436212DF3823E --catastro-cache data/neighbours/catastro_cache.json --dataset ../Datasets/synthetic/offices_pseudo_demand_bcn_2025/offices_hourly_demand_scenarios.csv --dataset-scenario base --allow-ineligible-demand --out data/neighbours/sa65_base      (and low, high)
py -m step06_prices_and_battery.battery_size --host-dir data/host/sa65_base --prices-dir data/prices/sa65_2025 --compare-types --out data/battery/sa65_base      (and low, high)
py -m step07_share_energy.fixed_shares --host-dir data/host/sa65_base --neighbours-dir data/neighbours/sa65_base --prices-dir data/prices/sa65_2025 --rule host_first --out data/sharing/sa65_base_fixed
py -m step07_share_energy.fixed_shares --host-dir data/host/sa65_low --neighbours-dir data/neighbours/sa65_base --prices-dir data/prices/sa65_2025 --shares-from data/sharing/sa65_base_fixed/fixed_share_summary.json --out data/sharing/sa65_low_fixed      (and high)
py -m step07_share_energy.battery_agent --host-dir data/host/sa65_base --neighbours-dir data/neighbours/sa65_base --prices-dir data/prices/sa65_2025 --out data/sharing/sa65_base      (and low, high)
py -m step08_compare_investment.roi --host-dir data/host/sa65_base --battery-dir data/battery/sa65_base --prices-dir data/prices/sa65_2025 --kwp 18.36 --match-dir data/neighbours/sa65_base --sharing-dir data/sharing/sa65_base_fixed --connection legal --out data/roi/sa65_base_legal      (also --manager-fee-eur-per-member 0 -> _legal_fee0; --sharing-dir data/sharing/sa65_base --connection wired -> _wired; low, high)
py -m step09_publish_report.export_owner_data --id sa65 ... --yield data/pv/sa65_blocks_yield.json --footprints step01_select_host/cases/sa65_map.geojson --usable data/roof/sa65_usable.geojson --terraces-m2 0.0 --treated-empty --main-option max
py -m step09_publish_report.update_roi --case sa65 --scenarios low base high --default-scenario base --building sa65 --text data/run_all/sa65/site_text.json
```

Checks:

```powershell
py -m pytest -q                       # 279 passed
py ..\UI\tests\candidates_smoke.py    # desktop and mobile passed
py ..\UI\tests\research_smoke.py      # desktop and mobile passed
```
