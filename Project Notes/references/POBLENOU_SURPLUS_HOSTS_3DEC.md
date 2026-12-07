# Poblenou schools and sports centres: which could make more solar than they use? (3 Dec 2026)

> **Superseded on 4 Dec 2026 (history only).** Since then: no manager fee (€0 default; "an owner may charge members a fee; the tool doesn't assume one"), no 40% join rate (every flat of a home building counts), the "Closed at weekends" schedule and hourly sharing coefficients (default route "Legal, hourly coefficients"), neighbours ranked by kWh absorbed with a top-N community. The €25-fee and join-rate numbers below are kept as history. Current results: [SHOWCASE_RESULTS_4DEC.md](SHOWCASE_RESULTS_4DEC.md).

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

**Superseded by section 4.** At first no LiDAR covered any of the 5, so all of them were **PVGIS only** (no obstacles,
no shade) and Escola La Mar Bella's court was counted as roof. The table below is kept as the "before"; section 4 has
the LiDAR results and the 4 layouts.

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
  now in `data/run_all/needs_500m.json` (file removed 4 Dec 2026). The 500 m search was dropped on 4 Dec 2026.
- Pere IV's B depends on the fee: €51,003 with no manager fee (CEP9's case), −€13,125 with €25 per member a year.

Website (updated in section 4): the 5 are in `UI/data/candidate_offices.json` with `kind` "School · surplus host
candidate" / "Sports centre · surplus host candidate". The file name is kept because the website loads it by this name; its description now says it holds
offices, schools and sports centres. The website wording says school / sports centre and the sports profile caveat.

## 4. LiDAR rerun and 4 roof layouts (3 Dec 2026, later)

### Roofs on LiDAR

The 6 ICGC tiles (432582, 432583, 433582, 433583, 433584, 434583) are now in `Pipeline/data/lidar`, open, and cover all 5
buildings; `missing_tiles.txt` is empty. Neighbouring tiles left a 1 mm gap, so a building across two tiles still fell back
to PVGIS. Fixed in `step02_pv_capacity/roof_source.py` (tiles buffered 5 cm; test added). Rerun with `--from-step 2`.
Main roof plus lift and plant-room tops only; roofs treated as empty.

| Building | Before: PVGIS only (panels / kWp / kWh a year) | After: LiDAR (main layout) |
|---|---|---|
| CEM La Mar Bella | 1,622 / 875.88 / 1,200,651 | 1,156 / 624.24 / 855,713 (neat 540) |
| CEM Bogatell | 80 / 43.2 / 59,221 | 48 / 25.92 / 34,138 (neat 540) |
| Escola Bogatell | 400 / 216.0 / 296,156 | 316 / 170.64 / 216,691 (neat 540) |
| Escola Pere IV | 338 / 182.52 / 250,104 | 184 / 99.36 / 125,565 (neat 540) |
| Escola La Mar Bella | 272 / 146.88 / 201,335 | 40 / 21.6 / 26,417 (**fill 540**: no neat block fits) |

Escola La Mar Bella's court (about 261 m²) is **not counted as roof** on LiDAR: it reads as ground level. The pitched west
wing and the existing panels are also left out, so only small flat pieces remain.

### 4 layouts per building

Neat blocks and fill the roof, each with 540 W and 420 W panels; steps 04–08 for low / base / high, both routes, A / B / C
(B+C on the wired route only). The Catastro neighbour search is reused. Base scenario, NPV over 25 years at 5%. Bold =
positive NPV. **Screening estimate: synthetic demand, roof treated as empty, not measured.** Sports centres also:
**sports electricity use per m² unconfirmed (ASSUMPTION).** The municipal buildings open on "Legal, no fee"
(ASSUMPTION, CEP9 precedent); the €25 fee run stays one click away. Offices keep €25.

#### Complex Esportiu Municipal La Mar Bella

