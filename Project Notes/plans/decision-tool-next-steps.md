# From pipeline to decision tool: next steps, demo website and who does what

Team 1 (Breno, Sindhu, Daria) · rewritten 26 Nov 2026 after Breno's comments. It's based on a read
of the group repo `Rooftops_RePowered_OperableFutures2026_Team1` (Breno's laptop copy, nothing edited).

**The goal in one line.** A large roof owner (for example a business closed at weekends) types an
address and gets one clear answer: *what to do with the solar the building doesn't use itself:
store it in a battery, sell it to a community of neighbours, or sell it to the grid*. It also gets
what each choice costs, earns, and returns over the system's life, with every number labelled
measured, modelled or ASSUMPTION.

Contents: 1. What the repo holds · 2. The three options and their costs (tasks 6 and 8) ·
3. The other tasks · 4. Demo website plan · 5. Who does what · 6. Order of work · 7. Commands ·
8. Sources

---

## 1. What the repo holds today

| Folder | What | State |
|---|---|---|
| `breno_pipeline/pipeline/` | Breno's V2 roof-surplus tool, 9 steps (01 host, 02 roof and existing panels, 03 hourly solar, 04 host use, 05 neighbours' use, 06 prices and battery, 07 match and share, 08 money, 09 website data) | Working, 86 offline tests. Main case CEP9 |
| `breno_pipeline/website/` | Results page for one roof, every number tagged | Works on CEP9 demo data. Not online from the group repo yet |
| `pipeline/`, `website/` (top level) | V1 group work: Eixample co-investment communities, and the 3D map from Daria's design | Done for V1. Its business model (co-investment) was replaced by "the owner sells the surplus" |
| `website_matchsol/` | Hourly matching prototype | Parked. Its logic now lives in steps 07-08 |

Already done: the **panel catalogue** (`step02_pv_capacity/panels.csv`: 420 W and the real CEP9 540 W)
and the **rectangle detection** of existing panels (`existing_panels.py`; 105 panels found vs 108 in
the CEP9 tender).

Not in the repo yet: Sindhu's A160 work (it's in her own repo) and Daria's
generation-vs-consumption work beyond the V1 website.

---

## 2. Tasks 6 and 8: the three options, what they cost, and how to compare them

### 2.1 The three options (task 8)

All three start from the **same panels on the same roof**. The host uses what it can, and they
differ only in what happens to the surplus:

| | Option | Where the surplus goes | Owner earns from the surplus |
|---|---|---|---|
| **A** | **Sell to the grid** | Compensated on the host's bill (under 100 kW) or sold on the market (over 100 kW) | ~€0.04-0.10/kWh, capped (see 2.2) |
| **B** | **Share with a community** | Neighbours buy it below their grid price | (1 − 10%) × PVPC of the hour, ~€0.09-0.18/kWh |
| **C** | **Optimal battery** | Stored and used by the host in the evening; anything left goes to the grid as in A | The host's own evening price, minus battery losses and cost |

(An optional 4th bar, **B + C**, community plus battery, is cheap to add because `battery_agent.py`
already runs it.)

