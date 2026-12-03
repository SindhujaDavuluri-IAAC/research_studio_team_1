# Poblenou schools and sports centres: which could make more solar than they use? (3 Dec 2026)

Screening of the 25 candidates in `Pipeline/examples/poblenou_host_candidates.csv`, then the full pipeline (steps 01-09)
for the best 5. **Screening estimate: synthetic demand, hypothetical panels, not measured.** Every number's source is in
`SOURCES.md` ("Schools and sports centres as hosts" and the assumption rows for sports), or it is marked ASSUMPTION here.
No warehouse scan was done.

## 1. Locating the 25

Method, per candidate (scripts kept outside the repo; results in `Pipeline/data/hosts_screen/locate.json`, written back
to the CSV columns `lat, lon, refcat, catastro_*`, `pool`, `ratio_base`, `locate_status`, `locate_flag`):

1. ICGC geocoder on the CSV address → Catastro plot at the point (Consulta_RCCOOR) → INSPIRE buildings (footprint, floors,
   year) and Consulta_DNPRC (built m² per use). If the point's plot has no building: the only public-service building within
   30 m, else **not located**.
2. Catastro's own street + number lookup (Consulta_DNPLOC) for the ones that failed.
3. Cross-check by name: ICGC's named places ("Escola …, Barcelona", exact match only). 9 schools confirmed; 3 plots
   corrected (Escola Provençals, CEM Bac de Roda, CEM Júpiter).
4. Footprint preview on the ICGC orthophoto: `Pipeline/data/hosts_screen/<id>_footprint_check.png` (all 15 located).

**15 located, 10 not located (no guess).** Most failures are CSV addresses that Catastro does not know (Bac de Roda 33,
Sancho de Ávila 154, Perú 139 "EL NUMERO NO EXISTE") or plots that Catastro lists as unbuilt land.

## 2. Quick ratio = solar ÷ use