| Layout | Panels / kWp | kWh a year | Used on site | Surplus kWh | Left after 100 m guests, kWh (legal / wired) | Best: legal, no fee | Best: legal, €25 fee (ASSUMPTION) | Best: wired |
|---|---|---:|---:|---:|---|---|---|---|
| Neat, 540 W | 1,156 / 624.24 | 855,713 | 18.1% | 700,487 | 700,487 / 700,487 | A −€148,201, 16.1 yr | A −€148,201, 16.1 yr | A −€148,201, 16.1 yr |
| Fill, 540 W | 1,286 / 694.44 | 951,923 | 16.4% | 795,893 | 795,893 / 795,893 | A −€181,610, 16.5 yr | A −€181,610, 16.5 yr | A −€181,610, 16.5 yr |
| Neat, 420 W | 1,546 / 649.32 | 890,138 | 17.5% | 734,591 | 734,591 / 734,591 | A −€160,052, 16.3 yr | A −€160,052, 16.3 yr | A −€160,052, 16.3 yr |
| Fill, 420 W | 1,700 / 714.0 | 978,713 | 16.0% | 822,496 | 822,496 / 822,496 | A −€190,978, 16.7 yr | A −€190,978, 16.7 yr | A −€190,978, 16.7 yr |

#### Complex Esportiu Municipal Bogatell

| Layout | Panels / kWp | kWh a year | Used on site | Surplus kWh | Left after 100 m guests, kWh (legal / wired) | Best: legal, no fee | Best: legal, €25 fee (ASSUMPTION) | Best: wired |
|---|---|---:|---:|---:|---|---|---|---|
| Neat, 540 W | 48 / 25.92 | 34,138 | 34.3% | 22,445 | 22,445 / 22,445 | **A €475, 12.5 yr** | **A €475, 12.5 yr** | **A €475, 12.5 yr** |
| Fill, 540 W | 88 / 47.52 | 61,781 | 20.1% | 49,366 | 49,365 / 49,366 | A −€22,199, 21.7 yr | A −€22,199, 21.7 yr | A −€22,199, 21.7 yr |
| Neat, 420 W | 76 / 31.92 | 41,792 | 28.6% | 29,830 | 29,830 / 29,831 | A −€5,291, 14.9 yr | A −€5,291, 14.9 yr | A −€5,291, 14.9 yr |
| Fill, 420 W | 136 / 57.12 | 72,847 | 17.3% | 60,270 | 60,270 / 60,270 | A −€33,427, no payback | A −€33,427, no payback | A −€33,427, no payback |

#### Escola Bogatell

| Layout | Panels / kWp | kWh a year | Used on site | Surplus kWh | Left after 100 m guests, kWh (legal / wired) | Best: legal, no fee | Best: legal, €25 fee (ASSUMPTION) | Best: wired |
|---|---|---:|---:|---:|---|---|---|---|
| Neat, 540 W | 316 / 170.64 | 216,691 | 32.5% | 146,256 | 103,593 / 93,363 | A −€17,726, 14.0 yr | A −€17,726, 14.0 yr | A −€17,726, 14.0 yr |
| Fill, 540 W | 466 / 251.64 | 314,036 | 23.7% | 239,756 | 194,751 / 180,217 | A −€62,125, 16.3 yr | A −€62,125, 16.3 yr | A −€62,125, 16.3 yr |
| Neat, 420 W | 418 / 175.56 | 224,971 | 31.5% | 154,062 | 111,015 / 100,312 | A −€18,626, 14.0 yr | A −€18,626, 14.0 yr | A −€18,626, 14.0 yr |
| Fill, 420 W | 608 / 255.36 | 320,258 | 23.2% | 245,805 | 200,683 / 185,945 | A −€63,037, 16.3 yr | A −€63,037, 16.3 yr | A −€63,037, 16.3 yr |

#### Escola Pere IV

