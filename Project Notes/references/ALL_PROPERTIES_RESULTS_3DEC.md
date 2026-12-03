# All properties: roof, sharing and investment results (3 Dec 2026)

Screening results for every property on the owner website (UI/index.html). CEP9 and A160 are shown **as they
are now** (not recalculated). P180 is the first of the 8 catalogue offices run through steps 01–09; the other 7
are waiting for the team's OK.

**Every office number is a screening estimate: synthetic demand, hypothetical panels, not measured.**

## Results table

25-year NPV at 5% discount, typical-year prices, costs.csv as it is. "Legal" = fixed shares (host-first rule,
ASSUMPTION), €25 manager fee per member, no battery + neighbours (B+C). "Wired" = own cables, battery_agent
matching, B+C allowed. Options: A = panels only (own use, surplus to grid); B = + neighbours; C = + battery.

| | CEP9 (as now) | A160 (as now) | P180 |
|---|---|---|---|
| Role | real energy community (school) | screening office, synthetic | screening office, synthetic |
| Catastro ref | 3241428DF3834A (yellow roof) | 2635601DF3823F | 2936566DF3823F |
| Footprint m² (Catastro) | 1,081.5 (yellow roof) | 1,718.3 | 1,581.8 |
| Usable m² (step 02) | 896.8 (roof treated as empty) | 1,324.2 | **182.2** free roof (755.5 if treated as empty, HYPOTHETICAL) |
| Existing PV | yes, real plant: 108 × 540 W (58.32 kWp) since 2021 | yes, size unknown; **not detected, roof treated as empty** | **yes, detected: 180 panels, 535.3 m²** (kept separate, output never added) |
| Panels / kWp, 540 W neat | 128 / 69.12 | 372 / 200.88 | **14 / 7.56** (empty roof: 180 / 97.2, HYPOTHETICAL) |
| kWh a year (kWh/kWp) | 84,894 (1,228) | 233,865 (1,164) | **10,367 (1,371)** (empty roof: 131,290) |
| Office floor m² | — (school, 1,811.7 m² used for demand) | — (no floor-area model: GoiEner-fitted scenarios) | 9,351 (Catastro OFICINA units, floors 0–7) |
| Demand low / base / high, kWh/yr | 108,702 (one value: municipal institutes 60 kWh/m²) | 521,650 / 865,279 / 1,395,900 | 738,729 / 907,047 / 1,075,365 (79 / 97 / 115 kWh/m², EMAS) |
| On-site solar share (base) | 55.9% (of the real 58.32 kWp) | 94.9% | **100%** (surplus 0 kWh in every scenario) |
| Guests within 100 m | 2 (Can Felipa 10 m, Bombers 83 m; fixed member list) | 0 (fixed member list) | 57 Catastro plots scored, **0 shortlisted** (no surplus) |
| Guests within 500 m | 3 + 30 homes (location private; fixed member list) | 3 (NH hotel 105 m, Granada 95 homes 199 m, ITAEB 235 m) | 887 Catastro plots counted, not scored (see flags) |
| Best option, NPV € — legal (base) | A, 19,952 (B with no fee: 27,444) | A, 94,699 | **A, 6,509** (C: 1,095) |
| Best option, NPV € — wired (base) | A, 19,952 (B+C: −56,134) | A, 94,699 (B+C: −35,166) | **A, 6,509** (no B, no B+C: no guests) |
| Simple payback (option A) | 9.7 yr | 8.9 yr | **7.2 yr** |
| Roof source | LiDAR (ICGC 2021–2023) | LiDAR (sheet 432583) | **LiDAR (sheet 432583)** |
| Flags | ROI uses the real 58.32 kWp, not our 69.12 kWp layout; demand is a benchmark, not the meter | demand synthetic; roof treated as empty although it has panels | see below |

P180 results are the same in low, base and high: the office uses every kWh of the 7.56 kWp, so demand doesn't
change anything. Legal and wired are also identical, because without surplus nobody can be a guest.

### P180 flags