- **Solar** = Catastro footprint m² × **77.7 kWh per footprint m² a year** = median of our 5 LiDAR runs (P180 83.0, SA65
  18.4, ATRIUM 77.7, MediaTIC 71.4, A160 136.1; `Pipeline/data/hosts_screen/solar_median.json`). Weekend solar = 28.9% and
  July-August solar = 25.5% of that (same runs' hourly output).
- **Use**, schools = Catastro teaching + sports + common floor (DNPRC) × ICAEN 19.54 / **40.69** / 50.84 kWh/m².
- **Use**, sports = covered floor (Catastro building parts × floors) × 40 / **50** / 60 kWh/m²: **ASSUMPTION** (no
  electricity-only Barcelona/IDAE/ICAEN figure could be read; see SOURCES.md). Covered floor rather than DNPRC DEPORTIVO,
  which counts open-air pitches (shown in brackets). Consequence: every one-floor hall gets 77.7 ÷ 50 = **1.55** at base by
  construction.
- Ratio "at high use" = solar ÷ high use (cautious); "at low use" = solar ÷ low use.

### Ranked (base ratio; ≥ 1 = "makes more than it uses")

| # | Building | Kind | Plot | Footprint m² | Floor m² used (basis) | Solar kWh/yr | Weekend solar | Jul-Aug solar | Use kWh/yr low / base / high | Ratio at high / base / low use | Pool | Verdict | Location check |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Complex Esportiu Municipal Bogatell | sports | 3531803DF3833B | 475.2 | 475 covered (DNPRC 450) | 36,921 | 10,663 | 9,404 | 19,007 / 23,758 / 28,510 | 1.29 / **1.55** / 1.94 | no | **makes more than it uses** | FLAG: the address point's plot has no building; this is the only public-service building within 30 m (changing rooms by the pitches) |
| 2 | Complex Esportiu Municipal La Mar Bella | sports | 4134401DF3843C | 5,802.5 | 5,802 covered (DNPRC 29,430) | 450,852 | 130,206 | 114,832 | 232,099 / 290,124 / 348,149 | 1.29 / **1.55** / 1.94 | no | **makes more than it uses** | plot of the address point; preview shows the pavilion and the grandstand building |
| 3 | Centre Esportiu Municipal Júpiter | sports | 3456902DF3835E | 859.1 | 897 covered (DNPRC 7,189) | 66,755 | 19,279 | 17,003 | 35,887 / 44,859 / 53,830 | 1.24 / **1.49** / 1.86 | **yes** | makes more than it uses; **pool: not run** | plot from ICGC's named point (CSV address gave a neighbouring 229 m² plot) |
| 4 | Centre Esportiu Municipal Nova Icària | sports | 3028212DF3832G | 3,553.8 | 4,453 covered (DNPRC 7,158) | 276,130 | 79,746 | 70,330 | 178,128 / 222,659 / 267,191 | 1.03 / **1.24** / 1.55 | **yes** | makes more than it uses; **pool: not run** (the indoor pool's use is not in 50 kWh/m²) | plot of the address point |
| 5 | Escola Bogatell | school | 2729701DF3822H | 1,884.6 | 3,424 DNPRC | 146,432 | 42,290 | 37,296 | 66,905 / 139,323 / 174,076 | 0.84 / **1.05** / 2.19 | n/a | **makes more than it uses** | confirmed by ICGC's named point |
| 6 | Centre Esportiu Municipal Bac de Roda | sports | 2652501DF3825D | 5,291.9 | 8,107 covered (DNPRC 10,168) | 411,183 | 118,750 | 104,728 | 324,271 / 405,339 / 486,407 | 0.85 / **1.01** / 1.27 | **yes** | makes more than it uses; **pool: not run** | plot from ICGC's named point (CSV address Andrade 150 gave another plot) |
| 7 | Escola Pere IV | school | 3241427DF3834A | 1,422.5 | 3,167 DNPRC | 110,532 | 31,922 | 28,152 | 61,883 / 128,865 / 161,010 | 0.69 / **0.86** / 1.79 | n/a | uses more than it makes | confirmed by ICGC's named point; photo shows its own panels (treated as empty) |
| 8 | Escola La Mar Bella | school | 3536421DF3833F | 1,426.7 | 3,516 DNPRC | 110,853 | 32,014 | 28,234 | 68,703 / 143,066 / 178,753 | 0.62 / **0.77** / 1.61 | n/a | uses more than it makes | confirmed by ICGC's named point. FLAG: the footprint includes a blue sports court (a 1-floor part, about 261 m²) |
| 9 | Escola Fluvià | school | 3845861DF3834F | 2,251.8 | 5,702 DNPRC | 174,968 | 50,531 | 44,564 | 111,417 / 232,014 / 289,890 | 0.60 / **0.75** / 1.57 | n/a | uses more than it makes | plot of the address point (no ICGC named point) |
| 10 | Escola Provençals | school | 2845307DF3824F | 1,481.1 | 3,750 DNPRC | 115,080 | 33,235 | 29,311 | 73,275 / 152,588 / 190,650 | 0.60 / **0.75** / 1.57 | n/a | uses more than it makes | plot from ICGC's named point (CSV address Perú 105 is a housing block) |
| 11 | Institut Front Marítim | school | 3939584DF3833H | 1,627.0 | 4,411 DNPRC | 126,422 | 36,511 | 32,200 | 86,191 / 179,484 / 224,255 | 0.56 / **0.70** / 1.47 | n/a | uses more than it makes | confirmed by ICGC's named point |
| 12 | Institut Icària | school | 2830701DF3823B | 1,736.4 | 4,797 DNPRC | 134,918 | 38,964 | 34,364 | 93,733 / 195,190 / 243,879 | 0.55 / **0.69** / 1.44 | n/a | uses more than it makes | confirmed by ICGC's named point |
| 13 | Escola Les Acàcies | school | 3641802DF3834B | 905.9 | 3,089 DNPRC | 70,391 | 20,329 | 17,928 | 60,359 / 125,691 / 157,045 | 0.45 / **0.56** / 1.17 | n/a | uses more than it makes | confirmed by ICGC's named point (CSV note: check public/private status) |
| 14 | Escola Catalònia | school | 3351805DF3835A | 1,444.2 | 5,409 DNPRC (all DEPORTIVO) | 112,211 | 32,406 | 28,580 | 105,692 / 220,092 / 274,994 | 0.41 / **0.51** / 1.06 | n/a | uses more than it makes | confirmed by ICGC's named point; FLAG: Catastro lists the plot as sports only |
| 15 | Institut Poblenou | school | 3534402DF3833D | 852.2 | 3,453 DNPRC (store 380 m² left out) | 66,213 | 19,122 | 16,865 | 67,472 / 140,503 / 175,551 | 0.38 / **0.47** / 0.98 | n/a | uses more than it makes | confirmed by ICGC's named point |

Schools are only a little short of 1 because July and August (25.5% of the solar) are school holidays. Their ratio at low
use is above 1 for all but one.

### Not located (kept, not ranked)

| Building | Kind | Pool | Why |
|---|---|---|---|
| Escola La Llacuna del Poblenou | school | n/a | Catastro has no building on the address plots (3038443 / 3038445DF3833G, unbuilt land); no ICGC named point |
| Escola L'Arenal de Llevant | school | n/a | Bac de Roda 33 does not exist in Catastro; ICGC's named point is on plot 3939583DF3833H, which has no building in Catastro (newer than the cadastre?) |
| Escola Vila Olímpica | school | n/a | Carmen Amaya 2 is unbuilt land in Catastro and no public-service building is within 30 m; no ICGC named point |
| Escola Sant Martí | school | n/a | Sant Joan de Malta 130 is a 2013 cultural + parking plot (3041902DF3834A), not a school; no ICGC named point |
| Escola Auditori | school | n/a | the nearest public building, 2533302DF3823D, is a theatre (ESPECTACULOS 2,366 m²); ICGC's named point has 3 public buildings within 30 m |
| Escola La Flor de Maig | school | n/a | Sancho de Ávila 154 does not exist in Catastro; no ICGC named point |
| Escola Poblenou | school | n/a | Perú 139 does not exist in Catastro; ICGC's named point is on plot 2947926DF3824H, which has no building in Catastro |
| Institut 22@ | school | n/a | Joncar 35 is unbuilt land in Catastro (3538930DF3833H); no ICGC named point |
| Pavelló Municipal La Nau del Clot | sports | unknown | Llacuna 170 is a 13-floor housing block; no source found that the facility exists under this name |
| Centre Esportiu Municipal Olímpia | sports | no | address point 46 m from the nearest building; that plot (3351804DF3835A) lists teaching (5,565 m²), not sport; no ICGC named point |

## 3. Full run for the best 5 (no pool)

**Only 3 candidates without a pool reach base ratio 1** (CEM Bogatell, CEM La Mar Bella, Escola Bogatell). As agreed, the
best 5 were taken: + Escola Pere IV (0.86) and Escola La Mar Bella (0.77). Pools (Júpiter, Nova Icària, Bac de Roda) are
excluded.

Command (from `Pipeline/`, 17.4 min):

    py run_all_properties.py --only cem_marbella cem_bogatell esc_bogatell esc_pereiv esc_marbella

Roofs treated as empty, main roofs only. Demand: schools = step 05 `education` shape × ICAEN school kWh/m²; sports = GoiEner
`other` shape (no sports type exists; CNAE 93 falls there: **flagged**) × 40 / 50 / 60 kWh/m² (**ASSUMPTION**). New:
`step05_forecast_demand/use_demand.py`, `examples/hosts_demand_inputs.csv`, and `'kind'` in `examples/properties.json`.

**No LiDAR covers any of the 5**, so all of them are **PVGIS only**. The missing tiles are added to
`Pipeline/data/lidar/missing_tiles.txt` (a local file, like the tiles; git ignores `data/lidar/`): 433583, 434583, 433582, 432582 and 433584 (Pere IV straddles 433583, which is
missing). PVGIS only means no obstacles and no shade. On our two checked roofs it gave +49% and +90% kWh, so these panel
counts and kWh are high. Escola La Mar Bella's court is counted as roof.

| Building | Panels / kWp (layout) | kWh/yr (kWh/kWp) | Roof source | Floor m² | Use kWh/yr low / base / high | Solar ÷ base use | Own use of solar (base) | Surplus kWh (base) | Guests within 100 m | Left after 100 m guests | Legal, €25 fee: best (others) | Legal, no fee | Wired | Payback (legal best) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CEM La Mar Bella | 1,622 / 875.88 (540 neat) | 1,200,651 (1,371) | PVGIS only | 5,802 | 232,080 / 290,100 / 348,120 | 4.14 | 13.1% | 1,043,430 | 0 | 1,043,430 | A −€269,015 (C −€275,395) | same | same | 17.5 yr |
| CEM Bogatell | 80 / 43.2 (540 neat) | 59,221 (1,371) | PVGIS only | 475 | 19,000 / 23,750 / 28,500 | 2.49 | 21.2% | 46,660 | 0 | 46,660 | A −€16,192 (C −€25,087) | same | same | 19.1 yr |
| Escola Bogatell | 400 / 216.0 (540 neat) | 296,156 (1,371) | PVGIS only | 3,424 | 66,905 / 139,323 / 174,076 | 2.13 | 25.3% | 221,266 | 9 found, 5 kept | 160,941 | A −€22,099 (B −€114,012, C −€28,918) | A −€22,099 (B −€78,777) | A −€22,099 (B −€48,170, C −€28,918, B+C −€62,301) | 14.0 yr |
| Escola Pere IV | 338 / 182.52 (540 neat) | 250,104 (1,370) | PVGIS only | 3,167 | 61,883 / 128,865 / 161,010 | 1.94 | 27.3% | 181,717 | 12 found, 5 kept | 53,864 | B −€13,125 (A −€13,197, C −€20,057) | **B €51,003** (payback 10.2 yr) | B €26,402 (A −€13,197, C −€20,057, B+C €15,992) | 13.4 yr |
| Escola La Mar Bella | 272 / 146.88 (540 neat) | 201,335 (1,371) | PVGIS only | 3,516 | 68,703 / 143,066 / 178,753 | 1.41 | 35.9% | 129,071 | 90 found, 5 kept | 106,705 | **A €8,222** (B −€57,024, C €1,294) | A €8,222 (B −€51,386) | A €8,222 (B −€14,176, C €1,294, B+C −€28,413) | 12.1 yr |

(A = panels only, B = panels + neighbours, C = panels + battery; base demand; 25 years. Sources: `Pipeline/data/run_all/status.json`, `data/roi/<id>_base_*`.)

What it says:

- **All 5 now show surplus**: they use only 13-36% of their own solar, so 47,000-1,043,000 kWh a year goes to the grid even after
  the 100 m guests.
- **Only Pere IV (B) and Escola La Mar Bella (A) have a positive NPV.** The others export most of the output at the low
  surplus price, and that does not pay for the panels. A big roof with little use loses money unless the surplus finds guests.
- **The two sports centres have no buildings within 100 m** (beach, park and pitches), so B is impossible there. All 5 are
  now in `data/run_all/needs_500m.json`. The 500 m search is not run: it needs your OK after a time warning.
- Pere IV's B depends on the fee: €51,003 with no manager fee (CEP9's case), −€13,125 with €25 per member a year.

Website: the 5 are in `UI/data/candidate_offices.json` with `kind` "School · screening candidate" / "Sports centre ·
screening candidate". The file name is kept because the website loads it by this name; its description now says it holds
offices, schools and sports centres. The website wording says school / sports centre and the sports profile caveat.