| Layout | Panels / kWp | kWh a year | Used on site | Surplus kWh | Left after 100 m guests, kWh (legal / wired) | Best: legal, no fee | Best: legal, €25 fee (ASSUMPTION) | Best: wired |
|---|---|---:|---:|---:|---|---|---|---|
| Neat, 540 W | 184 / 99.36 | 125,565 | 45.7% | 68,141 | 19,473 / 7,752 | **B €43,624, 9.1 yr** | **A €19,312, 10.8 yr** | **A €19,312, 10.8 yr** |
| Fill, 540 W | 314 / 169.56 | 203,813 | 31.4% | 139,759 | 49,589 / 37,289 | **B €21,248, 11.4 yr** | A −€33,518, 15.4 yr | B −€16,711, 13.8 yr |
| Neat, 420 W | 228 / 95.76 | 121,677 | 46.7% | 64,888 | 18,503 / 6,743 | **B €43,612, 9.0 yr** | **A €21,639, 10.6 yr** | **A €21,639, 10.6 yr** |
| Fill, 420 W | 440 / 184.8 | 219,519 | 29.6% | 154,584 | 57,474 / 44,280 | **B €13,941, 11.9 yr** | A −€43,451, 16.1 yr | B −€19,054, 13.8 yr |

#### Escola La Mar Bella

| Layout | Panels / kWp | kWh a year | Used on site | Surplus kWh | Left after 100 m guests, kWh (legal / wired) | Best: legal, no fee | Best: legal, €25 fee (ASSUMPTION) | Best: wired |
|---|---|---:|---:|---:|---|---|---|---|
| Neat, 540 W | does not fit | | | | | | | |
| Fill, 540 W | 40 / 21.6 | 26,417 | 95.0% | 1,319 | 1,097 / 150 | **A €12,804, 8.3 yr** | **A €12,804, 8.3 yr** | **A €12,804, 8.3 yr** |
| Neat, 420 W | does not fit | | | | | | | |
| Fill, 420 W | 54 / 22.68 | 27,654 | 94.3% | 1,581 | 1,290 / 200 | **A €13,246, 8.4 yr** | **A €13,246, 8.4 yr** | **A €13,246, 8.4 yr** |

(Sources: `Pipeline/data/run_all/status.json`, `UI/data/<id>_case.json`, `data/roi/<id>[__<layout>]_base_*`. Layout
folders: the main layout keeps the id, the others are `<id>__<layout>`, e.g. `esc_pereiv__420_max`.)

What it says:

- **Escola Pere IV is the one real surplus host.** Neat 540: B (sharing) €43,624, payback 9.1 yr on the legal route with
  no fee; 71% of its 68,141 kWh spare solar is used by 5 of the 12 buildings within 100 m. With the €25 fee, B drops
  below A (A €19,312).
- **Escola La Mar Bella pays (A €12.8k–13.2k) but is no longer a surplus host:** on LiDAR only 40–54 panels fit and it
  uses about 95% itself.
- **The two sports centres and Escola Bogatell lose money in every layout.** Most of the output is sold to the grid at
  the low surplus price. CEM Bogatell neat 540 is just above zero (A €475).
- **Bigger layouts (fill) are always worse** here: more surplus at the grid price.
- **Battery (C):** step 06 finds no battery size that pays for itself, so C is always below A. The website shows "not
  useful: no surplus to store" only where there is truly no surplus (none of the 5 today); a test covers it.
- No layout is marked recommended on the website: the owner picks.

### Surplus left after the 100 m guests (step 5)

The "Left after 100 m guests" column above, per layout. The sports centres have no plot within 100 m of their address
point, so all of their surplus is left: 700,487–822,496 kWh (CEM La Mar Bella) and 22,445–60,270 kWh (CEM Bogatell).

| Sports centre | Catastro plots within 500 m | Within 100 m (address point to plot centre) | Skip? |
|---|---:|---:|---|
| CEM La Mar Bella | 404 (359 residential, 23 retail, 8 public, 7 industrial, 2 office) | 0 | no |
| CEM Bogatell | 385 | 0 (2 if measured to the building edge) | no |

(`Pipeline/data/hosts_screen/plots_500m_sports.json`; INSPIRE WFS in 250 m tiles.) **Flag:** the step 07 rule measures
from the address point to the plot centre. CEM Bogatell is a large site, so 2 plots within 100 m of its edge are missed.

**Dropped (4 Dec 2026):** no 500 m / 1 km / 2 km search will be run or coded; only 100 m is searched. Wider ranges are available on request as a service (Spanish rules allow up to 5 km for solar up to 5 MW, RDL 7/2026). The original plan, kept for the record: a `--max-distance` option in step 07 (100 m is a constant today, team decision
15 Nov); the legal route only (the wired route is about 100 m of direct cable); Catastro lookups for about 400 plots per
centre; then steps 05–08 for 4 layouts × 3 scenarios. Estimated **40–60 minutes** for the two centres. Waiting for an OK.

