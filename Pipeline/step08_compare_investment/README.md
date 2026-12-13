# Step 08: Compare investment

**Question this step answers:** the owner pays for the panels. What is the best thing to do with the solar the host doesn't use itself, and does it pay back over 25 years?

**Roadmap:** input = installed costs, O&M, tariffs, compensation â†’ output = incremental benefit, self-consumption ratio, payback and sensitivities.

The main tool is `roi.py` (added 27 Nov 2026). The older `investment.py` is described at the end.

## The three options

The owner pays for the panels and keeps them. The host uses what it can; that part is the same in every option. The options differ only in what happens to the **surplus**, the solar the host doesn't use:

| Option | What happens to the surplus | Where its kWh and â‚¬ come from |
|---|---|---|
| **A** grid | Sold to the grid | step 04 `host_table.csv` (self-consumed and surplus kWh per hour), priced with step 06's hourly PVPC |
| **B** neighbours | Sold to a group of neighbours at (1 âˆ’ discount) Ã— the PVPC of each hour (default discount 10%); what they don't take goes to the grid. **Legal route: fixed shares** every hour; only the host's unused share earns the owner compensation. **Wired: the battery agent** splits each hour | legal: step 07 `fixed_share_summary.json`; wired: step 07 `battery_agent_summary.json`, the "without battery" run. Guests from step 07 `shortlist.csv` |
| **C** battery | A battery at the host stores it for the host's own later use (charged only from the panels); what is left goes to the grid as in A | step 06 `battery_sizing.json`, one row per battery size |
| **B+C** both | Neighbours and a battery. **Wired only**: no B+C with fixed shares (team decision, 2 Dec 2026) | step 07 `battery_agent_summary.json`, "sizing with guests" |
| **REF** CEP9 real terms | For reference only, never recommended. Each member gets a fixed share of every hour's output, given for free (CEP9: host 0.30, Maria Espinalt 0.13, Can Felipa 0.13, fire station 0.14, 30 homes 0.30 [CEP9, 27 Nov 2026]). The owner gets only the host's own share Ã— PVPC, plus compensation for the part of that share the host doesn't use. Legal-route costs apply | step 07 `agreed_shares_summary.json` (`--agreed-dir`): the host's share; host kWh = `host_table.csv` Ã— that share |

All options use the same panels. `roi.py` simulates nothing: it reads what steps 04, 06 and 07 already worked out, and adds the money over 25 years.

**Battery size (C and B+C):** of the sizes step 06/07 ran (5 to 200 kWh), the one with the **highest NPV**, counting replacements. Not the one with the best "net per year".

**How guests are linked (B and B+C), `--connection`:**
- `legal`: Spanish collective self-consumption, no cable. Extra cost: a net generation meter once [IDAE GuÃ­a Autoconsumo Colectivo], and a yearly manager fee **per member (supply point)**, because each home signs the sharing agreement. A "home" candidate with N dwellings is N members; members = host + guests. The CEP9 "30 homes" are 30 members, so CEP9 has 34. CEP9 itself pays **no** manager fee: the Barcelona Energy Agency prepares the coefficient file [CEP9, 27 Nov 2026]. Use `--manager-fee-eur-per-member 0` for that.
- `wired`: a cable from the host to the guests. Extra cost: cable length Ã— (cable + trench and repaving per metre), plus **one connection kit per guest building**: a block of 30 homes is one building, one kit. Cable length = `--cable-m`, or by default the sum of the guests' straight-line distances Ã— 1.3 (**ASSUMPTION**: streets aren't straight).

**Since 2 Dec 2026 the two routes use different kWh**, not only different costs:
- **legal**: fixed shares every hour, from step 07 `fixed_shares.py`. `roi.py` refuses a legal run unless `--sharing-dir` holds a `fixed_share_summary.json` whose shares have a source (`allocation_method` "verified_fixed_coefficients") or come from the stated host-first rule ("assumed_fixed_coefficients", ASSUMPTION, 2 Dec 2026; A160). The summary records which one in `sharing_allocation_method` and `sharing_shares_source`. A160's results for low, base and high are in [`Project Notes/references/A160_INTEGRATION_2DEC.md`](../../Project Notes/references/A160_INTEGRATION_2DEC.md). The battery agent's file is refused, because its hourly split needs wires. A, B, C and REF then rest on one rule: A = host share 1, C = host share 1 plus a battery, B = the agreed shares, REF = the agreed shares given for free.
- **wired**: the battery agent's hourly split (host first, then guests), as before.
- Before 2 Dec 2026 the legal route used the battery agent's kWh too (**ASSUMPTION** of hourly coefficients). Those runs are kept locally in `data\roi\cep9_legal_flexible_historical` and `data\roi\cep9_legal_fee0_flexible_historical`.

