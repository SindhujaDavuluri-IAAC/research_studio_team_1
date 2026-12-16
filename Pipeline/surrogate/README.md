# AI surrogate: an instant estimate for a new building (experiment)

This is an experiment kept apart from the pipeline. It lives in `Pipeline/surrogate/`, writes to `Pipeline/data/surrogate/` and changes no pipeline file.

## What it does

The full pipeline (steps 01 to 09) takes minutes to hours for a new building: LiDAR, panel layout, PV simulation, demand, the neighbour search and the money. This model learns from the pipeline's own results and gives a rough answer in about 1-2 seconds from a 14-character Catastro reference:

- host self-use share, surplus kWh, kWh shared with guests, kWh left to the grid
- NPV and simple payback for option A (own use + grid) and option B (share with neighbours)
- the recommended option, A or B: whichever has the higher NPV (no guests means A)

Each number comes with a ± range. The output always says: **"AI estimate. Run the full pipeline to confirm."**

## What it learned from

| Data | Rows | What it is |
|---|---|---|
| Real runs (`real_runs.csv`) | 1,494 | Every finished run on disk for 24 buildings in Sant Martí: layouts 420/540 max/neat, demand low/base/high, open or closed at weekends, routes legal / legal hourly / wired. Up to 84 runs per roof: 4 layouts × 3 demand cases × 2 schedules × 3 routes = 72, plus 12 with South-facing panels on 7 roofs; some roofs fit fewer layouts (18 runs at the least). The file holds 1,566 rows: the 72 of Pamplona 86 and Tànger 43 are left out of training (`excluded_buildings.json`). CEP9 is left out (its split is fixed by the real community). The 87 `*_legal_fee0` fee-sensitivity runs are left out (count of 13 Dec 2026). |
| Virtual variants (`variants.csv`) | 26,500 made, all used | New cases made by changing the real ones and re-running steps 04, 07 and 08 for real (in-process, 0.24 s each). Made in four batches: 5,000 with seed 0 and 15,000 with seed 1 from the first 13 studied roofs; 5,000 with seed 2 that also use the 7 new schools as bases; and 1,500 with seed 4 from the 4 roofs added last (Avinguda Litoral 49: 396, Roc Boronat 99: 386, Ciutat de Granada 47: 363, Ramon Turró 133: 355). Seed 3 was the 1,500 variants of the two rejected roofs, which are not in the file. |

How a variant is made (`make_variants.py`):
- **Roof:** a real building's hourly PV, scaled by 0.5-2.0. # ASSUMPTION: linear scaling, so shading does not change with roof size.
- **Host:** office, school or sports, with floor m2 drawn from the real buildings' range for that kind. Demand = a real host's hourly shape on disk × floor m2 × the step 05 kWh/m2 (office 79/97/115, school 19.54/40.69/50.84, sports 40/50/60 for low/base/high), open or closed at weekends.
- **Guests:** 0-5, drawn from every building's step 07 shortlist pooled (449 guests for the first batch on 13 Dec 2026; the pool grew with each new building). Their hourly use is rebuilt with step 07's own `demand_for`. # ASSUMPTION: a pooled guest keeps the distance it had to its own host.
- **Route:** legal, fixed shares (`host_first`).
- **Battery:** the base building's step 06 result is kept, so step 08 picks option C in 8,502 of the 26,500 variants. Real runs never pick C.
- **Option label used for training:** for every row, real or variant, the label is whichever of A and B has the higher NPV (no guests means A). C is dropped. On the 1,494 real runs (A 626, B 868) this equals the pipeline's own pick in every row. The 26,500 variants come out A 19,247 and B 7,253.

### Three extra inputs for sharing (`features.py`)