### Website

The 5 are full buildings: kind "School · surplus host candidate" / "Sports centre · surplus host candidate".
- **Roof tab:** the layout switch also switches Sharing and Investment; "Does not fit" where no block fits.
- **Sharing tab:** buildings found within 100 m, how many share, the share of the spare solar used nearby, and what goes
  to the grid; one line when there are none.
- **Investment tab:** a "Compare the layouts" table with one row per layout.
- The labels above are shown on all 5. No PVGIS asterisk: all 5 are on LiDAR.
- `UI/tests/candidates_smoke.py` checks all 5.

View locally (PowerShell, from the repo root):

```powershell
python -m http.server 8000 --directory UI
```

then open http://localhost:8000.

## 5. Sharing fixes (4 Dec 2026)

**Section 4's tables are superseded by the tables below.** Three fixes, each rerun from the neighbour step
(`run_all_properties.py --from-step 7`), Catastro cache reused. The 500 m search (dropped 4 Dec 2026), the weekend work and hourly
coefficients were on hold and were not touched.

### Fix 1: 100 m measured edge to edge

The 100 m check went from the host's address point to each plot's centre. It now goes from the host's Catastro
building outline to each plot's Catastro building outlines (as CEP9's list was measured), on both routes, for every
building. Before → after, base scenario, neat 540 (fill 540 where neat does not fit):

| Building (layout) | Found within 100 m | Legal guests | Wired guests | Left to grid, legal | Left to grid, wired | Legal, no fee | Legal, €25 | Wired |
|---|---|---|---|---|---|---|---|---|
| cem_marbella (540_neat) | unchanged: 0 | 0 | | 700,487 | 700,487 | A −€148,201, 16.1 yr | A −€148,201, 16.1 yr | A −€148,201, 16.1 yr |
| cem_bogatell (540_neat) | 0 → 2 | 0 → 2 | 0 → 2 | 22,445 → 2,771 | 22,445 → 694 | A €475, 12.5 yr → B €14,095, 8.6 yr | A €475, 12.5 yr → B €13,038, 8.8 yr | A €475, 12.5 yr → A €475, 12.5 yr |
| esc_bogatell (540_neat) | 9 → 19 | 5 → 5 | 5 → 5 | 103,593 → 135,763 | 93,363 → 120,743 | A −€17,726, 14.0 yr → A −€17,726, 14.0 yr | A −€17,726, 14.0 yr → A −€17,726, 14.0 yr | A −€17,726, 14.0 yr → B −€16,657, 13.8 yr |
| esc_pereiv (540_neat) | 12 → 28 | 5 → 5 | 5 → 5 | 19,473 → 23,554 | 7,752 → 18,829 | B €43,624, 9.1 yr → B €37,728, 9.5 yr | A €19,312, 10.8 yr → A €19,312, 10.8 yr | A €19,312, 10.8 yr → B €21,190, 11.2 yr |
| esc_marbella (540_max) | 90 → 149 | 5 → 5 | 5 → 5 | 1,097 → 1,078 | 150 → 53 | A €12,804, 8.3 yr → A €12,804, 8.3 yr | A €12,804, 8.3 yr → A €12,804, 8.3 yr | A €12,804, 8.3 yr → A €12,804, 8.3 yr |
| sa65 (540_max) | — → 37 | — → 0 | 0 → 0 | — → 0 | 0 → 0 | A €12,709, 7.9 yr → A €12,709, 7.9 yr | A €12,709, 7.9 yr → A €12,709, 7.9 yr | A €12,709, 7.9 yr → A €12,709, 7.9 yr |
| p180 (540_neat) | — → 119 | — → 5 | 5 → 5 | — → 136 | 0 → 0 | A €80,171, 7.3 yr → A €80,171, 7.3 yr | A €80,171, 7.3 yr → A €80,171, 7.3 yr | A €80,171, 7.3 yr → A €80,171, 7.3 yr |
| atrium_22 (540_neat) | — → 55 | — → 5 | 5 → 5 | — → 320 | 0 → 0 | A €192,324, 8.3 yr → A €192,324, 8.3 yr | A €192,324, 8.3 yr → A €192,324, 8.3 yr | A €192,324, 8.3 yr → A €192,324, 8.3 yr |
| smart22 (540_neat) | — → 71 | — → 0 | 0 → 0 | — → 0 | 0 → 0 | A €19,999, 8.5 yr → A €19,999, 8.5 yr | A €19,999, 8.5 yr → A €19,999, 8.5 yr | A €19,999, 8.5 yr → A €19,999, 8.5 yr |
| one_parc (540_neat) | — → 14 | — → 0 | 0 → 0 | — → 0 | 0 → 0 | A €18,554, 8.6 yr → A €18,554, 8.6 yr | A €18,554, 8.6 yr → A €18,554, 8.6 yr | A €18,554, 8.6 yr → A €18,554, 8.6 yr |
| mediatic (540_neat) | — → 18 | — → 5 | 5 → 5 | — → 17 | 0 → 0 | A €82,062, 7.4 yr → A €82,062, 7.4 yr | A €82,062, 7.4 yr → A €82,062, 7.4 yr | A €82,062, 7.4 yr → A €82,062, 7.4 yr |