## The formulas

**Money in, year 1**
- **own use** = kWh the host gets from the roof Ã— PVPC of that hour (with C and B+C this includes what the battery gives back)
- **guest sales** = what the guests pay (B and B+C)
- **grid income**:
  - up to 100 kW (simplified compensation [Selectra compensaciÃ³n, Endesa compensaciÃ³n]), for each month: min(exported kWh Ã— â‚¬0.06, â‚¬ of grid energy the host still bought that month). **The rest is lost**: no cash, and it can't be taken off taxes or grid fees. This hurts hosts that are closed at weekends and in August, when they export a lot and buy little. `roi.py` reports how many â‚¬ the cap throws away.
  - over 100 kW: exported kWh Ã— the OMIE (wholesale) price of each hour, no cap.

**Cash flow, year t = 1 â€¦ 25**
```
cash_in_t  = money in, year 1 Ã— (1 âˆ’ degradation)^(tâˆ’1) Ã— (1 + price change)^(tâˆ’1)
cash_out_t = panel upkeep + the option's yearly costs + replacements due that year
year 0     = âˆ’(panel capex + the option's capex)
```
Replacements: the inverter once in year 13; a battery every whole number of years of its life (life = the shorter of 15 years and 2,400 cycles Ã· cycles a year, from `battery_types.py`), at today's price. No battery is bought in the last year, and nothing is left over at the end (**ASSUMPTIONS**). Upkeep doesn't rise with prices.

**Results for each option**
- **NPV** = Î£ (cash_in_t âˆ’ cash_out_t) Ã· (1 + r)^t âˆ’ capex, with r = the discount rate (5%). Money later is worth less than money now; NPV above 0 means it beats leaving the money at 5%.
- **ROI over the life** = (Î£ cash_in âˆ’ Î£ cash_out âˆ’ capex) Ã· capex. **Not discounted.**
- **simple payback** = capex Ã· (year-1 cash in âˆ’ year-1 cash out)
- **discounted payback** = the first year from which the discounted running total stays at or above 0. None if the NPV is below 0.
- **money breakdown** (for a stacked bar): own use, guest sales, grid income, upkeep, replacements, capex, over the 25 years.

**Break-evens**
- **battery break-even price**: the installed â‚¬/kWh at which the best battery (C) has the same NPV as A (found by bisection). "None" = a battery doesn't pay even if free.
- **max cable**: (NPV of B wired with 0 m of cable âˆ’ NPV of A) Ã· (â‚¬ per metre of cable + trench). At or below 0: wires never beat selling to the grid. Not given on a fixed-share (legal) run: wires would let the split change every hour, so read it from the wired run.

**Recommendation**: the option with the highest NPV, in one sentence.

**Sensitivity (tornado table)**: every cost in `costs.csv` that has a low and a high value is set to each in turn, and all options are run again. For each one we measure the **margin**: the NPV of the recommended option minus the best of the others. The three costs that change the margin most are listed, and "FLIPS" means a low or high value changes the recommendation.

## The costs (`costs.csv`)

One row per cost: `key, value, unit, low, high, source, status`. `status` is `sourced` or `ASSUMPTION`. Full links are in [Project Notes/references/SOURCES.md](../../Project Notes/references/SOURCES.md), section "Costs for the 25-year return". Keep the column names when you edit it (Sindhu will improve the values).

