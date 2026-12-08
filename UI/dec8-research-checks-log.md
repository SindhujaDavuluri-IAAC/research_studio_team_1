# Research page checks, 8 Dec 2026 (branch `dec8-research-checks`)

Goal: clear the Research page's "Check" and "review required" items. One commit per task; nothing pushed.
Labels: modelled = our pipeline; measured = reported by CEP9; ASSUMPTION = no source (also in SOURCES.md).

## Task 1. ROI "review required" banner (1d34584)
- `roi.py` now records the kWh option B was paid for (`sharing_kwh`, new field). Step 09 writes `roi_sharing_check`
  (new field: per route, ROI kWh vs the website's sharing kWh, 1% tolerance).
- `app.js` drops the caution only when `roi_allocation_verified` is true and every route matches; otherwise it keeps
  it and lists the mismatched routes in the console. ROI numbers were not touched.
- `research_smoke.py` prints each pair and fails on a mismatch.
- Before Task 2 all three routes failed (the 27 Nov runs had no kWh recorded). After Task 2, all match exactly:
  legal_fee0 64,473 = agreed 64,473; wired 71,347 = sharing 71,347; legal_hourly 66,718 = agreed_hourly 66,718.
  The page now says "Allocation checked against the sharing results on 2026-12-08."

## Task 2. CEP9 money from the real East-West plant (8cc929e)
- `cep9_owner.json` had no modelled hourly run of the real plant (its 73,750 kWh is CEP9's reported figure), so steps
  03-08 were rerun: East-West 540 W on blocks B, C and D only (+0.3 m margin, ASSUMPTION). 107 panels fit (one left out
  by the shade rule), scaled to 108 (ASSUMPTION). CEP9 fixed facts unchanged (108 panels, 58.32 kWp, 30/13/13/14/30).
- `candidates` now refuses CEP9's 2 km radius (100 m cap), so the existing `data/neighbours/cep9` was kept
  (same members and demand). Then both exporters (site_data blocks; `export_hourly --only cep9`). About 2.5 minutes.
- Banner 3 ("money sections still use the old run") removed.

| CEP9 (modelled) | Old | New |
|---|---|---|
| Yearly kWh (reported 73,750) | 77,404 | 72,398 (-1.8% vs reported) |
| Used with neighbours, CEP9 split / hourly / wired | 87.6% / 91.6% / 98.0% | 89.1% / 92.2% / 98.5% |
| Owner EUR/yr (legal_fee0, option B, year 1 net of upkeep) | 6,953 | 6,484 |
| Discounted payback B: legal_fee0 / legal_hourly / wired | 14 / 12 y / never | 16 / 14 y / never |

## Task 3. Step 01 gaps (1246f14)
- a. Outlines for Maria Espinalt (1,278.5 m2), the Llevant fire station (949.1 m2) and Institut ITAEB (869.2 m2) traced
  from LiDAR (points > 6 m), saved as `step01_select_host/cases/<id>_outline.geojson`. **Still failing:** the fire
  station is cut off (LiDAR sheet 432584 not downloaded; 92% of the plot covered).
- b. The card shows the typed and the Catastro address when they differ (`typed_address`, new field).
  A160: Almogàvers 160 / CL ALMOGAVERS 154; CEP9: Camí Antic de València 37-39 / CL BATISTA 1. Gap: "Resolved: both shown".
- c. Heritage: the Open Data BCN catalogue (CKAN: WMS, DGN, SHP). The SHP polygons have geometry and a level but no
  cadastral reference, so `heritage.py` flags by overlap (refcat first if a layer has one); `heritage_level` is new.
  Converted to `data/heritage/bcn_patrimoni.geojson`; `--heritage` takes it.
  Results: 5 showcase buildings not protected; CEP9 members: Can Felipa **protected, level C** (bé d'interès
  urbanístic, old Cotex factory); Maria Espinalt, fire station not; A160 guests (ITAEB, NH, Ciutat Granada 95) not.
- d. All Catastro buildings on a plot are stored (`plot_buildings`) and listed under "Other buildings on this plot".
  **Not exercised on real data:** Smart 22@, ATRIUM 22@, One Parc and the 45 largest plots around ATRIUM each have
  one Catastro building (several roofs come as building parts). Covered by an offline test.
- e/f. `check_floors.py` (14 buildings, 1 m 24 s; ASSUMPTION 3.0-3.5 m a floor). No showcase building flagged.
  Floors flagged: ATRIUM 22@ (12 floors, 50 m), Incubadora 165 (3, 20 m), SA65 (7, 30.4 m), CEM La Mar Bella
  (1, 11.6 m, a sports hall). Steep but passes the 30% rule: One Parc (30% flat, median 16.8°). Output in
  `Pipeline/data/step01_check_floors.json`. Gap texts updated in `known_gaps.json`.

## Task 4. GoiEner column names (52807dc)
- The files were not on the laptop: downloaded `metadata.csv` and the first files of `imp-post` from Zenodo (scratch only).
  Real columns: metadata `user, ..., contracted_tariff, self_consumption_type, p1-p6, province, municipality, zip_code, cnae`;
  series `timestamp, kWh, imputed`. The loader (`barcelona_pseudo_demand.py`) asserts the columns it reads and stops
  with the real names. Run once: 25,559 metadata rows, 3 series of 8,881 hours. Sources line: "Column names checked 8 Dec 2026".

## Task 5. CEP9 wired cable for the 30 homes (8188e25)
- One shared cable, counted once, as long as the longest other partner (Maria Espinalt 258 m x 1.3 = 335.4 m; ASSUMPTION).
- Cable 456.3 -> 791.7 m; cable EUR 79,606 -> 138,120; option B discounted payback never -> never (simple 20.3 -> 28.3 y).
  Warning "no known distance and count as 0 m" replaced by the note "30 homes: one cable, length = longest other partner (ASSUMPTION)".
- Only the wired run was rerun; the legal runs still show 456.3 m in `cable_m` (not used by them).

## Task 6. Costs (896d8e0)
- PV 700 / 900 / 1,100 EUR/kWp (SFE Solar price page, updated 27 Apr 2026; base 900 = midpoint, ASSUMPTION), replacing
  1,061. On the page the APPA 2025 citation sits next to the residential figures; the 700-1,100 commercial range is the
  page's own statement. Battery 590 base (pvb.com), 500-900 low/high (SFE Solar). New warning text as given.
- `investment.py` now reads the panel cost from `costs.csv` (it had its own copy of 1,061).
- ROI rerun: CEP9 (3 routes) and all 324 ROI folders of the other 4 showcase buildings (3.5 min); case files regenerated
  through step 09 `update_roi`. **Still old:** the screening candidates' case files keep 1,061 until they are rerun.

| Building (default route) | Option | NPV old -> new (EUR) | Discounted payback old -> new (y) |
|---|---|---|---|
| CEP9 (cep9_legal_fee0) | A | 11,949 -> 21,339 | 19 -> 15 |
| CEP9 (cep9_legal_fee0) | B | 21,153 -> 30,543 | 16 -> 12 |
| A160 (a160__closed_base_legal_hourly) | A | 80,970 -> 113,312 | 15 -> 11 |
| A160 (a160__closed_base_legal_hourly) | B | 94,033 -> 126,375 | 14 -> 11 |
| Escola Pere IV (esc_pereiv__closed_base_legal_hourly) | A | 8,641 -> 24,638 | 22 -> 17 |
| Escola Pere IV (esc_pereiv__closed_base_legal_hourly) | B | 48,267 -> 64,264 | 14 -> 10 |
| P180 (p180__closed_base_legal_hourly) | A | 79,465 -> 95,114 | 10 -> 8 |
| P180 (p180__closed_base_legal_hourly) | B | 78,906 -> 94,555 | 10 -> 8 |
| Escola Bogatell (esc_bogatell__closed_base_legal_hourly) | A | -18,794 -> 8,679 | None -> 23 |
| Escola Bogatell (esc_bogatell__closed_base_legal_hourly) | B | 75,258 -> 102,732 | 14 -> 11 |
## Task 7. 3.0TD what-if (51bb1c6)
- `prices.py`: `period_3_0td` per CNMC Circular 3/2020 art. 7.2 (holidays and 6 January = P6; holiday list ASSUMPTION),
  2026 tolls and charges, margin, power term, `tax_factor` (1.0511269632 x 1.21 unless the building deducts VAT).
  Unit tests: one hour per season, a Sunday, 6 January, a holiday. `--tariff 3.0td` writes an extra price file.
- `roi.py --tariff pvpc|3.0td --taxes --host-kind --retail-margin`; the default output is unchanged (checked).
  ASSUMPTION: options B/C/B+C (priced with PVPC in steps 06-07) get their host savings scaled by the 3.0TD/PVPC ratio.
- `tariff_whatif.py` writes `Pipeline/data/roi_whatif/` and `UI/dec8-tariff-whatif.md` (13 s). UI defaults and exported
  website files unchanged.

| Building (default run) | VAT | Tariff | Mean price EUR/kWh | Energy bill without solar EUR/yr | Power term EUR/yr | Own-use savings EUR/yr | NPV EUR (option) | Discounted payback | NPV vs PVPC |
|---|---|---|---|---|---|---|---|---|---|
| CEP9 (Institut Quatre Cantons) (`cep9_legal_fee0`) | pays 21% | PVPC 2.0TD price | 0.182 | 19,750 | not modelled | 2,641 | 38,132 (B) | 10 y | - |
| | | 3.0TD | 0.123 | 13,405 | 2,424 | 1,575 (-40%) | 23,800 (B; margin 0.020-0.005: 26,504 to 22,449) | 14 y | -38% |
| A160 (`a160__closed_base_legal_hourly`) | deducts | PVPC 2.0TD price | 0.157 | 124,404 | not modelled | 25,594 | 143,112 (B) | 10 y | - |
| | | 3.0TD | 0.112 | 88,304 | 14,389 | 16,113 (-37%) | 15,641 (B; margin 0.020-0.005: 42,668 to 2,128) | 22 y | -89% |
| P180 (`p180__closed_base_legal_hourly`) | deducts | PVPC 2.0TD price | 0.157 | 142,421 | not modelled | 15,804 | 104,891 (B) | 8 y | - |
| | | 3.0TD | 0.112 | 101,094 | 16,483 | 9,907 (-37%) | 25,604 (B; margin 0.020-0.005: 43,150 to 16,831) | 17 y | -76% |
| Escola Pere IV (`esc_pereiv__closed_base_legal_hourly`) | pays 21% | PVPC 2.0TD price | 0.193 | 24,810 | not modelled | 7,921 | 87,028 (B) | 9 y | - |
| | | 3.0TD | 0.134 | 17,262 | 3,691 | 4,991 (-37%) | 47,640 (B; margin 0.020-0.005: 55,443 to 43,738) | 12 y | -45% |
| Escola Bogatell (`esc_bogatell__closed_base_legal_hourly`) | pays 21% | PVPC 2.0TD price | 0.193 | 26,822 | not modelled | 9,573 | 130,242 (B) | 10 y | - |
| | | 3.0TD | 0.134 | 18,663 | 4,022 | 6,173 (-36%) | 84,529 (B; margin 0.020-0.005: 93,703 to 79,942) | 12 y | -35% |

All money in this table includes each building's taxes: electricity tax 5.11269632% (Ley 38/1992; the temporary 0.5% of RDL 7/2026 ignored) and VAT 21% (Ley 37/1992) for buildings that cannot deduct it (schools, fire station, social services, homes; ASSUMPTION that the public bodies are final consumers). Offices deduct VAT. So the PVPC rows differ from the website, which shows PVPC before tax: website NPV CEP9 30,543, A160 126,375, P180 94,555, Escola Pere IV 64,264, Escola Bogatell 102,732 EUR.
3.0TD energy price = hourly spot (the tool's typical year) + retailer margin 0.010 EUR/kWh (ASSUMPTION; range 0.005-0.020) + the period's 2026 tolls and charges (CNMC Res. 18 Dec 2025, BOE-A-2025-26348; Orden TED/1524/2025, BOE-A-2025-26705; via vedraerp.es). Periods: CNMC Circular 3/2020 art. 7.2. Self-consumption avoids the energy price and the toll (RD 244/2019 art. 17.1; Ley 24/2013 art. 9.5); the power term does not change with solar and is shown only for the bill (ASSUMPTION: contracted power = the highest hourly demand in each period).
Own-use savings: year 1, option shown. Options B, C and B+C come from step 06/07 runs priced with PVPC; their host savings are scaled by the 3.0TD / PVPC price ratio of option A's self-used hours (ASSUMPTION). Guest sales, exports (0.05 EUR/kWh, range 0.03-0.07) and the homes' PVPC 2.0TD are unchanged.
Modelled, not measured: synthetic demand profiles and the tool's typical price year.

## Finish
- `research_smoke.py`: passed (3 ROI allocation pairs OK). `candidates_smoke.py`: passed. `check_partner_subsets.py`:
  156 rows, 0 failed, 9 warnings (1-2% rise, as before). Pipeline pytest: 371 passed. Console check: no errors.
- Fixed along the way: tests that hard-coded the old CEP9 run (77,405 kWh) or the old panel price (1,061);
  `cep9_real_blocks.py` found its sources row by a fixed index, which broke when SOURCES.md grew (now by its text).

## Still open
- Fire station outline cut off (LiDAR sheet 432584).
- No real multi-building plot found to test "Other buildings on this plot".
- Can Felipa is heritage level C: check what that allows on its roof.
- Screening candidates' case files still use the old costs.
- `check_floors` flags 4 candidates' floors and One Parc's slope: check on the orthophoto.
- The heritage catalogue file is from Nov 2022 and its text has lost its accents at the source.

---

# Follow-up, 8 Dec 2026: 3.0TD hour by hour, fire station, screening costs, website on 3.0TD

## Part A. 3.0TD hour by hour for options B, C, B+C: STOPPED (nothing changed)
The brief's stop rule applies: the hourly arrays of steps 06 and 07 are not saved, so no hour can be repriced without
rerunning those steps. Missing, for all 5 showcase default runs:
- step 06 battery (option C): `data/battery/{cep9, a160__closed_base, p180__closed_base, esc_pereiv__closed_base,
  esc_bogatell__closed_base}` hold only `battery_sizing.json` / `.csv` (yearly rows, no hourly charge/discharge).
- step 07 sharing (option B): `data/sharing/{cep9_fixed, a160__closed_base_hourly, p180__closed_base_hourly,
  esc_pereiv__closed_base_hourly, esc_bogatell__closed_base_hourly}` hold only `fixed_share_summary.json` (plus
  `hourly_coefficients.csv` and `partner_subsets.json`): no hourly host self-use or kWh per guest.
`UI/dec8-tariff-whatif.md` and its ratio ASSUMPTION note are unchanged. **Still to do:** save the hourly arrays
(or replay them, as `export_hourly.sharing_hours` already does for step 7, checked against the yearly kWh), then
reprice. Possible route: add the replay for step 06's battery dispatch too.

## Part B. Fire station outline: done (measured, LiDAR)
- LiDAR sheet 432584 downloaded from ICGC datacloud (the URL pattern in `Project Notes/references/A160_roof_assessment`;
  same product as our other sheets: the datacloud copy of 432583 has the same size as ours). SHA-256 in SOURCES.md.
- `find_building` rerun for the Llevant fire station: footprint **949.1 -> 1,222.1 m2** (was cut off at the sheet
  edge, x = 433,000 m), flat share 0.604 -> 0.633, height 12.3 m unchanged; the "92% covered" warning is gone.
- Updated: `cases/bombers_llevant_outline.geojson`, the fire station in `cases/cep9.json`, `cep9_next_door.json` and
  `cep9_map.geojson` (other features untouched), `known_gaps.json`, site_data step01. Edge distance to the Institut
  still 83 m, so the CEP9 cable and money are unchanged.

## Part C. Screening candidates on EUR 900/kWp: done (modelled)
90 step 08 runs (8 buildings, every roi line of `data/run_all/<id>/commands.txt`), then their step 09
`export_owner_data` and `update_roi`; elapsed 61 s. a100 and incubadora_165 have no step 08 run (not rerun).
NPV, default scenario, legal route (= legal_fee0: no manager fee since 4 Dec), best option shown:

| Building | Option | NPV old EUR | NPV new EUR |
|---|---|---|---|
| atrium_22 | A | 192,324 | 243,966 |
| smart22 | A | 19,999 | 25,737 |
| sa65 | A | 12,709 | 15,665 |
| one_parc | A | 18,554 | 24,118 |
| mediatic | A | 82,062 | 98,233 |
| cem_marbella | A | -148,201 | -47,698 |
| cem_bogatell | B | 14,095 | 17,910 |
| esc_marbella | A | 12,804 | 16,105 |

Fixed along the way: `update_roi --case` had stopped reading `legal_fee0` (4 Dec), so re-exporting removed that field
from the case files; it now keeps an existing `legal_fee0` folder (`CASE_ROI_RUNS`) and `test_a160_chain` expects it.
`export_owner_data` also drops `showcase` / `example_label` from `buildings.json`; `step09 showcase` was rerun and the
file is unchanged.

## Part D. Website on 3.0TD: NOT RUN
Its condition (every Part A hourly NPV within 10% of the ratio estimate) cannot be checked because Part A stopped.
The website stays on PVPC before tax.

## Finish (follow-up)
`research_smoke.py` passed (3 ROI allocation pairs OK); `candidates_smoke.py` passed; `check_partner_subsets.py`
156 rows, 0 failed, 9 warnings (as before); Pipeline pytest 371 passed.

## Still open (follow-up)
- Part A and Part D (hourly arrays of steps 06/07 not saved).
- No real multi-building plot found to test "Other buildings on this plot".
- Can Felipa is heritage level C: check what that allows on its roof.
- `check_floors` flags 4 candidates' floors and One Parc's slope: check on the orthophoto.

---

# Follow-up 2, 8 Dec 2026: hourly arrays, 3.0TD hour by hour, legal_fee0

## Step 1. Hourly arrays of steps 06/07, rebuilt without rerunning them: done (modelled)
`python -m step08_compare_investment.hourly_arrays`. Step 07: `export_hourly.sharing_flows` (split out of
`sharing_hours`) -> `data/sharing/<dir>/hourly_flows.csv` (host self-use, kWh received and demand per guest, export,
guests' excess; 8,760 rows). Step 06: the 5 kWh battery option C chose, replayed with `dispatch.simulate_year` /
`account` as `battery_size` calls them -> `data/battery/<dir>/hourly_lfp_5kwh.csv` (PV to host, charge, discharge,
SOC, export, curtailed). Yearly sums vs the steps' own files: sharing within 0.004-0.092% (limit 0.5%); battery
host saving equal to the euro, discharge = cycles x usable kWh within the 0.1-cycle rounding.

## Step 2. 3.0TD hour by hour (Part A): done. Switch rule FAILED, so Part D NOT run
`roi.py --hourly-arrays`: options B and C priced every hour from those files (check: with PVPC + taxes it gives the
ratio runs back, C within EUR 7). Guests over 10 kW (peak hourly kWh per dwelling, ASSUMPTION) on 3.0TD, CEP9's homes
(0.6 kW each) and one Bogatell guest (1.3 kW) on PVPC 2.0TD; guests before taxes. `UI/dec8-tariff-whatif.md`
rewritten with the column "NPV ratio estimate -> hourly"; the ratio note is gone.

| Building | B: ratio estimate -> hourly | C: ratio estimate -> hourly |
|---|---|---|
| CEP9 | 23,800 -> 8,594 (-64%) | -3,866 -> -3,029 (+22%) |
| A160 | 15,641 -> 1,661 (-89%) | -5,454 -> -5,400 (+1%) |
| P180 | 25,604 -> 23,537 (-8%) | 19,583 -> 19,612 (+0%) |
| Escola Pere IV | 47,640 -> 13,174 (-72%) | -4,827 -> -5,466 (-13%) |
| Escola Bogatell | 84,529 -> 46,353 (-45%) | -21,978 -> -21,759 (+1%) |

Outside 10%: B at CEP9, A160, Pere IV and Bogatell; C at CEP9 and Pere IV. Main reason for B: the ratio estimate kept
guest sales at PVPC, but the guests over 10 kW also pay 3.0TD, about 30% cheaper, so the owner's sales to them fall.
The website stays on PVPC before tax. On the hourly figures, 3.0TD cuts option B's NPV by 64-99% against PVPC with
taxes (A160 143,112 -> 1,661).

## Step 3. legal_fee0: done
Kept in the case files (= legal), never a separate option: `owner.js` now opens on `legal_fee0` when a case file has
both (the 5 screening pages without `default_conn` opened with no route button pressed), `app.js` lists one legal
row. `candidates_smoke.py`: legal_fee0 and legal NPVs within EUR 1 in every case file (95 option NPVs), and one
pressed "Legal, fixed" button on sa65.

## Finish
`research_smoke.py` passed; `candidates_smoke.py` passed; `check_partner_subsets.py` 156 rows, 0 failed, 9 warnings
(as before); Pipeline pytest 371 passed.

## Still open
- Part D (website on 3.0TD): blocked by the switch rule; decide whether to switch anyway on the hourly figures.
- No real multi-building plot found to test "Other buildings on this plot".
- Can Felipa is heritage level C: check what that allows on its roof.
- `check_floors` flags 4 candidates' floors and One Parc's slope: check on the orthophoto.