- **CEM Bogatell** finds the 2 buildings it missed. Legal B is now best: €14,095 (no fee), 8.6 yr.
- **Escola Bogatell and Escola Pere IV** find more buildings (9 → 19, 12 → 28). The wired route keeps the 5
  **closest**, and some closer buildings use less of the spare solar, so the wired surplus left went up.
- **CEM La Mar Bella** still has no building within 100 m of its edge (beach and park).
- Offices: more buildings found (e.g. P180 57 → 119); their money does not change (no surplus to share).
- Empty Catastro map tiles (the sea at La Mar Bella) now count as "no plots" instead of stopping the run.

### Fix 2: no 5-guest limit on the legal route

The law sets no member limit (CEP9 has 34 members). On the legal route, guests are now added best fit first until
**less than 5% of the solar goes to the grid (ASSUMPTION)**, or the candidates run out. The wired route keeps its 5
closest guests, because every cable costs money. Before (after fix 1) → after:

| Building (layout) | Found within 100 m | Legal guests | Wired guests | Left to grid, legal | Left to grid, wired | Legal, no fee | Legal, €25 | Wired |
|---|---|---|---|---|---|---|---|---|
| cem_marbella (540_neat) | unchanged: 0 | 0 | | 700,487 | 700,487 | A −€148,201, 16.1 yr | A −€148,201, 16.1 yr | A −€148,201, 16.1 yr |
| cem_bogatell (540_neat) | unchanged: 2 | 2 | | 2,771 | 694 | B €14,095, 8.6 yr | B €13,038, 8.8 yr | A €475, 12.5 yr |
| esc_bogatell (540_neat) | 19 → 19 | 5 → 19 | 5 → 5 | 135,763 → 25,470 | 120,743 → 120,743 | A −€17,726, 14.0 yr → B €69,446, 9.3 yr | A −€17,726, 14.0 yr → A −€17,726, 14.0 yr | B −€16,657, 13.8 yr → B −€16,657, 13.8 yr |
| esc_pereiv (540_neat) | 28 → 28 | 5 → 28 | 5 → 5 | 23,554 → 17,358 | 18,829 → 18,829 | B €37,728, 9.5 yr → B €45,834, 9.0 yr | A €19,312, 10.8 yr → A €19,312, 10.8 yr | B €21,190, 11.2 yr → B €21,190, 11.2 yr |
| esc_marbella (540_max) | 149 → 149 | 5 → 0 | 5 → 5 | 1,078 → 1,319 | 53 → 53 | A €12,804, 8.3 yr → A €12,804, 8.3 yr | A €12,804, 8.3 yr → A €12,804, 8.3 yr | A €12,804, 8.3 yr → A €12,804, 8.3 yr |
| sa65 (540_max) | unchanged: 37 | 0 | | 0 | 0 | A €12,709, 7.9 yr | A €12,709, 7.9 yr | A €12,709, 7.9 yr |
| p180 (540_neat) | 119 → 119 | 5 → 0 | 5 → 5 | 136 → 137 | 0 → 0 | A €80,171, 7.3 yr → A €80,171, 7.3 yr | A €80,171, 7.3 yr → A €80,171, 7.3 yr | A €80,171, 7.3 yr → A €80,171, 7.3 yr |
| atrium_22 (540_neat) | 55 → 55 | 5 → 0 | 5 → 5 | 320 → 321 | 0 → 0 | A €192,324, 8.3 yr → A €192,324, 8.3 yr | A €192,324, 8.3 yr → A €192,324, 8.3 yr | A €192,324, 8.3 yr → A €192,324, 8.3 yr |
| smart22 (540_neat) | unchanged: 71 | 0 | | 0 | 0 | A €19,999, 8.5 yr | A €19,999, 8.5 yr | A €19,999, 8.5 yr |
| one_parc (540_neat) | unchanged: 14 | 0 | | 0 | 0 | A €18,554, 8.6 yr | A €18,554, 8.6 yr | A €18,554, 8.6 yr |
| mediatic (540_neat) | 18 → 18 | 5 → 0 | 5 → 5 | 17 → 17 | 0 → 0 | A €82,062, 7.4 yr → A €82,062, 7.4 yr | A €82,062, 7.4 yr → A €82,062, 7.4 yr | A €82,062, 7.4 yr → A €82,062, 7.4 yr |