1. **Only 14 new panels fit.** The existing array (≈180 panels, 535 m²) takes most of the main roof. A further
   507 m² of roof sits more than 7 m below the main roof (a furnished terrace and a green roof). The pipeline
   leaves lower roofs out by default, so new panels get 182 m². Whether the terraces could take panels is a
   question for the owner (Conren Tramway).
2. **Sanity check:** with the roof treated as empty, the layout gives 180 panels, the same as the count detected
   on the photo. That suggests the existing array uses roughly the roof we would use.
3. **No sharing case.** 10,367 kWh/yr against at least 738,729 kWh/yr of office demand (1.4%): no surplus, so no
   guest, no battery (C loses €5,400 against A) and no B+C. P180 is a self-consumption roof only.
4. **500 m search was not run in full.** Scoring all 887 plots within 500 m means one Catastro request per plot, an
   estimated ~55 min, which is over the 30-minute limit. It can't change the result: guests share only the surplus,
   and the surplus is 0. The legal route therefore reuses the 100 m neighbour files (0 guests). The full search is
   waiting for an OK (WARNING below).
5. Demand: EMAS benchmark of another organisation's offices × Catastro office floor (the owner's site says
   ≈9,700 m², 4% more). Synthetic, `energy_sharing_eligible = false`, all runs use `--allow-ineligible-demand`.
6. The website labels the result "Office · screening candidate" with the "screening estimate: synthetic demand,
   hypothetical panels, not measured" warning. The roof tab has a "Free roof only / Treated as empty" switch;
   "Treated as empty" is marked HYPOTHETICAL and its kWh is never added to the free-roof result.

## Commands (PowerShell, from Pipeline\)