| Cost | Value (low-high) | Status and source |
|---|---|---|
| Panels, installed | â‚¬1,061/kWp (730-1,400) | sourced: Marblanc Solar 2025 average of 10 quotes; low APPA 2024 p.13; high is an ASSUMPTION |
| Panel upkeep | â‚¬15/kWp a year | ASSUMPTION, close to NREL ATB 2024 (US$19) |
| Panel degradation | 0.5% a year (0.4-0.7%) | ASSUMPTION, typical datasheet warranty |
| Inverter replacement | â‚¬100/kWp, once, in year 13 | ASSUMPTION |
| Grid compensation | â‚¬0.06/kWh (0.04-0.10) | sourced: Selectra (updated 9 Feb 2026); Endesa Solar Plus pays â‚¬0.06; read 26 Nov 2026 |
| Compensation limit | 100 kW | sourced: above it you register as a producer and sell at OMIE (Selectra, Endesa) |
| Cable, buried | â‚¬24.46/m | sourced: CYPE IEL010, RZ1-K 5G10 mmÂ² in a 75 mm tube, **without** excavation; read 26 Nov 2026 |
| Trench and repaving | â‚¬150/m (100-200) | ASSUMPTION, city street |
| Connection kit | â‚¬1,500 per guest building | ASSUMPTION: protection, switchgear, meter |
| Net generation meter (legal) | â‚¬500 | ASSUMPTION; the meter is required (IDAE guide v2.1 s3.1) but no price is published |
| Manager fee (legal) | â‚¬25 per member a year (0-50) | ASSUMPTION, no figure found. CEP9 pays â‚¬0 [CEP9, 27 Nov 2026]: `--manager-fee-eur-per-member 0` |
| Battery, installed | â‚¬590/kWh (460-720) | sourced: pvb.com, Europe C&I battery of ~241 kWh, updated June 2026 (vendor blog); read 26 Nov 2026 |
| Battery upkeep | 2.5% of its cost a year | sourced: NREL ATB 2024 |
| Analysis period | 25 years | ASSUMPTION, typical panel warranty |
| Discount rate | 5% (3-8%) | ASSUMPTION |
| Price change | 0% a year (âˆ’2% to +2%) | ASSUMPTION |

Step 06's `battery_types.py` reads the battery price from this file too. To change it, edit `costs.csv`.

Other **ASSUMPTIONS** in `roi.py` (listed in SOURCES.md):
- The cap compares the compensation with the host's grid kWh Ã— the **whole** PVPC price. The real rule caps it at the energy part of the bill only, so our cap is a bit generous.
- The cap is on the host's bill only.
- Every building is priced at PVPC, though supplies over 15 kW really pay 3.0TD (see step 06).

## How to run it