- **Escola Bogatell**: 5 → 19 legal guests. They now use 142,362 kWh a year instead of 64,238. B with no fee goes
  from −€35,175 to **+€69,446** (9.3 yr) and beats A.
- **Escola Pere IV**: 5 → 28 legal guests; B (no fee) €37,728 → €45,834.
- **Escola La Mar Bella and the offices**: 0 legal guests. Without any guest they already send less than 5% of their
  solar to the grid (Escola La Mar Bella 4.99%), so the rule adds none. Their best option was already A.
- Escola Bogatell and Escola Pere IV still send 11.8% and 13.8% to the grid with every candidate added: they run
  out of candidates before reaching 5%.
- **Fixed later the same day:** the €25 fee counted **every flat** in a guest building, while the demand counts 40% of
  the flats joining (`JOIN_RATE`, ASSUMPTION): Escola Bogatell had 1,078 members (€26,950 a year). See "Fee members
  follow the 40% join rate" at the end of this section.

### Fix 3: why B lost at Escola Bogatell (legal, no fee, 5 guests)

Not an accounting error: it is how fixed shares work, so it is kept, and the Sharing tab says it in one line.
Year 1, typical prices: A earned €15,504 (own use €9,738 + grid €5,765), B earned €14,243 (own use €6,308 + guests
€7,232 + grid €703).

1. **The school used less of its own solar.** The host-first rule gives it the same 32.5% of the output every hour
   (its yearly self-use share). In sunny hours it needs more than 32.5% but cannot take it, so it used 48,860 kWh
   of its solar instead of 70,435: 21,575 kWh fewer, each worth the full PVPC (−€3,431 a year).
2. **The guests' unused share left the owner's books.** The 5 guests got 67.5% of every hour's output but used
   only 64,238 kWh. Their unused 82,017 kWh goes to the grid and is credited on **their own** bills (collective
   self-consumption), not the owner's. In A the owner sold all 146,256 kWh of surplus (−€5,062 a year of grid
   income).
3. The guests paid €7,232 for what they used (PVPC −10%), less than the €8,493 lost above. The net meter (€500) and
   fee (€0) are not the cause.

Fix 2 removes most of cause 2: with 19 guests, only 3,894 kWh of the guests' shares go unused. Cause 1 remains with
any fixed shares; hourly coefficients would address it (on hold).

### Per building and layout after the fixes (base scenario)

Bold = positive NPV. Left after 100 m guests: legal route (fixed shares, no cap) / wired (5 closest).

#### Complex Esportiu Municipal La Mar Bella