Three inputs were added to help the sharing estimate (option B). All three can be worked out for a new address without hourly files, from step 05's rule-of-thumb shape for the building's kind and a PV profile scaled to the roof's yearly kWh:
- **PV on weekends and holidays:** the share of the yearly PV that falls on Saturdays, Sundays and Barcelona's 2025 public holidays. It turned out to be almost the same for every roof (32.4-32.6%), because it depends on the calendar and the weather, not the roof.
- **Estimated surplus:** hour by hour, PV minus the host's use from the step 05 shape, added up over the year. It tracks the pipeline's surplus closely (correlation 0.999). # ASSUMPTION: "open at weekends" copies Friday's hours onto Saturday and Sunday; a sports host uses the office shape.
- **Guests' daytime share:** the share of the guests' yearly use that falls between 10:00 and 17:00 (# ASSUMPTION: those hours), weighted by each guest's demand. It is office 55%, school 61%, shop 41% and home 34%.

A new address uses the hour-by-hour median of the studied roofs' PV profiles (`pv_shape_median.csv`, # ASSUMPTION).

### Does more data help? (`learning_curve.py`)

Remade on 15 Dec 2026 with today's training data. The models were retrained with 0 to 26,500 variants (always plus the 1,494 real runs of 24 buildings), with and without the three extra inputs, and scored with each building left out in turn. The numbers are the share within 10% (and % right for the option); see `learning_curve.csv` and `learning_curve.png`.

| Variants | Base inputs: surplus / NPV A / NPV B / payback B / option | With the 3 extra inputs |
|---|---|---|
| 0 | 76.4 / 51.7 / 36.6 / 65.5 / 88.1 | 76.6 / 51.0 / 33.6 / 67.9 / 87.2 |
| 500 | 83.5 / 51.7 / 41.1 / 75.6 / 93.2 | 80.0 / 50.4 / 40.6 / 69.6 / 93.3 |
| 1,000 | 83.4 / 52.6 / 49.3 / 74.7 / 93.2 | 82.2 / 53.4 / 46.9 / 70.2 / 93.5 |
| 2,000 | 84.0 / 57.0 / 47.9 / 80.7 / 93.1 | 83.7 / 55.4 / 45.7 / 79.1 / 93.2 |
| 5,000 | 86.2 / 58.8 / 51.5 / 82.8 / 92.6 | 84.4 / 55.8 / 52.0 / 82.0 / 92.5 |
| 10,000 | 87.0 / 64.4 / 49.4 / 80.0 / 92.6 | 84.7 / 65.6 / 51.6 / 81.7 / 92.2 |
| 26,500 | 87.2 / 67.8 / 53.5 / 81.7 / 93.0 | 85.2 / 68.9 / 52.5 / 82.6 / 92.8 |

- **More variants still help the money estimates.** With the base inputs, NPV A rose from 52% within 10% with no variants to 68% with all 26,500, and NPV B from 37% to 53.5%. Both are at their best with all the variants, though NPV B goes up and down by a few points on the way.
- **The other results level off early.** The best option is right in about 93% of cases from 500 variants on, and payback B has stayed between 80% and 83% since 2,000.
- **The three extra inputs make little difference.** With all variants they are about 1 point better on NPV A and payback B, and 1 to 2 points worse on surplus and NPV B.
- **Kept:** the fewest variants whose overall score (the mean of the five numbers) is within 1 point of the best (# ASSUMPTION: the rule asked for). That is all 26,500 with the base inputs (76.6), the setting the final models already use. `predict` still works out the three extra inputs and prints them, but the models do not use them.

## How accurate it is

The numbers come from `metrics.json` and are scored on the real runs only. "Within 10%" means the estimate is within 10% of the pipeline value. Near zero there is a floor instead (# ASSUMPTION: 1% of the yearly PV kWh, EUR 1,000, 0.5 years, 0.01 share).

There are two checks:
- **GroupKFold:** 5 folds by building, so no building (nor its variants) is in both training and testing.
- **Leave one building out:** for each real building, train on every other building (real runs and variants), then test on its real runs.

| Target | GroupKFold MAE | within 10% | Leave-one-out MAE | within 10% |
|---|---|---|---|---|
| Self-use share | 0.010 | 99.5% | 0.009 | 99.8% |
| Surplus kWh | 1,338 | 87.1% | 1,206 | 87.2% |
| Shared kWh | 5,715 | 53.2% | 5,861 | 56.9% |
| kWh to the grid | 5,220 | 38.8% | 4,943 | 43.8% |
| NPV A (EUR) | 3,904 | 67.8% | 2,988 | 67.8% |
| NPV B (EUR) | 11,817 | 48.3% | 10,413 | 53.5% |
| Payback A (years) | 0.26 | 99.1% | 0.18 | 99.4% |
| Payback B (years) | 0.97 | 77.4% | 0.92 | 81.7% |
| Recommended option (A or B) | 92.5% right | | 93.0% right | |

These are the final models: 1,494 real runs of 24 buildings and 26,500 variants (14 Dec 2026), scored on all 24 buildings. Two studied offices, Pamplona 86 and Tànger 43, are left out of the training and the scores because only 4 panels fit on each roof (`excluded.py`, `excluded_buildings.json`). Always guessing B would be right 58% of the time on these real runs.

How to read this:
- **Reliable:** self-use share, surplus kWh, payback A, and NPV A for offices.
- **Rough:** shared kWh, kWh to the grid, NPV B and payback B. These depend on the guests, and the model only sees the guests' count by kind and their total demand, not their hourly shapes.
- **Worst on buildings unlike the rest.** With each building left out, the option is right only 71% of the time for Escola Bogatell, 80% for CEM Bogatell and 83% for Escola La Mar Bella. NPV A is within 10% in only 26% of the runs for Escola Fluvià and 26% for Avinguda Litoral 49. See `pred_vs_pipeline.png`.

The ± range in `predict` is the 80th percentile of the leave-one-building-out error on the real runs, on each model's own scale (share of the yearly kWh, EUR per kWp, or years). It covers about 4 in 5 cases and is too narrow for unusual buildings. It does not include the uncertainty in the roof size itself. kWp and yearly kWh get their own range: the 80th percentile of the error when each studied building's kWp and kWh come from the other buildings' medians.

What drives the answers (`feature_importance.png`, permutation importance):
- the demand/production ratio matters most for every number;
- the guests' total demand comes second for shared kWh, kWh to the grid, NPV B and payback B;
- the guests' total demand, the demand/production ratio and kWp drive the recommended option.

Payback is capped at 25 years, the panel life in step 08. The pipeline's simple payback reaches thousands of years when an option barely earns, so 25 means "does not pay back within the life".

## Checked on two real buildings

`predict --check` (Catastro inputs only, median guests; the pipeline column is the real run on the main layout, base demand, open weekends, legal route). Refreshed on 16 Dec 2026 with the current models, with no network: footprint and floor area from the Catastro values stored on disk (`real_footprints.json`, `status.json`) and the roof shape from the local Catastro index. Both buildings are in the training data, so this shows what a user gets from Catastro inputs alone; it is not a test on unseen buildings (see "How accurate it is").

| | P180 estimate | P180 pipeline | Pere IV estimate | Pere IV pipeline |
|---|---|---|---|---|
| kWp | 91.2 | 97.2 | 97.6 | 108.0 |
| Self-use share | 1.00 | 1.00 | 0.49 | 0.43 |
| Surplus kWh | 0 | 137 | 60,934 | 78,475 |
| NPV A (EUR) | 70,855 | 95,616 | 26,434 | 20,505 |
| NPV B (EUR) | 70,222 | none (no neighbours) | 51,099 | 60,917 |
| Payback A (years) | 6.9 | 6.2 | 9.6 | 10.5 |
| Payback B (years) | 7.1 | none (no neighbours) | 8.0 | 7.9 |
| Option | A | A | B | B |

The run time is 1.2-1.7 s for a new roof with live Catastro requests, or about 9 s with `--find-guests`. The offline run over all of Barcelona took 0.21 s per roof.

## Every large roof in Poblenou (`poblenou.py`) and the beta page

**Today's file** (`UI/data/ai_estimates.json`, 14 Dec 2026): 388 roofs, option A for 176 and B for 212. Neighbours come from the real 100 m search for 386 of them (154 live, 232 on the local Catastro copy) and are estimated for 2.

How it was first made (13 Dec 2026):

`poblenou.py find` lists every Catastro plot in the box lat 41.392-41.412, lon 2.185-2.215 (# ASSUMPTION: the Poblenou core) with step 01's parcel and building calls. It keeps buildings with a footprint of at least 400 m2 (# ASSUMPTION) whose main INSPIRE use is industrial, office, retail or public services, and skips the studied buildings. INSPIRE has no separate education or sports use: both sit in "public services", so that whole class is kept. Of 3,889 plots, 488 buildings were kept, and the 400 with the largest footprints were estimated (# ASSUMPTION: cap).

- **164 buildings** got the full estimate: `predict --find-guests`, with the real neighbour search within 100 m.
- **236 buildings** first got an estimate without a neighbour search (since replaced, see the next section: 234 were searched again on Catastro's bulk data, and 2 keep the estimate). Catastro allows only so many requests per hour, and refused this address for the rest of the evening. Their neighbours are the median guest count and demand of the real 100 m searches (# ASSUMPTION). Their floor area is the covered floor from the Catastro building parts already found (part footprint × floors above ground), and they are all taken as offices (# ASSUMPTION: INSPIRE's use cannot tell a school or sports hall from other public services). They are marked `"guests": "estimated"`, and the page says "Neighbours estimated, not searched".
- Every Catastro reply is cached in `data/surrogate/catastro_cache/` (not committed). `prefetch_catastro.py` fetches the replies for a list of buildings, for example on a teammate's machine, and can zip them.

The beta page (`UI/ai-beta.html`) reads `UI/data/ai_estimates.json`: one pin per roof, gold for option A and dark green for B, with the studied buildings as grey squares that open their page. A card shows the estimate with its ranges. When B is best, NPV B is shown only as a range, with "rough: sharing money is the least certain part of the estimate".

kWp and yearly kWh carry a wide range, from the estimate divided by 3.5 to the estimate times 3.5 for kWp, and 3.6 for yearly kWh. That is how far off the footprint rule is for the studied buildings, each left out in turn (80th percentile): for SA65 and Escola La Mar Bella the usable roof is a small part of the footprint. The other targets' ranges assume the kWp is right.

## Catastro bulk data instead of live requests (`catastro_atom.py`, `local_catastro.py`)

Catastro's web services allow only so many requests per hour, and a neighbour search costs about 30 of them. Catastro's official bulk download (INSPIRE ATOM) has the same buildings, building parts and parcels for all of Barcelona in two zips (buildings 49.7 MB, parcels 16.9 MB, extract of 21 Aug 2026).

- `catastro_atom.py download` follows the ATOM feeds (top feed, then province 08, then the BARCELONA entry) and saves the zips to `data/surrogate/atom/` (git-ignored).
- `catastro_atom.py index` streams the GML and keeps the Poblenou box + 200 m (# ASSUMPTION: lat 41.390-41.414, lon 2.182-2.218), parsed with step 01's own parsers: 5,131 buildings, 22,965 building parts and 5,691 parcels, in about 30 s.
- `local_catastro.py` answers step 01's `buildings_for_refcat` and `download_parcels` from that index, through a context-managed patch inside `surrogate/`. Step 07's 100 m neighbour search then runs unchanged on local data. `--catastro auto` (Part B) or `--catastro-data auto` (`predict`, where `--catastro` is already the reference) uses the local copy first and the web only for what the bulk files lack.
- What the bulk files lack: the floor area per use (Consulta_DNPRC). With `--host-area live` the host still needs that one request (cache first); `--host-area auto` needs none (next section). Guests need none: step 07 works out a guest's floor area from its building parts, which the bulk files have.
- **Check against the live searches:** on the 164 buildings searched live, the local copy gives the same option for all 164, the same guest count for 92%, a median guest-demand difference of 0.1% and a median shared-kWh difference of 0.4 kWh.
- **Known gap:** 2 of the 488 candidate plots have a building in the live service but none in the 21 Aug 2026 extract (probably newer). A plot inside the box with no building in the extract counts as empty (choice: otherwise every empty plot costs a live request).

## No network at all, and every large roof in Barcelona (`local_catastro.py`, `bcn.py`, `districts.py`)

The last live request was the host's floor area by use (Consulta_DNPRC). `local_catastro.host_use_area_estimate(refcat)` now builds it from the bulk Buildings file: the building's official area (`value`), or, when that is missing, its building parts' footprint × floors above ground. `--host-area auto` (in `predict` and the city run) uses the cached Consulta_DNPRC reply when there is one, otherwise the bulk estimate, and never sends a request. Each estimate says which one it used (`"host_area": "dnprc"` or `"bulk_estimate"`).

- **Building type from the INSPIRE use** (# ASSUMPTION): office → office; public services → school (sports halls, health centres and other public services can't be told apart in the bulk file); industrial and retail → the office shape, marked `kind_estimated`; residential and agricultural are not hosts.
- **Check against Consulta_DNPRC** on the 411 buildings where we have both (`bulk_check.py`, `data/surrogate/bulk_vs_dnprc.csv`): same building type for 88%, a typical (median) floor-area difference of 0.1%, but over 371% for the worst 10%, because the bulk area counts every use in the building while Consulta_DNPRC counts only the kind's own uses. The best option matched for 90% (13 of 13 studied buildings). Reading public services as offices instead matched slightly worse (87% type, 90% option, 12 of 13), so school was kept.
- **City-wide index:** `catastro_atom.py index --city` keeps the whole municipality: 69,911 buildings, 319,559 building parts and 78,062 parcels, in about 100 s (`atom/barcelona_city_index.pkl`, 140 MB, git-ignored). The Poblenou index is kept as it is.
- **District and barri:** `districts.py` takes the Ajuntament's boundaries from Open Data BCN (dataset `20170706-districtes-barris`, file found through the CKAN API) and tags each roof by point in polygon. A point up to 50 m outside every barri (on the coast line) takes the nearest one (# ASSUMPTION).
- **The city run** (`bcn.py`): every plot with at least 400 m² of footprint (# ASSUMPTION) whose main building is not residential or agricultural, the studied buildings left out. Each gets `predict --find-guests --catastro-data local --host-area auto`. Every socket connection is blocked while it runs, and a Catastro reply that isn't on disk stops the whole run at once, so nothing is quietly skipped. Step 07's neighbour answers are kept in memory for the whole run, so a neighbour found for one roof is reused for the next.
- **Result** (`UI/data/ai_estimates_bcn.json`, 14 Dec 2026): 3,949 roofs, option A for 1,716 and B for 2,233.
- **Extrapolated:** every studied building is in Sant Martí, so a roof in any other district is marked `"extrapolated": true`, and the page says "Outside the area the model was trained on". That is 3,204 of the 3,949.

## Seven more schools and roof shape (14 Dec 2026, history: from 13 to 20 buildings)

These are the numbers of that day, before the last 4 roofs. The current ones are in "How accurate it is" and "Limits".

- **More real buildings.** Seven Poblenou schools went through the full pipeline (`run_extra.py`, config `extra_properties.json`): esc_fluvia, esc_provencals, ins_frontmaritim, ins_icaria, esc_acacies, esc_catalonia and ins_poblenou, about 21 minutes each, 72 runs each. The three pools in the candidate list were left out because pool demand isn't modelled.
- **Roof shape** (`roof_shape.py`). From the local Catastro copy: footprint, perimeter, compactness, main axis angle, rectangle fill, floors, number of parts and the share in the tallest part. Two small models from these beat the medians with each building left out (usable m2 per footprint m2: 53% typical error against 59%; kWp per usable m2: 35% against 38%) and are used by `predict`. kWh per kWp did not beat its median (6.0%), so the median stays. As inputs to the main models the shape features made NPV A worse (65% → 60% within 10% on the first 13 buildings), so they were left out.
- **Before and after, on the first 13 buildings only** (each left out in turn, % within 10%):

| | Self-use | Surplus | NPV A | NPV B | Payback B | Option right |
|---|---|---|---|---|---|---|
| Before (13 buildings, 10,000 variants) | 100 | 87 | 64 | 59 | 80 | 87 |
| After (20 buildings, 25,000 variants) | 100 | 87 | 70 | 62 | 77 | 88 |

- **On the 7 new schools**, which the old models never saw: NPV A 41% → 64%, NPV B 33% → 41%, payback B 64% → 80%, option 88% → 93%.

## Four more roofs and the keep rule (14 Dec 2026, history: from 20 to 24 buildings)

A new building is kept only if the option accuracy improves and no score on the older buildings drops more than 3 points (% within 10%, each building left out in turn).

- **Rejected:** Pamplona 86 and Tànger 43. Only 4 panels fit on each roof. With them, NPV A dropped 7.5 points and NPV B 8.6 on the older 20 buildings.
- **Kept:** Ramon Turró 133, Ciutat de Granada 47, Roc Boronat 99 and Avinguda Litoral 49. On the older 20 buildings the option accuracy rose 2.6 points, while NPV A fell 2.6 and NPV B 1.2, inside the 3-point rule. Roc Boronat 99, Ramon Turró 133 and Avinguda Litoral 49 are industrial in Catastro and run as offices on their covered floor (# ASSUMPTION).
- **Roof shape, scored again on the 24 buildings:** kWp per usable m2 was retrained on all 24 (33% typical error, against 35% for the median). Usable m2 per footprint m2 keeps its earlier model, because a new one was no better (64% for both, against 72% for the median). See `models/roof_models.json`.

## Per-building ranges (`quantiles.py`, 14 Dec 2026)

- For surplus, NPV A, NPV B and payback B, each estimate now has its own range: the 10th and 90th percentile from two extra models per target (HistGradientBoostingRegressor with `loss="quantile"`), instead of one shared ± for every building. The other values keep the shared ±.
- Checked with each studied building left out: on their own the quantile ranges held only 41-74% of the real runs, not the 80% they should, because they learn the spread between variants of known buildings, not the extra error on an unseen building. So each range is widened by a margin learnt from the other buildings (conformalised quantile regression). With that, the ranges hold 80-81% of the real runs (the 24-building models, `models/quantiles.json`):

| Target | Raw 10-90 range | Widened |
|---|---|---|
| Surplus kWh | 74.0% | 80.6% |
| NPV A | 40.8% | 79.7% |
| NPV B | 58.3% | 79.6% |
| Payback B | 53.4% | 79.8% |

- `pick_next.py` ranks the Poblenou estimates by how unsure the model is (width of the NPV B range / NPV B), to choose which buildings to run through the full pipeline next. See `data/surrogate/next_picks.json`.

## Street addresses (`addresses.py`, 14 Dec 2026)

- The beta page now shows a street address instead of the Catastro number, for example "Carrer de Pallars 207, 08005". The addresses come from Catastro's INSPIRE **Addresses** bulk download (the third zip next to Buildings and Parcels), so there are still no live requests.
- One label per plot: the street with the most addresses on the plot, its lowest number, and "(+N)" for the plot's other addresses. Catastro gives names as "CL PALLARS". The type code becomes the Catalan word, and the name gets Catalan case. "de" / "d'" / "del" is added after Carrer and Passatge only (# ASSUMPTION: avenues and squares often take none, as in "Avinguda Diagonal"). Accents aren't in Catastro's names, so "Carrer d'Alaba" reads without its accent.
- Roofs over 30,000 m² (# ASSUMPTION) are flagged `check_size` and their card says "Very large site: estimate may cover several buildings". In Catastro's own data these are one building outline covering a whole site (the port, Zona Franca, the Fira).

## Limits

- **It copies the pipeline, so it cannot be more accurate than the pipeline.** Every assumption in steps 02-08 (synthetic demand, PVPC prices, costs.csv, the host-first share rule) is inside it.
- **No option C.** The model only chooses between A and B. Whether a battery pays needs the full run (step 06).
- **Linear PV scaling.** A roof twice as big gets exactly twice the hourly PV, with the same shading. Orientation and shade of a new roof are not seen. `predict` uses median kWh/kWp (1,220.5, # ASSUMPTION: median of the 24 real buildings) for every new roof; a roof-shape model did not beat it.
- **Roof size from the footprint.** For a roof in the local Catastro copy, usable m2 / footprint and kWp / usable m2 come from two small models on the roof's shape (`roof_shape.py`, typical error still 64% and 33% with each of the 24 buildings left out). Otherwise the medians: usable m2 = footprint × 0.673 and kWp = usable m2 × 0.0971 (# ASSUMPTION: medians of the 24 real buildings). Heritage, roof plant and odd shapes are not seen.
- **A Catastro plot is not always one roof.** Footprints are added up per plot, and some plots hold a whole campus, port area or industrial estate: 57 of the 3,962 Barcelona hosts are over 20,000 m² and 13 over 100,000 m² (the largest, 531,770 m² in la Marina del Prat Vermell). Their kWp and kWh are far outside anything the model learnt from.
- **Only 24 real buildings**, all in Sant Martí, and only 3 kinds (office, school, sports). The 3 industrial roofs run as offices (# ASSUMPTION), so the model has no industrial kind of its own. Anything else is extrapolation.
- **Variants use the legal route only**, so estimates for `--route wired` or `legal_hourly` rest on the real runs alone.
- **Guests in the variants follow a typical week** (no closed-at-weekends guest schedule), and pooled guests keep their old distance.

## Commands

Run from `Pipeline/`. Set `PYTHONUTF8=1` on Windows, because `status.json` holds accented names.

```
py -m surrogate.collect_runs                       # step 1: real runs -> data/surrogate/real_runs.csv
py -m surrogate.make_variants --max-variants 5000  # step 2: variants -> variants.csv (about 20 min; --max-hours, --seed; restarts skip saved rows)
py -m surrogate.make_variants --start 5000 --max-variants 15000 --seed 1   # the second batch (about 60 min)
py -m surrogate.features                           # the three extra inputs, added to real_runs.csv and variants.csv
py -m surrogate.learning_curve                     # does more data help? learning_curve.csv / .png (about 35 min)
py -m surrogate.train --variants 10000 --no-extra  # step 3 as first run (13 Dec): 10,000 variants
py -m surrogate.run_extra                          # the 7 extra schools through the full pipeline (about 21 min each)
py -m surrogate.roof_shape                         # roof shape inputs and the roof sub-models -> roof_shapes.csv, models/roof_*
py -m surrogate.make_variants --start 20000 --max-variants 5000 --seed 2   # the third batch, with the new schools
py -m surrogate.make_variants --start 25000 --max-variants 1500 --seed 4 --bases ind_ramonturro133 off_ciutatdegranada47 ind_rocboronat99 ind_litoral49   # the fourth batch
py -m surrogate.train --no-extra                   # the final models (14 Dec): all variants, about 4 min
py -m surrogate.predict --catastro 3241427DF3834A --kind school
py -m surrogate.predict --catastro 2936566DF3823F --closed-weekends --guests 3 --guest-demand-kwh 400000
py -m surrogate.predict --catastro 3241427DF3834A --find-guests   # step 07's 100 m search instead of the median guests
py -m surrogate.predict --check                    # P180 and Escola Pere IV next to their pipeline results
py -m surrogate.poblenou find                      # Poblenou buildings from Catastro (cached in catastro_cache/)
py -m surrogate.poblenou estimate --wait-hours 2.5 # predict --find-guests for each, waits out Catastro's hourly limit
py -m surrogate.poblenou estimate-without-search   # the rest, with no Catastro request (median guests)
py -m surrogate.catastro_atom download             # Catastro INSPIRE ATOM bulk zips for Barcelona -> data/surrogate/atom/
py -m surrogate.catastro_atom index                # local index of the Poblenou box + 200 m (about 30 s)
py -m surrogate.poblenou compare-local             # local copy vs the live searches -> local_vs_live.csv
py -m surrogate.poblenou estimate --redo-estimated --find-guests --catastro auto --wait-hours 2
py -m surrogate.poblenou write                     # -> UI/data/ai_estimates.json
py -m surrogate.bulk_check                         # floor area by use: bulk files vs Consulta_DNPRC -> bulk_vs_dnprc.csv
py -m surrogate.catastro_atom index --city         # the whole municipality (about 100 s)
py -m surrogate.districts                          # district / barri boundaries from Open Data BCN (once)
py -m surrogate.bcn hosts                          # large non-residential roofs in Barcelona -> bcn_hosts.json
py -m surrogate.bcn estimate                       # each one, no network at all (restarts skip the saved ones)
py -m surrogate.bcn write                          # -> UI/data/ai_estimates_bcn.json and ai_bulk_check.json
py -m surrogate.refresh_estimates                  # Poblenou roofs again with new models, offline (then poblenou write)
py -m surrogate.addresses                          # plot -> street address, from the Addresses zip (catastro_atom download)
py -m surrogate.quantiles                          # per-building 10-90 ranges and their coverage (about 7 min)
py -m surrogate.research_export                    # -> UI/data/ai_research.json for the Research page section 7
py -m surrogate.pick_next                          # the 6 most uncertain Poblenou roofs to run next -> next_picks.json
py -m surrogate.predict --catastro 2646101DF3824F --catastro-data local --host-area auto --find-guests   # no request
py -m pytest tests/test_surrogate.py               # offline tests: variants/train/predict, sharing inputs, ai_estimates.json,
                                                   # the bulk index, host floor area from the bulk files, the no-network guard

# the beta page, from UI/:  py -m http.server 8000   then open http://localhost:8000/ai-beta.html
```

`predict` needs internet for Catastro and writes `data/surrogate/predict_<ref>.json`. `--find-guests` keeps its own copy of step 07's Catastro cache in `data/surrogate/catastro_cache.json`.
