# Step 09: Publish report

**Question this step answers:** how do we show the results so anyone can check them?

`export_site_data.py` collects the outputs of steps 03 to 09 and `Project Notes/references/SOURCES.md` into one file, `UI/data/site_data.json`, which the website in [`../../UI/`](../../UI/) reads. Every headline number in it carries a label: *measured* (real prices or meters), *modelled* (computed by the pipeline) or *assumption* (a value we chose), and where it comes from.

The website shows the **CEP9 Institut (Institut Quatre Cantons, Poblenou)**. To rebuild it, run from `Pipeline\` (steps 01-03 need internet and the LiDAR sheets 433583 and 433584; the rest runs offline):

```
python -m step03_simulate_generation.shade_yield --lat 41.404361 --lon 2.2 --laz-dir data\lidar --usable data\roof\cep9_yellow_usable.geojson --panel cep9_540 --max-panels 108 --out data\pv\cep9_institut
python -m step03_simulate_generation.scale_panels --yield data\pv\cep9_institut_yield.json --hourly data\pv\cep9_institut_hourly.csv --panels 108 --out data\pv\cep9_institut_108
python -m step04_read_host_demand.host_table --solar data\pv\cep9_institut_108_hourly.csv --host-kind school --host-floor-m2 1811.7 --building-id cep9 --out data\host\cep9
python -m step06_prices_and_battery.battery_size --host-dir data\host\cep9 --compare-types --out data\battery\cep9
python -m step07_share_energy.candidates --host-dir data\host\cep9 --lat 41.404361 --lon 2.2 --candidates-csv examples\cep9_members.csv --max-distance 2000 --join-rate 1 --out data\neighbours\cep9
python -m step07_share_energy.battery_agent --host-dir data\host\cep9 --neighbours-dir data\neighbours\cep9 --prices-dir data\prices --out data\sharing\cep9
python -m step07_share_energy.agreed_shares --host-dir data\host\cep9 --neighbours-dir data\neighbours\cep9 --shares host=0.30,maria_espinalt=0.13,can_felipa=0.13,bombers_llevant=0.14,homes_30=0.30 --guest-price 0 --out data\agreed\cep9
python -m step07_share_energy.fixed_shares --host-dir data\host\cep9 --neighbours-dir data\neighbours\cep9 --prices-dir data\prices --shares host=0.30,maria_espinalt=0.13,can_felipa=0.13,bombers_llevant=0.14,homes_30=0.30 --shares-source "CEP9, email from Cesar Ochoa, 27 Nov 2026" --out data\sharing\cep9_fixed
python -m step08_compare_investment.investment --sharing-dir data\sharing\cep9 --kwp 58.32 --out data\investment\cep9
python -m step08_compare_investment.roi --host-dir data\host\cep9 --battery-dir data\battery\cep9 --match-dir data\neighbours\cep9 --sharing-dir data\sharing\cep9_fixed --agreed-dir data\agreed\cep9 --prices-dir data\prices --kwp 58.32 --connection legal --out data\roi\cep9_legal
python -m step08_compare_investment.roi --host-dir data\host\cep9 --battery-dir data\battery\cep9 --match-dir data\neighbours\cep9 --sharing-dir data\sharing\cep9 --agreed-dir data\agreed\cep9 --prices-dir data\prices --kwp 58.32 --connection wired --out data\roi\cep9_wired
python -m step09_publish_report.export_site_data --name cep9 --yield data\pv\cep9_institut_108_yield.json --roof-yield data\pv\cep9_institut_yield.json --label "CEP9, Institut Quatre Cantons roof, Poblenou" --host-label "Institut Quatre Cantons" --host-short "the Institut" --host-kind school --max-distance 2000 --lat 41.404361 --lon 2.2 --note "..." --reach-note "..." --host-use-note "..." --actual examples\cep9_actual.json
```

Why these values (all ASSUMPTIONS unless marked):
- **Only the Institut roof (yellow).** All 108 panels are on the Institut Quatre Cantons; the Escola Pere IV next door (red) is **not part of CEP9** [CEP9, email from CÃ©sar Ochoa, 27 Nov 2026]. The two-roof run is kept only as an extra case, "what if the school next door joined" (`data\pv\cep9_v2`, `data\host\cep9_both`).
- `--panel cep9_540 --max-panels 108`: the real panel and count [CEP9 tender]. Our layout rule (south-facing rows spaced for no shade at a 25Â° sun) fits only **85 panels** on that roof (577 mÂ² usable, with the 4 look-alike rectangles as obstacles); the real plant is East-West "Delta Wing", back to back [CEP9, 27 Nov 2026]. `scale_panels` multiplies the 85-panel hourly output by 108/85 (**ASSUMPTION**: same yield per panel): **58.32 kWp, 77,404 kWh a year**, against about 73,750 reported [CEP9 presentation] (+5.0%). The later steps use `--kwp 58.32`. The roof section of the website still draws our 85 panels (`--roof-yield`). Before the rebuild, refresh the "Actual" blocks from the roof reading: `python -c "from step09_publish_report.update_roof import refresh_actual_blocks; refresh_actual_blocks('examples/cep9_actual.json', 'data/roof/cep9_yellow_existing_panels.geojson', 'yellow', roof_json='data/roof/cep9_yellow.json')"`.
- `--host-floor-m2 1811.7`: x 60 kWh/m2 = 108,700 kWh a year, the 2018 average of Barcelona's municipal institutes [Consums EnergÃ¨tics Edificis 2008-2018]. (Catastro's 3 floors x 1,422.5 m2 x 60 kWh/m2 would give 256,000.)
- `examples\cep9_members.csv`: the real CEP9 members [CEP9 presentation]; yearly use = 2018 average of that building type [Consums EnergÃ¨tics Edificis 2008-2018], homes by our step 05 rule; positions from step 01 (`step01_select_host/cases/cep9.json`), distances edge to edge from the Institut's outline (Can Felipa 10 m, fire station 83 m, Maria Espinalt 258 m); the 30 homes' location is private.
- `agreed_shares --shares`: CEP9's **real fixed split**: Institut (host) 0.30, Maria Espinalt 0.13, Can Felipa 0.13, fire station 0.14, 30 homes 0.30 [CEP9, 27 Nov 2026], power given for free (`--guest-price 0`). It replaces our earlier guess (host 0.30, homes 0.232, the rest equal). Step 08's `roi.py --agreed-dir` shows it as the reference row "CEP9 real terms".
- `--lat 41.404361 --lon 2.2`: the Institut's own point (step 01, `cases/cep9.json`). Until 27 Nov 2026 the commands used 41.40458605, 2.20067448, which is the Escola Pere IV point.
- `--max-distance 2000`: CEP9's own 2 km radius [CEP9 presentation; 2 km / 5 km now, CEP9, 27 Nov 2026], instead of the tool's 100 m.
- **Rebuilt on 27 Nov 2026** with the commands above, plus `python -m step06_prices_and_battery.price_model`, the no-fee legal run (`roi ... --manager-fee-eur-per-member 0 --out data\roi\cep9_legal_fee0`) and `optimise --mode legal --out data\match\cep9_legal`. The export took `--property data\host\cep9_yellow.json --property examples\a160_building.json`, the notes in the warnings banner, and then the roof section was redrawn on the Institut outline:
  `python -c "from step09_publish_report.update_roof import update_roof; update_roof('data/pv/cep9_institut_yield.json', 'examples/cep9_actual.json', chosen='max', label='CEP9, Institut Quatre Cantons roof', footprints='step01_select_host/cases/cep9_map.geojson', usable=['data/roof/cep9_yellow_usable.geojson'])"`
- **Rebuilt on 8 Dec 2026 with the real East-West plant** (research-checks Task 2): step 03 on blocks B, C and D only (`data/roof/cep9_real_bcd_usable.geojson`, the traced blocks of `data/roof/cep9_real_blocks_reference.geojson` + 0.3 m, ASSUMPTION), `shade_yield --usable data/roof/cep9_real_bcd_usable.geojson --panel cep9_540 --max-panels 108 --orient eastwest --placement legacy --compare-wp 540 --out data/pv/cep9_real_bcd` (107 panels fit; one is left out by the shade rule), `scale_panels ... --panels 108 --out data/pv/cep9_real_bcd_108` (ASSUMPTION: the 108th panel yields like the average one): 58.32 kWp, 72,398 kWh a year (reported 73,750, -1.8%). Then host_table, battery_size, battery_agent, agreed_shares, fixed_shares (CEP9 split and `--rule host_first_hourly --host-kind school --out data/sharing/cep9_hourly`), investment, roi (`cep9_legal_fee0` with `--manager-fee-eur-per-member 0`, `cep9_wired`, `cep9_legal_hourly`) as above. `candidates` now refuses 2,000 m (100 m cap), so the existing `data/neighbours/cep9` (fixed CEP9 members, unchanged demand) was kept. export_site_data was written to a temporary file and only its money, sharing and ROI blocks (agreed, battery, days, facts except usable_m2, forecast_test, host, money, roi, sharing) were copied into site_data.json; then `update_roi --name cep9 --text examples/cep9_site_text.json --roi-dir data/roi/cep9_legal_fee0 --roi-dir data/roi/cep9_wired --roi-dir data/roi/cep9_legal_hourly` (without --roi-dir it drops legal_fee0) and `export_hourly --only cep9`.
- **Match rerun on 12 Dec 2026** ("Which neighbours should share?", was still the 85-panel run, 77,405 kWh): step 07 `optimise` for wired and legal on `data/host/cep9` (the real 108 panels, 72,398 kWh) with the 27 Nov flags (`--candidates-csv examples/cep9_members.csv`, reach 2,000 m, lat 41.404361, lon 2.2) into `data/match/cep9_wired` and `data/match/cep9_legal`. The CLI now refuses a reach over 100 m, so `optimise.run` was called directly with 2,000 m, the same way `optimise.main` calls it. Then `python -m step09_publish_report.refresh_match --name cep9`, which writes only the `match` block of site_data.json.
- **New section "25-year return" (step 08):** the owner's money over 25 years for A grid, B neighbours, C battery, B+C, and CEP9's real terms. It has a choice of how the guests are linked (legal with a â‚¬25 fee, legal with no fee, wired), a discount-rate slider (the page re-discounts the yearly cash that `roi.py` wrote, with the same formula), a table, the break-evens and the "what moves the answer" table. It reads the `roi` block of `site_data.json`.
- **Building cards for all 5 worked examples (12 Dec 2026).** Step 01 records for Escola Pere IV, Escola Bogatell and Pallars 180 (P180) (`python -m step01_select_host.find_building "<address>, Barcelona" --laz-dir data\lidar --out data\step01\<id>_building.json`), then only `step01.properties` rewritten: `python -m step09_publish_report.refresh_properties --property cep9=data\host\cep9_yellow.json --property a160=examples\a160_building.json --property esc_pereiv=data\step01\esc_pereiv_building.json --property esc_bogatell=data\step01\esc_bogatell_building.json --property p180=data\step01\p180_building.json`. A full export takes the same `--property id=path` values; the id is the building's id in `UI/data/buildings.json`.


It needs these folders from the earlier steps: `data\host\<name>` (04), `data\prices` (06), `data\battery\<name>` (06), `data\neighbours\<name>` (07), `data\sharing\<name>` (08), `data\investment\<name>` (09).

What the website shows: the roof and its monthly solar, spare solar for every hour of the year, the buildings within 100 m and their daily use, real hourly prices and the forecast test, the battery sizes and types with an example day run by the battery agent, and the owner's money with a **guest-discount slider** (default 10%, team decision 15 Nov 2026). How to view and publish it: [`UI/README.md`](../../UI/README.md).

## Hourly charts of the worked examples: `export_hourly.py` (6 Dec 2026)

```powershell
cd Pipeline
py -m step09_publish_report.export_hourly
```

For every building with `"showcase": true` in `examples/properties.json`, writes `UI/data/hourly/<id>.json` (8,760 hours: production, low/base/high host demand and spare = max(production - demand, 0), 0.1 kWh, from the step 04 host tables; no new simulation) and adds `hourly` / `hourly_missing` to its entry in `UI/data/buildings.json`. The Sharing tab loads the file only when it is opened. Main layout and default schedule only; CEP9 is the actual case study (base only, 2023 calendar). A building without step 04 host tables is listed as "Not run yet". Since 7 Dec 2026 it also writes `hourly_shared_kwh` and `hourly_host_used_kwh` from the building's step 7 result (default route and partners, low/base/high), worked out again with step 7's `flows()` and checked against step 7's yearly kWh; a step 7 result from before 4 Dec (no hourly coefficients, no top-5 rule, export price not 0.05) is left out and the chart says "Sharing not rerun yet". `run_all_properties.py` runs it at the end.

## Sharing and investment for any case: `update_roi.py` (2 Dec 2026)

The owner view (`UI/owner.js`) no longer has CEP9's wording in its code. Each case's sentences are in a small
text file (`examples/cep9_site_text.json`, `examples/a160_site_text.json`: heading, share label, members note,
small print, the hypothetical-size label, the scenario note). `{members}`, `{kwp}`, `{scenario}`,
`{shared_used_share}` and `{guest_terms}` are filled in by the page from the data.

```
python -m step09_publish_report.update_roi --name cep9 --text examples\cep9_site_text.json
python -m step09_publish_report.update_roi --case a160 --scenarios low base high --default-scenario base --building a160 --text examples\a160_site_text.json
```

- `--name` (a case already in `site_data.json`): replaces only its `roi` block, `roi_allocation_verified` and `text`.
- `--case` (a case with demand scenarios): writes `UI/data/<case>_case.json` with one block per scenario
  (fixed-share result, facts, ROI per route, the allocation check) and the member list, and sets the building's
  `full` in `UI/data/buildings.json`. It reads `data/host/<case>_<s>`, `data/neighbours/<case>_<s>`,
  `data/sharing/<case>_<s>_fixed`, `data/sharing/<case>_<s>` and `data/roi/<case>_<s>_<run>`; the commands that make
  them are in [`Project Notes/references/A160_INTEGRATION_2DEC.md`](../../Project Notes/references/A160_INTEGRATION_2DEC.md).
- Every scenario's investment tab is shown only if each route uses the sharing it allows (legal: fixed shares,
  sourced or the labelled host-first ASSUMPTION; wired: the battery agent).
- `export_owner_data.py` keeps a building's `full` file when it reruns the roof only.

Still to add: a 3D view (V1's ArcGIS map is in the V1 repository).