| Layout | Panels / kWp | kWh a year | Used on site | Surplus kWh | Left after 100 m guests, kWh (legal / wired) | Best: legal, no fee | Best: legal, €25 fee (ASSUMPTION) | Best: wired |
|---|---|---:|---:|---:|---|---|---|---|
| Neat, 540 W | 1,156 / 624.24 | 855,713 | 18.1% | 700,487 | 700,487 / 700,487 | A −€148,201, 16.1 yr | A −€148,201, 16.1 yr | A −€148,201, 16.1 yr |
| Fill, 540 W | 1,286 / 694.44 | 951,923 | 16.4% | 795,893 | 795,893 / 795,893 | A −€181,610, 16.5 yr | A −€181,610, 16.5 yr | A −€181,610, 16.5 yr |
| Neat, 420 W | 1,546 / 649.32 | 890,138 | 17.5% | 734,591 | 734,591 / 734,591 | A −€160,052, 16.3 yr | A −€160,052, 16.3 yr | A −€160,052, 16.3 yr |
| Fill, 420 W | 1,700 / 714.0 | 978,713 | 16.0% | 822,496 | 822,496 / 822,496 | A −€190,978, 16.7 yr | A −€190,978, 16.7 yr | A −€190,978, 16.7 yr |

#### Complex Esportiu Municipal Bogatell

| Layout | Panels / kWp | kWh a year | Used on site | Surplus kWh | Left after 100 m guests, kWh (legal / wired) | Best: legal, no fee | Best: legal, €25 fee (ASSUMPTION) | Best: wired |
|---|---|---:|---:|---:|---|---|---|---|
| Neat, 540 W | 48 / 25.92 | 34,138 | 34.3% | 22,445 | 2,771 / 694 | **B €14,095, 8.6 yr** | **B €13,038, 8.8 yr** | **A €475, 12.5 yr** |
| Fill, 540 W | 88 / 47.52 | 61,781 | 20.1% | 49,366 | 11,644 / 9,877 | **B €15,113, 9.9 yr** | **B €14,056, 10.1 yr** | B −€14,071, 15.4 yr |
| Neat, 420 W | 76 / 31.92 | 41,792 | 28.6% | 29,830 | 4,307 / 2,574 | **B €15,448, 8.9 yr** | **B €14,391, 9.1 yr** | A −€5,291, 14.9 yr |
| Fill, 420 W | 136 / 57.12 | 72,847 | 17.3% | 60,270 | 16,742 / 14,828 | **B €12,278, 10.7 yr** | **B €11,221, 10.8 yr** | B −€15,257, 15.3 yr |

#### Escola Bogatell

| Layout | Panels / kWp | kWh a year | Used on site | Surplus kWh | Left after 100 m guests, kWh (legal / wired) | Best: legal, no fee | Best: legal, €25 fee (ASSUMPTION) | Best: wired |
|---|---|---:|---:|---:|---|---|---|---|
| Neat, 540 W | 316 / 170.64 | 216,691 | 32.5% | 146,256 | 25,470 / 120,743 | **B €69,446, 9.3 yr** | A −€17,726, 14.0 yr | B −€16,657, 13.8 yr |
| Fill, 540 W | 466 / 251.64 | 314,036 | 23.7% | 239,756 | 30,525 / 211,536 | **B €95,099, 9.5 yr** | A −€62,125, 16.3 yr | B −€58,502, 15.8 yr |
| Neat, 420 W | 418 / 175.56 | 224,971 | 31.5% | 154,062 | 25,967 / 128,236 | **B €74,270, 9.2 yr** | A −€18,626, 14.0 yr | B −€17,260, 13.9 yr |
| Fill, 420 W | 608 / 255.36 | 320,258 | 23.2% | 245,805 | 30,802 / 217,447 | **B €98,648, 9.5 yr** | A −€63,037, 16.3 yr | B −€59,275, 15.8 yr |

#### Escola Pere IV