From `Pipeline\`, after steps 04, 06 and 07 (including `agreed_shares` and `fixed_shares`) have run for the case. The commands are in `step09_publish_report/README.md`. For CEP9, the real plant on the Institut (108 panels, 58.32 kWp):

```powershell
Run from the `Pipeline/` folder.
.venv\Scripts\python.exe -m step07_share_energy.fixed_shares --host-dir data\host\cep9 --neighbours-dir data\neighbours\cep9 --prices-dir data\prices --shares host=0.30,maria_espinalt=0.13,can_felipa=0.13,bombers_llevant=0.14,homes_30=0.30 --shares-source "CEP9, email from Cesar Ochoa, 27 Nov 2026" --out data\sharing\cep9_fixed
.venv\Scripts\python.exe -m step08_compare_investment.roi --host-dir data\host\cep9 --battery-dir data\battery\cep9 --match-dir data\neighbours\cep9 --sharing-dir data\sharing\cep9_fixed --agreed-dir data\agreed\cep9 --prices-dir data\prices --kwp 58.32 --connection legal --out data\roi\cep9_legal
.venv\Scripts\python.exe -m step08_compare_investment.roi --host-dir data\host\cep9 --battery-dir data\battery\cep9 --match-dir data\neighbours\cep9 --sharing-dir data\sharing\cep9_fixed --agreed-dir data\agreed\cep9 --prices-dir data\prices --kwp 58.32 --connection legal --manager-fee-eur-per-member 0 --out data\roi\cep9_legal_fee0
.venv\Scripts\python.exe -m step08_compare_investment.roi --host-dir data\host\cep9 --battery-dir data\battery\cep9 --match-dir data\neighbours\cep9 --sharing-dir data\sharing\cep9 --agreed-dir data\agreed\cep9 --prices-dir data\prices --kwp 58.32 --connection wired --out data\roi\cep9_wired
```

Other options:
- `--manager-fee-eur-per-member 0` replaces the manager fee in `costs.csv` for this run
- `--cable-m 300` gives a real cable length
- `--price-year 2024`
- `--battery-type nmc`
- `--costs` uses another costs file
- leave out `--agreed-dir` to drop the REF row

**Outputs** in `--out`:
- `roi_summary.json`: all the results above, the costs used with their status, warnings, and the guests
- `roi_cashflows.csv`: `option, year, cash_in, cash_out, net, cumulative_discounted`, years 0 to 25
- `roi_line.png`: the chart below

**Shared copies:** `data\` is not in git, so the CEP9 results are copied to [`examples/roi/`](../examples/roi/) (`roi_summary.json` and `roi_line.png` of each run):
- `examples\roi\cep9_legal\`: legal route, manager fee â‚¬25 per member
- `examples\roi\cep9_legal_fee0\`: legal route, no manager fee (CEP9's real case)
- `examples\roi\cep9_wired\`

Step 09 (`export_site_data.py`) puts the three runs into the website's `site_data.json` as a `roi` block; the page's "25-year return" section draws them and recomputes the NPV with a discount-rate slider. To refresh only that block: `.venv\Scripts\python.exe -m step09_publish_report.update_roi --name cep9`. It also sets `roi_allocation_verified`, which the owner view needs before it shows the investment tab.

## How to read `roi_line.png`

- **Title**: the recommendation.
- **One line per option**: the money the owner has made so far, discounted, from year 0 to year 25. Each line starts below zero at âˆ’capex, the cost on day one, and climbs as the yearly money comes in.
- **The thick line** is the recommended option.
- **The black zero line**: where a line crosses it, the option has paid back (the circle marks the discounted payback year). A line that never crosses never pays back.
- **The end of each line (year 25)** is its NPV, also written in the legend.
- **Dips**: replacements, such as the inverter in year 13 or a battery every few years.
- **The highest line at the right** is the best choice.

## Result for CEP9 (27 Nov 2026; legal route rerun with fixed shares on 2 Dec 2026)

**The case: the real plant on the Institut Quatre Cantons, 108 panels of 540 W, 58.32 kWp** [CEP9, 27 Nov 2026].
- **Plant size:** the real plant is East-West ("Delta Wing", 10Â°, back to back). Our step 03 layout only makes south-facing rows with shade gaps. On the 577 mÂ² usable roof it fits 85 panels (45.90 kWp, 60,920 kWh); the 4 look-alike rectangles found on 27 Nov 2026 are obstacles. So the 85-panel hourly output is scaled by 108/85 (`step03_simulate_generation/scale_panels.py`; **ASSUMPTION**: same yield per panel). That gives **77,404 kWh a year against the real 73,750 [CEP9 presentation], +5.0%**.
- **Demand:** the Institut's use is an estimate, about 108,700 kWh a year [Consums EnergÃ¨tics Edificis 2008-2018]. It is closed in July-August, over Christmas and, since 27 Nov 2026, at Easter.
- **Guests:** the 4 real CEP9 members. Distances are edge to edge from the Institut's outline: Can Felipa 10 m, fire station 83 m, Maria Espinalt 258 m; the 30 homes' location is private. Typical-year prices.

| | A grid | B neighbours | C battery 5 kWh | B+C, 10 kWh | REF CEP9 real terms |
|---|---|---|---|---|---|
| How B shares, legal / wired | | fixed shares / battery agent | | â€“ / battery agent | fixed shares |
| Capex, legal / wired | â‚¬61,878 | â‚¬62,378 / â‚¬147,484 | â‚¬64,828 | â€“ / â‚¬153,384 | â‚¬62,378 |
| Year 1: own use + guests + grid, legal | 5,689 + 0 + 1,544 | 2,184 + 5,306 + 338 | 5,888 + 0 + 1,355 | â€“ | 2,184 + 0 + 338 |
| Year 1: own use + guests + grid, wired | (same) | 5,689 + 2,928 + 71 | (same) | 5,764 + 2,928 + 54 | (same) |
| Lost to the compensation cap, year 1 | â‚¬505 | â‚¬0 | â‚¬520 | â‚¬0 | â‚¬0 |
| **NPV, legal, manager fee â‚¬25 per member** | **â‚¬19,952** | â‚¬15,464 | â‚¬11,833 | â€“ | âˆ’â‚¬55,870 |
| **NPV, legal, no manager fee (CEP9's real case)** | â‚¬19,952 | **â‚¬27,444** | â‚¬11,833 | â€“ | âˆ’â‚¬43,890 |
| **NPV, wired** | **â‚¬19,952** | âˆ’â‚¬46,101 | â‚¬11,833 | âˆ’â‚¬56,134 | âˆ’â‚¬55,870 |
| ROI over 25 years, not discounted (legal â‚¬25 / no fee / wired) | 131% | 117% / 151% / 20% | 104% | â€“ / â€“ / 10% | âˆ’83% / âˆ’49% |
| Simple payback (legal â‚¬25 / no fee / wired) | 9.7 y | 10.2 / 9.0 / 18.9 y | 10.3 y | â€“ / â€“ / 19.9 y | 78.2 / 37.9 y |

With fixed shares, B's own use is the Institut's 30% share only (â‚¬2,184, as in REF), but the guests pay for almost twice as much solar as with the battery agent (â‚¬5,306 against â‚¬2,928), because each guest always gets its share instead of what the host leaves. The guests' unused shares (3,972 kWh) are credited on their own bills, not the owner's.

- **Legal, fee â‚¬25:** "Recommended: sell the surplus to the grid. Payback 9.7 years, NPV EUR 19,952, ROI 131% over 25 years. A battery pays only below EUR 68/kWh installed." B is second (NPV â‚¬15,464): the â‚¬25 fee Ã— 34 members (â‚¬850 a year) is what tips it.
- **Legal, no fee:** "Recommended: share with 4 neighbouring buildings (33 guests) through the legal route. Payback 9.0 years, NPV EUR 27,444, ROI 151% over 25 years. A battery pays only below EUR 68/kWh installed."
- **Wired (unchanged):** "Recommended: sell the surplus to the grid. Payback 9.7 years, NPV EUR 19,952, ROI 131% over 25 years." The cable is (10 + 83 + 258) m Ã— 1.3 = 456 m, plus 4 kits (one per building). **Wired break-even: 78 m of cable in total**, so wires lose.
- **What moves the answer most:**
  - Legal, fee â‚¬25: the manager fee FLIPS it (to B at â‚¬0); then the compensation price and price change per year.
  - Legal, no fee: a manager fee of â‚¬50 flips it to A; then the compensation price and the discount rate.
  - Wired: battery price, discount rate, compensation price; none flips it.
- **Before 2 Dec 2026** the legal route used the battery agent's kWh: B â‚¬27,025 (fee â‚¬25) and â‚¬39,005 (no fee), B+C â‚¬16,992 / â‚¬28,972. That split needs wires, so those figures are historical.
- **CEP9's real terms (REF):** the owner gets only the Institut's 30% share and gives the other 70% away, so from the owner's money alone it never pays back (NPV âˆ’â‚¬43,890 with no manager fee). The value goes to the members: about â‚¬80 a year per home (â‚¬102 with taxes) in step 07's `agreed_shares`.
- **Easter closure (added 27 Nov 2026) changed no recommendation:**
  - The Institut uses 1,042 kWh less of its own solar, and spare solar goes from 33,111 to 34,154 kWh.
  - NPVs fall by â‚¬59-336, paybacks by at most 0.4 years (REF; the others 0.1 at most), and the wired break-even moves from 77 to 78 m.

**Flag: surplus under CEP9's real split.** With the fixed split, **7,925 of 72,398 kWh (10.9%), East-West rerun on the real 108 panels, 8 Dec 2026** goes to the grid (88% of it on weekends 48% and school-holiday weekdays 40%), above the ~10% we treat as "not much". The Institut alone sends 4,930 kWh of its 21,719 kWh share (`data/agreed/cep9`, 8 Dec 2026; `data/sharing/cep9_fixed/fixed_share_summary.json`, typical year). CEP9 says "there isn't much production going into surplus" [CEP9, 27 Nov 2026], so **check our demand estimates when CEP9's monitoring data arrives** (requested). With the battery agent's hourly split (wired option B), 1,050 kWh (1.5%) is not used: 745 kWh to the grid, 305 kWh curtailed (`data/sharing/cep9`, 8 Dec 2026). Since 2 Dec 2026 the legal option B uses the real split, so these 7,925 kWh are in its money.

**Earlier runs, kept for comparison:** what our layout fitted before the look-alike fix (97 panels, 52.38 kWp, before the member distances were fixed): legal B NPV â‚¬23,276 (fee â‚¬25) / â‚¬35,256 (no fee); wired A â‚¬19,764. In `data\roi\cep9_97_*`.

**Extra case, "what if the school next door joined"** (Institut + Escola Pere IV, 540 W "best blocks", 65.88 kWp, 89,284 kWh a year; step 01 case `cep9_next_door`, folders `data\host\cep9_both`, `data\roi\cep9_both_*`): legal B wins with NPV â‚¬36,231; wired A wins with NPV â‚¬24,415; wired break-even 105 m.

## The older tool: `investment.py`

`investment.py` gives a yearly net value and simple payback per scenario. It has a central, low and high panel cost, and the guest-price slider formula `owner_total_at_discount` that the website uses. It has no discounting, no replacements and no compensation cap, so use `roi.py` for decisions.

```powershell
.venv\Scripts\python.exe -m step08_compare_investment.investment --sharing-dir data\sharing\cep9 --kwp 65.88 --out data\investment\cep9
```

Its prices are in `CASES` at the top of `investment.py`, with sources in SOURCES.md. Its battery price now also comes from `costs.csv`.

**The guest-price slider:** guests pay (1 âˆ’ discount) Ã— the grid price of each hour, 10% by default. `owner_total_at_discount(result, discount)` recomputes the owner's money without re-running anything. The battery's choices hardly depend on the discount.