We don't compare fixed and hourly shares here. For option B the tool just uses its best sharing
(wired mode, or legal hourly shares where cables aren't possible). How the community is
*connected* only changes the cost lines below.

### 2.2 Cost book (task 6)

All figures were read on 26 Nov 2026. "ASSUMPTION" means we have no source yet. **Sindhu** owns
turning this table into `docs/COSTS.md` + `costs.csv` and replacing the assumptions with an
installer quote.

**Panels (all options)**

| Item | Value | Source / status |
|---|---|---|
| Panels installed | €1,061/kWp central; €730 best case; €1,400 worst case | Already in `investment.py`: Marblanc Solar (10 quotes, 2025); APPA 2024 p.13; €1,400 is an ASSUMPTION |
| Upkeep | €15/kWp/yr | ASSUMPTION, close to NREL ATB 2024 (~US$19) |
| Panel degradation | 0.5%/yr | **ASSUMPTION** (typical datasheet warranty; Sindhu to cite a datasheet, e.g. the CEP9 JA Solar 540 W) |
| Inverter replacement | once, around year 12-15, ~€100/kWp | **ASSUMPTION** (needs a source) |

**Option A: grid**

| Item | Value | Source / status |
|---|---|---|
| Compensation price (simplified compensation, ≤100 kW) | €0.04-0.10/kWh; typical €0.06 (Endesa, Repsol, Naturgy 0.06; Octopus 0.04) | Selectra, updated 9 Feb 2026; Endesa Solar Plus page |
| **Cap** | The discount can't be more than the energy you bought from the grid that month, and is never paid out in cash. It also can't be taken off taxes or grid fees | Selectra ("limitado al importe de la energía consumida", "nunca... saldo negativo"); Endesa ("límite de compensación") |
| Over 100 kW | Must register as a producer and sell at the market price (OMIE) | Selectra, Endesa ("trámite complejo"). The repo already uses OMIE for export |
| Extra cost | None beyond the panels | — |

The cap matters a lot for our user. **A business closed at weekends and in August makes its biggest
surplus in exactly the months and days when its own bill is smallest**, so a lot of compensation
is simply lost. The tool must apply the cap month by month, which `investment.py` doesn't do yet.

**Option B: community**

| Item | Value | Source / status |
|---|---|---|
| Sale price to guests | (1 − 10%) × PVPC of each hour | Team choice (slider), already in steps 07-08 |
| **If wired directly:** cable in a buried tube | €24.46/m (5 × 10 mm² RZ1-K in a 75 mm tube, sand bed and guide wire; excavation and main backfill NOT included) | CYPE Generador de Precios, item IEL010, "costes directos", Spain, no VAT stated |
| Small cable on a surface | €1.45/m (2.5 mm² RV-K, materials €0.63 + labour €0.79) | CYPE item IEH012 (only useful inside a building) |
| Trench, excavation and repaving a city street | €100-200/m | **ASSUMPTION**: the biggest unknown. Sindhu to source (CYPE trench and paving items, or an installer quote) |
| Per guest: protection, switchgear, own meter | €1,500 each | **ASSUMPTION** |
| **If shared through the grid (legal route, RD 244/2019):** net generation meter | 1 per installation, owned or rented from the distributor; € not published | IDAE Guía Autoconsumo Colectivo v2.1 (Jul 2024), §3.1. € is an ASSUMPTION: €500 |
| Legal route: sharing agreement and coefficient file | Every member signs; filed by each member, by their retailer, or by one "gestor de autoconsumo" | IDAE guide §3.2.2. No fee published |
| Legal route: manager's fee | €0-50 per member per year | **ASSUMPTION**: no figure found (OCU, Mar 2026, gives none) |
| Legal route: reach | 500 m, or 2,000 m for rooftop PV | IDAE guide §3.1 (after RDL 20/2022) |

Note: in Spain a private cable across a public street isn't a normal option. That's why the legal
route exists. Wires are realistic inside one plot or between buildings that touch, and in other
cities' rules.

**Option C: battery**

| Item | Value | Source / status |
|---|---|---|
| **Installed battery, building scale (C&I)** | ~241 kWh system: **€460-720/kWh**; ~422 kWh: €400-610; 1 MWh: €330-530 | pvb.com, "C&I BESS total installed cost Europe", updated Jun 2026 (a vendor blog, no VAT stated) |
| Battery hardware only | €140-200/kWh | Same page. **This is roughly what the repo's €195/kWh is**: a shop price for the box, not an installed system |
| Utility-scale reference | US$125/kWh all-in (Oct 2025), 4-hour and longer plants | Ember. Not comparable to a building battery; shown only as a floor |
| Upkeep | 2.5% of capex/yr | Already in the repo [NREL ATB 2024] |
| Round trip, cycle life, calendar life | 85%; 2,400 cycles; 15 years | Already in the repo [NREL ATB 2024, PNNL 2022] |
| Replacement | Once within a 25-year analysis (year ~15) | Follows from the 15-year life. Price at replacement = today's, ASSUMPTION |
| Permits | Same licence as the panels if it sits at the generator | IDAE guide §3.0 |

**Important finding.** The repo's battery price (€195/kWh) is the price of the box. An installed
building battery is about **2.5-3.5 times that**. Even at €195 the earlier tests found no battery
size that pays. At €460-720 the battery option will very probably lose to the other two unless
prices fall or the host has a big evening load. The tool should *show* this, and also show the
break-even price it already computes.

**Money settings (all options)**

| Item | Value | Status |
|---|---|---|
| Analysis life | 25 years | ASSUMPTION (typical panel warranty) |
| Discount rate | 5%/yr central, with 3% and 8% as cases | **ASSUMPTION** |
| Electricity price change | 0% central (2023-2025 average PVPC), ±2%/yr as cases | ASSUMPTION |

### 2.3 How to compare them: the ROI method (Breno builds `step08_compare_investment/roi.py`)

For each option and each year *t* = 1 … 25:

- **Cash in** = host's own-use savings + surplus income (A: capped compensation; B: guest sales;
  C: extra own-use savings from the battery + capped compensation for the rest), × (1 − 0.5%)^t
  for panel ageing