```powershell
# 1a  footprint, check picture, roof readings (existing panels kept; roof treated as empty)
py -m step01_select_host.find_building --lat 41.40027897 --lon 2.19680451 --laz-dir data\lidar --out data\host\p180
py -m step01_select_host.preview_footprint --geojson data\host\p180.geojson --lat 41.40027897 --lon 2.19680451 --title "P180 footprint check" --out data\host\p180_footprint_check.png
py -m step02_pv_capacity.read_roof --lat 41.40027897 --lon 2.19680451 --out data\roof\p180 --name p180 --panel-wp 540 --roof-state existing *> data\roof\p180_step02.log
py -m step02_pv_capacity.read_roof --lat 41.40027897 --lon 2.19680451 --out data\roof\p180_empty --name p180_empty --panel-wp 540 --roof-state empty *> data\roof\p180_empty_step02.log

# 1b  block-first layouts + PVGIS yield (540 W neat is the main option)
py -m step03_simulate_generation.shade_yield --lat 41.40027897 --lon 2.19680451 --usable data\roof\p180_usable.geojson --panel cep9_540 --compare-wp 420,540 --layout neat --orient eastwest --name p180 --out data\pv\p180_blocks *> data\pv\p180_step03.log
py -m step03_simulate_generation.shade_yield --lat 41.40027897 --lon 2.19680451 --usable data\roof\p180_empty_usable.geojson --panel cep9_540 --compare-wp 420,540 --layout neat --orient eastwest --name p180_empty --out data\pv\p180_empty_blocks *> data\pv\p180_empty_step03.log

# 1c  synthetic office demand, 2025 replay, host table
py -m step05_forecast_demand.office_demand
$ds = "..\Datasets\synthetic\offices_pseudo_demand_bcn_2025\offices_hourly_demand_scenarios.csv"
py -m step06_prices_and_battery.research_solar_replay --solar data\pv\p180_blocks_hourly_540_neat.csv --out data\research\p180_2025_replay
foreach ($s in "low","base","high") { py -m step04_read_host_demand.host_table --solar data\research\p180_2025_replay\hypothetical_solar_2025_replay.csv --host-kind office --building-id P180 --dataset $ds --dataset-id P180 --dataset-scenario $s --allow-ineligible-demand --out data\host\p180_$s }
py -m step06_prices_and_battery.replay_prices --host-dir data\host\p180_base --out data\prices\p180_2025

# 1d  neighbours (100 m), battery, sharing
foreach ($s in "low","base","high") { py -m step07_share_energy.candidates --host-dir data\host\p180_$s --lat 41.40027897 --lon 2.19680451 --host-refcat 2936566DF3823F --catastro-cache data\neighbours\p180_catastro_cache.json --dataset $ds --dataset-scenario $s --allow-ineligible-demand --out data\neighbours\p180_${s}_wired }
foreach ($s in "low","base","high") { Copy-Item -Recurse data\neighbours\p180_${s}_wired data\neighbours\p180_$s }
foreach ($s in "low","base","high") { py -m step06_prices_and_battery.battery_size --host-dir data\host\p180_$s --prices-dir data\prices\p180_2025 --compare-types --out data\battery\p180_$s }
py -m step07_share_energy.fixed_shares --host-dir data\host\p180_base --neighbours-dir data\neighbours\p180_base --prices-dir data\prices\p180_2025 --rule host_first --out data\sharing\p180_base_fixed
foreach ($s in "low","high") { py -m step07_share_energy.fixed_shares --host-dir data\host\p180_$s --neighbours-dir data\neighbours\p180_$s --prices-dir data\prices\p180_2025 --shares-from data\sharing\p180_base_fixed\fixed_share_summary.json --out data\sharing\p180_${s}_fixed }
foreach ($s in "low","base","high") { py -m step07_share_energy.battery_agent --host-dir data\host\p180_$s --neighbours-dir data\neighbours\p180_$s --prices-dir data\prices\p180_2025 --out data\sharing\p180_$s }

# 1e  25-year ROI, both routes
foreach ($s in "low","base","high") {
  $c = @("--host-dir","data\host\p180_$s","--battery-dir","data\battery\p180_$s","--match-dir","data\neighbours\p180_$s","--prices-dir","data\prices\p180_2025","--kwp","7.56")
  py -m step08_compare_investment.roi @c --sharing-dir data\sharing\p180_${s}_fixed --connection legal --out data\roi\p180_${s}_legal
  py -m step08_compare_investment.roi @c --sharing-dir data\sharing\p180_${s}_fixed --connection legal --manager-fee-eur-per-member 0 --out data\roi\p180_${s}_legal_fee0
  py -m step08_compare_investment.roi @c --sharing-dir data\sharing\p180_$s --connection wired --out data\roi\p180_${s}_wired
}

# 1f  website
py -m step01_select_host.cases --map p180
py -m step09_publish_report.export_owner_data --id p180 --name "Pallars 180 (P180)" --address "Carrer de Pallars 180, Barcelona" --kind "Office · screening candidate" --lat 41.40027897 --lon 2.19680451 --yield data\pv\p180_blocks_yield.json --footprints step01_select_host\cases\p180_map.geojson --usable data\roof\p180_usable.geojson --roof-json data\roof\p180.json --empty-yield data\pv\p180_empty_blocks_yield.json --empty-usable data\roof\p180_empty_usable.geojson --case p180 --note "Screening estimate: synthetic demand, hypothetical panels, not measured. New panels go only on the free roof; the array already on the roof is kept separate and its output is never added."
py -m step09_publish_report.update_roi --case p180 --scenarios low base high --default-scenario base --building p180 --text examples\p180_site_text.json
py ..\UI\tests\candidates_smoke.py
py ..\UI\tests\research_smoke.py
py -m pytest -q
```

The step 02/03 outputs are in the logs named on each line.

## WARNING: FULL 500 M NEIGHBOUR SEARCH FOR P180 ≈ 55 MINUTES (887 CATASTRO PLOTS). NOT RUN; WAITING FOR AN OK.

```powershell
foreach ($s in "low","base","high") { py -m step07_share_energy.candidates --host-dir data\host\p180_$s --lat 41.40027897 --lon 2.19680451 --host-refcat 2936566DF3823F --legal-mode --catastro-cache data\neighbours\p180_catastro_cache.json --dataset $ds --dataset-scenario $s --allow-ineligible-demand --out data\neighbours\p180_${s}_legal }
```

Only the first scenario is slow (the cache is shared). It won't change P180 (surplus 0), but it would apply to
any office that does have a surplus.