| Layout | Panels / kWp | kWh a year | Used on site | Surplus kWh | Left after 100 m guests, kWh (legal / wired) | Best: legal, no fee | Best: legal, €25 fee (ASSUMPTION) | Best: wired |
|---|---|---:|---:|---:|---|---|---|---|
| Neat, 540 W | 184 / 99.36 | 125,565 | 45.7% | 68,141 | 17,358 / 18,829 | **B €45,834, 9.0 yr** | **A €19,312, 10.8 yr** | **B €21,190, 11.2 yr** |
| Fill, 540 W | 314 / 169.56 | 203,813 | 31.4% | 139,759 | 23,324 / 72,376 | **B €51,787, 10.0 yr** | A −€33,518, 15.4 yr | B −€7,769, 13.3 yr |
| Neat, 420 W | 228 / 95.76 | 121,677 | 46.7% | 64,888 | 16,941 / 16,998 | **B €45,201, 9.0 yr** | **A €21,639, 10.6 yr** | **A €21,639, 10.6 yr** |
| Fill, 420 W | 440 / 184.8 | 219,519 | 29.6% | 154,584 | 24,232 / 84,902 | **B €53,009, 10.1 yr** | A −€43,451, 16.1 yr | B −€15,633, 13.7 yr |

#### Escola La Mar Bella

| Layout | Panels / kWp | kWh a year | Used on site | Surplus kWh | Left after 100 m guests, kWh (legal / wired) | Best: legal, no fee | Best: legal, €25 fee (ASSUMPTION) | Best: wired |
|---|---|---:|---:|---:|---|---|---|---|
| Neat, 540 W | does not fit | | | | | | | |
| Fill, 540 W | 40 / 21.6 | 26,417 | 95.0% | 1,319 | 1,319 / 53 | **A €12,804, 8.3 yr** | **A €12,804, 8.3 yr** | **A €12,804, 8.3 yr** |
| Neat, 420 W | does not fit | | | | | | | |
| Fill, 420 W | 54 / 22.68 | 27,654 | 94.3% | 1,581 | 1,290 / 81 | **A €13,246, 8.4 yr** | **A €13,246, 8.4 yr** | **A €13,246, 8.4 yr** |

### Guests and best option (base scenario, main layout)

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

### Fee members follow the 40% join rate (4 Dec 2026, later)

The €25 per member fee now counts, for each estimated home building, round(flats × 0.4) members (at least 1): the
same households the demand assumes (ASSUMPTION, SOURCES.md). Before, it counted every flat. CEP9's real list of 30
homes is unchanged. Only the €25 route changes; base scenario, main layout:

| Building (main layout) | Legal members (every flat → 40% of flats) | €25 fee a year | B, legal €25 fee | Best, legal €25 fee |
|---|---|---|---|---|
| Complex Esportiu Municipal La Mar Bella | no legal guests | — | — | A −€148,201, 16.1 yr (unchanged) |
| Complex Esportiu Municipal Bogatell | 3 → 3 | €75 → €75 | €13,038 → €13,038 | B €13,038, 8.8 yr → B €13,038, 8.8 yr |
| Escola Bogatell | 1,078 → 437 | €26,950 → €10,925 | −€310,386 → −€84,531 | A −€17,726, 14.0 yr → A −€17,726, 14.0 yr |
| Escola Pere IV | 789 → 321 | €19,725 → €8,025 | −€232,170 → −€67,270 | A €19,312, 10.8 yr → A €19,312, 10.8 yr |
| Escola La Mar Bella | no legal guests | — | — | A €12,804, 8.3 yr (unchanged) |
| Sancho de Ávila 65 (SA65) | no legal guests | — | — | A €12,709, 7.9 yr (unchanged) |
| Pallars 180 (P180) | no legal guests | — | — | A €80,171, 7.3 yr (unchanged) |
| ATRIUM 22@ Business Park | no legal guests | — | — | A €192,324, 8.3 yr (unchanged) |
| Smart 22@ | no legal guests | — | — | A €19,999, 8.5 yr (unchanged) |
| One Parc Central | no legal guests | — | — | A €18,554, 8.6 yr (unchanged) |
| MediaTIC | no legal guests | — | — | A €82,062, 7.4 yr (unchanged) |

The fee is now 2.5 times smaller at the two schools, but B on the €25 route is still far below A, because hundreds
of members at €25 a year cost more than the guests pay. With no fee, B stays best (€69,446 and €45,834).