- **Cash out** = upkeep (panels, plus the battery for C), plus one-off replacements (inverter around
  year 13; battery in year 15 for C)
- **Capex** (year 0) = panels + the option's extras (A: none; B: cable × metres + per-guest kit, or
  meter + set-up for the legal route; C: battery kWh × installed €/kWh)

Then for each option:

- **NPV** = −capex + Σ (cash in − cash out) / (1 + r)^t
- **ROI over the life** = (Σ cash in − Σ cash out − capex) / capex (undiscounted; say so on the page)
- **Simple payback** and **discounted payback** (the year cumulative cash crosses zero)
- **Where the money comes from**: a stacked bar of own use, surplus income, minus costs (task 6's
  "where is the user making money?")

**The "line of optimal decision" (task 8):** one chart with **cumulative cash over 25 years** for A,
B and C. Each line starts below zero at its capex and climbs. Where a line crosses zero is its
payback, and the highest line at year 25 is the best choice. Under it, one sentence:
*"Recommended: share with 3 neighbours. Payback 7 years, NPV €X, ROI Y% over 25 years. A battery would
pay only below €Z/kWh installed, and wires only if the guests are within N m."*

Two **break-even lines** make the answer honest and easy to read:
- **Battery:** installed €/kWh at which C = A (`battery_size.py` already gives a break-even price).
- **Wires:** the longest cable B can afford = (B's extra income per year over A) × 14.09 ÷ (€ per m),
  where 14.09 is the 25-year, 5% annuity factor.

**Worked example to show the method (rough: old CEP9 run, 53.3 kWp, estimated use, not a result):**
in the step 07 README, the best community earns the owner €8,090/yr against €6,728/yr alone,
so **€1,362/yr extra**. Over 25 years at 5% that is worth 1,362 × 14.09 ≈ **€19,200**.
At an ASSUMED €150/m for trench + cable that buys about **130 m of cable in total** (≈320 m at €60/m).
CEP9's members are spread over up to 2 km, so **wires can't pay for CEP9; the legal route
(a meter and some paperwork) can**. This kind of sentence is what the decision tool should print.

**Changes needed in the code (Breno):**
1. `roi.py`: the method above, reading the step 06/07 outputs and `costs.csv`.
2. Apply the **monthly compensation cap** for option A (needs the host's monthly grid energy, which
   is already in step 04's table).
3. Option A at €0.06 compensation (≤100 kW) or OMIE (over 100 kW), set by the kWp.
4. Battery price from `costs.csv` (installed C&I range), not €195.
5. Option B's connection: `--connection wired --cable-m N` or `--connection legal`.
6. Write the results into `site_data.json` for the website (section 4).

---

## 3. The other tasks, briefly

**Task 1. Flatten the curve (research).** The repo already shows that PVPC is cheapest at 14-16 h
(~€0.09-0.10) and dearest at 20-22 h (~€0.20) (step 06 README, REE 2023-2025), and that real
offices and schools use only 32-40% of their day at 10-16 h (step 05 README, GoiEner). *To do:* a
1-2 page cited note on the duck curve in Spain, and one chart of the neighbourhood's grid import
on an average day for A, B and C (from `decisions_hourly.csv`). **Daria**.

**Task 2. Graphs and overlaps (solar and user).** *To do:* typical-day charts for a **weekday, a
weekend day and an August day** (solar vs host vs each guest, overlap shaded), plus one overlap %
per building. **Daria** (charts), **Breno** (the overlap number in step 07).

**Task 3. Whom to give the energy to (schedules).** *To do:* a host schedule input (days and hours
open, months closed) in step 04; a full Catastro guest search around CEP9 and A160; check the two
unchecked member positions in `examples/cep9_members.csv`. **Breno** (input and search),
**Daria** (schedules for homes and hotels at weekends from the GoiEner tables).

**Task 4. Energy sharing (focus).** This is the strongest part already: host alone uses 59% of the
CEP9 solar, the community 94-99% (step 07 README, modelled). CEP9 really uses fixed ~1% shares per
home and nothing hourly (`research/cep9/cep9-sharing.md`). *To do:* run option B for real on CEP9
and A160 and feed it into the ROI. Hourly vs fixed shares stays as a side note, not part of task 8.
**Breno**.

**Task 5. Community impact.** *To do:* an impact block in the website data: kWh kept in the
neighbourhood, CO₂ avoided (a sourced Spanish grid factor, e.g. REE's yearly figure), households
and buildings served, € saved by guests, and a rough scale-up to Barcelona's big roofs against the
~1 GWp 2030 goal. **Daria** (sources and text), **Breno** (numbers).

**Task 7. Optimise the sharing (next step).** The battery plan is a 48-hour linear program. The
price forecast isn't plugged in, and the repo's own test says a better forecast is worth only
about €3/yr. *To do (in order):* make the ROI choose the battery size and panel count that give
the best NPV; plug the forecast into dispatch so the "AI plans the battery" claim is true; leave a
learned controller for "future work". **Breno**.

**Task 9. UI.** See section 4.

---

## 4. Demo website plan

### Which site and where it is hosted

- **Use Breno's results page** (`breno_pipeline/website/`). It's plain HTML/JS with no build step,
  it already reads one data file, and every number is already tagged. The V1 3D map (`website/`)
  stays as a link ("See the Eixample map") instead of being merged, because it shows the old
  co-investment model.
- **Host it on GitHub Pages from the group repo.** Copy `breno_pipeline/.github/workflows/pages.yml`
  to `.github/workflows/pages.yml` at the top of the repo, with `path: breno_pipeline/website`.
  Then turn on Pages under Settings → Pages → Source: GitHub Actions. This needs an admin of the
  `iaac-maai` organisation, so ask the instructor early.
- **Fallback if the org won't turn on Pages:** Breno's V2 site already runs on Pages
  (brenosouzasader-arch.github.io/research_studio_team_1_V2). Push the same `website/` folder
  there for the demo.

### Pages (one page, answer first, then the "why")

| # | Section | Shows | Interactive | Owner |
|---|---|---|---|---|
| 1 | **Your answer** | The recommendation card: which option, € a year, payback, NPV, ROI, one roof picture | — | Daria (design), Breno (data) |
| 2 | **Three options** | The cumulative-cash "line of optimal decision" for A/B/C, the "where the money comes from" bars, and the two break-even lines | Sliders: battery €/kWh, cable length, compensation €/kWh, guest discount. The JS recomputes NPV from the yearly numbers in `site_data.json`, the same way the guest-discount slider already works | Breno (maths in JS), Daria (charts) |
| 3 | **Your roof** | Panel layout, kWh, existing panels, check against the real CEP9 system | Layout switch (exists) | Sindhu |
| 4 | **When you have spare solar and who can use it** | Weekday / weekend / August overlaps, the chosen neighbours on a small map | Day-type switch | Daria |
| 5 | **Impact** | kWh kept local, CO₂, households served, the flatten-the-curve chart | — | Daria |
| 6 | **How we got this** | The 9 steps in short, the cost book, sources | — | Everyone (their own steps), Sindhu (cost book) |

The current sections (property, roof, surplus, neighbours, prices, battery, money, sources)
become sections 3-6 or are merged into them. Nothing is computed on a server: the pipeline runs
on the laptop and writes `site_data.json`.

### Steps in order

1. **Costs in** (Sindhu): `costs.csv` + `docs/COSTS.md` from section 2.2.
2. **ROI engine** (Breno): `roi.py`, the compensation cap, rerun CEP9 with 540 W "best blocks"
   (section 7), export A/B/C yearly cash flows to `site_data.json`.
3. **Wireframe** (Daria): sections 1-2 as a sketch, agreed by all three in a 15-minute call
   *before* coding.
4. **Build sections 1-2** (Daria front end, Breno maths), then 3-6 (each owner).
5. **Go online** (Breno): the Pages workflow at the top level, or the fallback.
6. **Hallway test** (Daria): two people who don't know the project. Can they say what the owner
   should do within 2 minutes? Fix what confused them.
7. **Second case** (Sindhu + Breno): A160 through the same run, a switch on the page if time
   allows.
8. **Freeze** the day before the demo: tag a release, and keep a screen recording as a backup.

---

## 5. Recommended split of work

Each person owns **one part of the tool, one part of the website and one part of the
presentation**, matching their research area. Each person has roughly the same amount: one code
or data deliverable, one website section, one research write-up.

| | **Breno** (how energy is shared) | **Sindhu** (panels and installation) | **Daria** (generation vs consumption) |
|---|---|---|---|
| Instructor tasks led | 4 sharing, 7 optimisation, 8 the three-option ROI | 6 economics (the cost book), roof side of 2 | 1 flatten the curve, 2-3 overlaps and schedules, 5 impact, 9 UI |
| Code / data deliverable | `roi.py` (NPV, ROI, payback, break-evens, monthly compensation cap); option B runs for CEP9 and A160; `site_data.json` export | `costs.csv` + `docs/COSTS.md` (every cost with a source or ASSUMPTION); installer quote request (panels, battery, cable, trench); A160 roof run and the CEP9 panel check | Overlap charts (weekday/weekend/August); flatten-the-curve chart from `decisions_hourly.csv`; impact numbers with a sourced CO₂ factor |
| Website deliverable | Section 2 maths (sliders recompute NPV); hosting on Pages | Section 3 "Your roof" and the cost-book part of section 6 | Wireframe and look of the whole page; sections 1, 4 and 5 |
| Research write-up | How the three options compare and why (1-2 pages) | What installing each option involves: panels, battery, cables, the legal meter and paperwork (1-2 pages) | Flatten the curve and the community impact (1-2 pages) |
| Presents | "What should the owner do?" (the decision line) | "What it costs to build" | "Why it matters: curve and impact" + the live UI |

Hand-offs to agree on: Sindhu's `costs.csv` goes into Breno's `roi.py` (agree the column names on
day 1); Breno's `site_data.json` goes into Daria's sections (agree the field names after the
wireframe); Daria's schedules go into Breno's guest search.

---

## 6. Order of work

| # | Do | Who | Depends on |
|---|---|---|---|
| 1 | Cost book `costs.csv` (start from section 2.2) and send the installer quote request | Sindhu | — |
| 2 | Rerun CEP9 with 540 W best blocks and re-export (section 7) | Breno | — |
| 3 | Page wireframe agreed by all three | Daria | — |
| 4 | `roi.py` with the cap, break-evens and A/B/C cash flows | Breno | 1 (can start with the table in 2.2) |
| 5 | Overlap and flatten-the-curve charts | Daria | 2 |
| 6 | Sections 1-2 built and online | Daria + Breno | 3, 4 |
| 7 | Sections 3-6 | Sindhu, Daria, everyone | 5, 6 |
| 8 | A160 as a second case | Sindhu + Breno | 4 |
| 9 | Hallway test and fixes, then freeze | Daria (test), all (fixes) | 6, 7 |

Waiting on outside answers (not blocking): CEP9 meter data, an installer quote, the Google Solar
benchmark (script ready, needs Breno's API key), and the A160 data request email.

---

## 7. Commands: rerun CEP9 with the current panels (Breno, PowerShell)

These assume the price file and CEP9 roof outputs are already in `breno_pipeline\pipeline\data\`.

```
cd C:\Users\breno\OneDrive\Desktop\Rooftops_RePowered_OperableFutures2026_Team1\breno_pipeline\pipeline
.venv\Scripts\Activate.ps1
python -m step04_read_host_demand.host_table --solar examples\cep9_both\cep9_hourly_540_best.csv --host-kind school --host-floor-m2 1811.7 --building-id cep9 --out data\host\cep9
python -m step06_prices_and_battery.battery_size --host-dir data\host\cep9 --compare-types --out data\battery\cep9
python -m step07_share_energy.optimise --host-dir data\host\cep9 --lat 41.40458605 --lon 2.20067448 --candidates-csv examples\cep9_members.csv --mode wired --max-distance 2000 --join-rate 1 --out data\match\cep9_wired
python -m step07_share_energy.battery_agent --host-dir data\host\cep9 --neighbours-dir data\match\cep9_wired --prices-dir data\prices --out data\sharing\cep9
python -m step08_compare_investment.investment --sharing-dir data\sharing\cep9 --kwp 65.88 --out data\investment\cep9
```

Then run step 09's `export_site_data` command from `step09_publish_report/README.md`.

Why 540 W "best blocks": in `examples\cep9_both\cep9_yield.json` it's the closest to the real
system (122 panels, 65.88 kWp, 89,284 kWh/yr, against the real 108 panels, 58.32 kWp,
73,750 kWh/yr). The battery price in `battery_types.py` is still €195/kWh; change it after step 1
of section 6.

---

## 8. Sources

New for this version (read 26 Nov 2026):
- CYPE Generador de Precios, item IEH012, 0.6/1 kV cable (€1.45/m, 2.5 mm²): https://generadordeprecios.info/rehabilitacion/Instalaciones/Electricas/Cables/IEH012_Cable_electrico_de_0_6_1_kV_de_tens.html. Backs up the surface cable cost.
- CYPE Generador de Precios, item IEL010, buried supply line (€24.46/m, 5G10 mm² in a tube, excavation not included): https://generadordeprecios.info/obra_nueva/Instalaciones/Electricas/Lineas_generales_de_alimentacion/Linea_general_de_alimentacion.html. Backs up the buried cable cost.
- Selectra, "Compensación de excedentes", updated 9 Feb 2026: https://selectra.es/autoconsumo/normativa/compensacion. Backs up €0.04-0.10/kWh, the cap rule, and producer registration over 100 kW.
- Endesa, "Compensación de excedentes": https://www.endesa.com/es/luz-y-gas/autoconsumo-endesa/compensacion-excedentes.html. Backs up €0.06 and the "límite de compensación".
- pvb.com, "How much does a C&I BESS really cost in 2026? Europe", updated Jun 2026: https://www.pvb.com/blog/how-much-does-a-ci-bess-really-cost-in-2026-europe-total-installed-cost-guide-for-cfos-updated-june-2026/. Backs up installed €460-720/kWh (241 kWh) down to €270-450 (5 MWh+), and hardware €140-200/kWh. A vendor's blog: replace it with a quote.
- Ember, all-in utility BESS US$125/kWh (Oct 2025): https://ember-energy.org/?p=17720. Utility-scale floor only.
- IDAE, Guía de Autoconsumo Colectivo v2.1, Jul 2024: https://idae.es/sites/default/files/documentos/publicaciones_idae/Guia-Autoconsumo-Colectivo/20240709_Guia_Autoconsumo_Colectivo_v2.1.pdf. Backs up the net generation meter, the sharing agreement, the gestor, the 500 m / 2 km reach, and the battery under the same licence.
- OCU, "Autoconsumo colectivo", 23 Mar 2026: https://www.ocu.org/vivienda-y-energia/paneles-fotovoltaicos/informe/autoconsumo-colectivo. Example project costs. No manager fee given.

Not found (so they're ASSUMPTIONS above): trench and repaving €/m in a city street, the per-guest
kit, the meter price, the gestor fee, the inverter replacement, panel degradation, C&I battery
upkeep beyond NREL's 2.5%, and the discount rate.

From the repo (unchanged): step READMEs for steps 02-09, `investment.py`, `dispatch.py`,
`optimise.py`, `baseline_profiles.py`, `examples/cep9_actual.json`, `examples/cep9_both/cep9_yield.json`,
`docs/SOURCES.md`, and `/mnt/project-files/research/cep9/cep9-sharing.md`. Repo numbers quoted
(59%/94-99%, €3/yr, €8,090 vs €6,728, PVPC hours, GoiEner shapes) are modelled on estimated
building use, not meters.
