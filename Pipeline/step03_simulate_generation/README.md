# Step 03: Simulate generation

**Roadmap:** input = panel layout, LiDAR shadow horizon, PVGIS hourly weather â†’ output = timestamped hourly PV generation G[h], annual kWh, shading losses.

Carried over from V1's steps 3 and 4. Step 3 places panel rows on the usable roof that step 02 found. Step 4 works out, hour by hour for a typical year, how much electricity each panel makes after shade from neighbours, trees and rooftop structures.

| | What it uses | What it gives |
|---|---|---|
| Layout, `../step02_pv_capacity/layout.py` | Step 2 usable area, building footprint | Panel rows of a panel from the catalogue (`../step02_pv_capacity/panels.csv`; default `residential_420`, 1.722 Ã— 1.134 m), 10Â° tilt, facing one of the two southern directions square to the building (whichever makes more energy), rows spaced for no row-to-row shade at winter noon |
| Shade and yield, this folder | ICGC LiDAR within 150 m (roofs, ground, trees, rooftop structures), PVGIS typical year | kWh per panel per hour, shade loss per panel, yearly and monthly totals, kWh per kWp |

## Setup (once)

Download the sunshine data (free, no key). `--site` centres it on a test site in `../../Sites`:

```
python -m step03_simulate_generation.weather --site upc_campus_nord
```

This writes `data\weather\barcelona_tmy.json` (8760 hours from PVGIS).

## One roof

```
python -m step03_simulate_generation.shade_yield "CamÃ­ Antic de ValÃ¨ncia 35, Barcelona" --laz-dir data\lidar --usable cep9_usable.geojson --layout neat --out data\pv\cep9
```

`--usable` takes a step 02 reading you already have; leave it out and the roof is read from LiDAR.

Panels that lose more than 40% of their sun to shade are left out (for example on a lower terrace under the building's own top floors). Change the limit with `--max-shade 0.3`, or keep every panel with `--max-shade 1`.

Outputs (for `--out data\pv\cep9`):
- `cep9_yield.json`: panels, kWp, yearly kWh, kWh per kWp, mean shade loss, monthly kWh, every panel with its kWh and shade loss, all six layouts under `variants`, and the orientation tried
- `cep9_hourly.csv`: 8760 hours of kWh for the whole roof (input for step 04 and the sharing tool); one more file per layout, `cep9_hourly_<W>_<option>.csv`
- `cep9_panels.geojson`: panel outlines (EPSG:25831), opens in QGIS
- `cep9_panels.png` and `cep9_options.png`: the layout, and all layouts side by side
- `cep9_usable.geojson`: the usable roof it used (only when you leave out `--usable`)

## How the calculation works

1. **Sun path:** sun position for every hour of the year (`sun.py`, same formulas as the 3D map).
2. **Horizon:** a 1 m height grid from all LiDAR points within 150 m. From each panel, 36 directions are walked outwards and the steepest angle to anything taller is kept.
3. **Shade:** the sun is blocked when it is lower than the horizon in its direction. Diffuse sky light is scaled by the share of open sky.
4. **Sun on the panel:** direct + diffuse + light reflected by the roof (albedo 0.2), on the tilted panel.
5. **Electricity:** the panel's watts (420 W or 540 W), minus heat losses (âˆ’0.35% per Â°C above 25 Â°C, **ASSUMPTION**: a typical crystalline-silicon datasheet value) and 14% system losses (**ASSUMPTION**: PVGIS has no default for losses; 14 is the value in its own example request [PVGIS API page]; Sindhuja's repo uses it too; the usual range is 10-20%).

## Checks

Done: CEP9 school, 15 Nov 2026. With the real panels' spots our model gives 1,381 kWh per kWp, and on the whole roof 1,317, against 1,265 reported by CEP9 [CEP9 presentation]: 4-9% higher. Reasons not yet separated: weather year (PVGIS typical year vs the real years), the assumed 14% losses, and panels at a slightly different tilt.

To do:
- Compare yearly kWh with PVGIS's own tool for the same kWp, tilt and direction on 10 open roofs (target Â±10%).
- Compare shade loss with Google Solar or Ladybug on a few shaded roofs.
- Check the temperature coefficient and system losses against a datasheet and an inverter spec.

## Known limits

- Trees are solid in winter too (LiDAR is captured with leaves on).
- Panels on a roof the LiDAR misses (new buildings since 2023) are not shaded correctly.
- No snow, no soiling seasons, no inverter clipping.

## Layout options and panel size (`--layout`, `--panel-wp`, `--orient`)

Real installers build neat blocks on the best part of a roof and leave out single panels and weaker spots. So every run works out three layouts, for both 420 W and 540 W panels (`--compare-wp 420,540`):

| Option | What it keeps |
|---|---|
| `max` Fill the roof | every panel that fits and loses at most 40% of its sun (default) |
| `neat` Neat blocks | `NEAT_RULES` in `options.py`: blocks of at least 31 m² of panels, at least 2 panels or 4.5 m along the rows (whichever is shorter), 0.6 m walkway around plant rooms and skylights, whole pairs only, block mean yield at least 75% of the roof's best (its 90th-percentile panel), block shade loss at most 40%. The legacy placement (`--placement legacy`) keeps its own grid rules in `OPTIONS`. |

How a layout is made, step by step (the website shows these steps and the panels dropped at each one, with the reason):

1. **Fit:** lay panel rows on the usable roof, as many as fit.
2. **Shade:** drop panels that lose more than 40% of their sun.
3. **Cut-off:** for neat blocks, drop blocks whose mean yield is below 75% of "the roof's best" (the 90th-percentile panel). Reason shown: *weak*.
4. **Blocks:** from the panels left, repeatedly take the biggest rectangle that is big enough and keep it as a block. Panels that are good but are in no big enough rectangle are dropped. Reason shown: *loose*.

Changes made 15 Nov 2026 after review: a block is judged the same whichever way it runs (2 Ã— 3 and 3 Ã— 2 panels are the same block; a single row never counts), and its size is an area, so the bigger 540 W panel needs fewer panels (5 instead of 6 for a neat block). The areas (12 and 16 mÂ²), the "2 wide" rule and the 85% / 93% cut-offs are ASSUMPTIONS (see `options.py` and Project Notes/references/SOURCES.md): they are meant to be adjusted once we see more real systems.

**Changed 30 Nov 2026 (general rules, the same on every roof; see the step 02 README, "General packing rules", for the full list, the panel loss table and the blind check):**
- Neat yield cut-off **75%** (was 85%), `--neat-min-share`; smallest neat block **6 mÂ²** (was 12), `--neat-min-area`.
- In East-West layouts a back-to-back pair counts as 2 panels across, so **a single column of whole pairs is a block** (a narrow strip beside a courtyard or parapet is kept). A lone half or a single panel is never a block.
- East-West flags: `--ew-pair-gap` (default 0.40 m), `--ew-side-gap` (0.02 m). Every layout: `--edge-tolerance` (0.25 m, how far a panel may cross the usable boundary). East-West: the existing-panel rectangles next to `--usable` are filled first (`--existing-panels`, `--ignore-existing-panels`). Pairs always run along the building's long axis; each half's real azimuth goes into the yield. Without `--usable`: `--edge-setback`, `--obstacle-clearance` (default 0).
- `<out>_yield.json` now records the neat rule used (`rules`) and the East-West settings (`orientation.ew`).

Tests behind the new defaults (East-West, 540 W, the new good zone and packing; neat panels, then kWh a year). These were run before the 0.25 m edge tolerance and the real-rectangles-first rule were added (later on 30 Nov 2026, step 02 README), which add panels on both roofs (Institut neat 138 â†’ 162, A160 276 â†’ 291). The comparison between the cut-offs and block sizes is what they are for:

| Neat cut-off / smallest block | Institut 6 mÂ² | Institut 12 mÂ² | A160 6 mÂ² | A160 12 mÂ² |
|---|---|---|---|---|
| 70% | 142 (95,488) | 126 (84,936) | 280 (189,777) | 264 (179,264) |
| **75% (new default)** | **138 (93,227)** | 126 (84,936) | **276 (187,597)** | 256 (174,723) |
| 80% | 138 (93,227) | 126 (84,936) | 264 (182,069) | 248 (171,059) |
| 85% (old) | 130 (88,188) | 118 (79,897) | 232 (162,483) | 220 (153,885) |

(Institut columns rerun on 30 Nov 2026 after the long-axis fix; A160 was already on its long axis.) The cut-off matters most on A160, which has more shade: 85% drops 44 panels there and 8 on the Institut. 75% is a middle step. 70% adds only 4 panels on each roof and lets in panels making less than three-quarters of the roof's best. 6 mÂ² keeps 12 more panels on the Institut and 20 more on A160 than 12 mÂ². All of this is an ASSUMPTION, with no source.

Shade limit (`--max-shade`), same runs: 0.4 â†’ 0.5 â†’ 0.6 lets more panels through the shade step (Institut 168 â†’ 170 â†’ 171; A160 357 â†’ 368 â†’ 374), but **not one of them joins a neat block**: they are all below the 75% cut-off. The neat counts above are the same for 0.4, 0.5 and 0.6, so the default stays **0.4** (it still decides what "fill the roof" keeps).

The run prints a table of all six layouts and draws them in `<out>_options.png`. All layouts are listed under `variants` in `<out>_yield.json`, each with its `funnel` (how many panels at each step) and `left_out` (which panels and why). `--layout neat --panel-wp 540` makes that layout the main output (`<out>_hourly.csv`), which steps 04-09 use.

First test, CEP9 Institut (15 Nov 2026): the real system is 108 panels of 540 W in tidy rows; our "fill the roof" placed 197 of 420 W, including about 85 scattered on the cluttered south roof.

## Fewer panels (`--max-panels`)

By default every panel that fits is placed (team decision, 15 Nov 2026: fill the roof). After seeing the money in step 08, you can try a smaller system: `--max-panels 30` keeps the 30 panels that produce most and writes a new hourly file. Then run steps 04 to 09 again with it.

## Panel size and several roofs (added 15 Nov 2026)

- **Panel and size:** `--panel cep9_540` (or `residential_420`) picks a panel from the catalogue, `step02_pv_capacity/panels.csv`, the only place panel sizes live. `--panel-wp 540` does the same by watts. `--panel-size 2.38x1.13` replaces the catalogue size for one run (length x width in metres), and `--portrait` puts the long side up the slope. The 540 W size (2279 Ã— 1134 mm) is the real CEP9 panel from the tender; the 420 W size (1722 Ã— 1134 mm) is a typical residential panel and stays an ASSUMPTION until a datasheet is checked. The layout block rules count an area, so a bigger panel needs fewer cells per block.
- **A host with panels on more than one building** (for example the CEP9 "what if the school next door joined" case: Escola Pere IV plus the Institut Quatre Cantons; the real CEP9 is the Institut only): run this step once per roof, then `python -m step03_simulate_generation.combine_roofs --roof red=data\pv\cep9_red_yield.json --roof yellow=data\pv\cep9_yellow_yield.json --out data\pv\cep9`. It adds panels, kWp and hourly solar for every layout and keeps a `roof` label on each panel.

## East-West layouts, one-deep rows and `--case` (27 Nov 2026)

- `--orient eastwest`: back-to-back pairs along the building, 10Â°, pair + 0.40 m gap + pair ... (step 02 README, "East-West layout"). Each half's yield uses its own azimuth (`energy.plane_of_array` takes one azimuth per panel). On the Institut: 1,261 kWh per kWp, against 1,327 for south rows and the real 1,265.
- In the neat blocks, an East-West panel is compared with the 90th-percentile panel **facing the same way** (`options.reference_kwh`), not with the whole roof's. Before this, every north-east half looked "weak" under a strict cut-off.
- `--one-deep-rows 4`: neat blocks also accept a single row of at least 4 panels (ASSUMPTION; real CEP9 strips 3 and 5 are one row deep). Off by default.
- `--case cep9`: takes `orient` and `one_deep_rows` from the case file's host roof `layout` block (only CEP9 has one: East-West, one-deep rows 4). An explicit `--orient` or `--one-deep-rows` wins.

```
python -m step03_simulate_generation.shade_yield --lat 41.404361 --lon 2.2 --laz-dir data\lidar --usable data\roof\cep9_yellow_usable.geojson --panel cep9_540 --layout neat --case cep9 --out data\pv\cep9_institut_ew
```

This needs internet for Catastro (the building lookup); the LiDAR and the PVGIS typical year are local. Result (30 Nov 2026, after Breno's second photo check): 540 W neat blocks, 95 panels, 51.30 kWp, 64,789 kWh a year, against the real 108 panels and 73,750 kWh (27 Nov: 91 panels, 62,150 kWh).

## One panel axis per building part (10 Dec 2026)

A building whose wings stand at different angles has no single axis. Until 10 Dec 2026 the whole roof took the axis of the rectangle around its outline (`layout.facing_azimuth`), so on Escola Pere IV the panels on the main wing were turned 8 degrees against it. Now every group of panels lines up with the part it sits on:

1. **Parts.** The Catastro building parts of the plot, cut to the footprint (pieces under 1 m2 dropped). They are kept in `<out>_parts.geojson`. If Catastro has none or does not answer, the run prints `WARNING: no Catastro parts ...` and uses one axis, as before.
2. **Axis of a part** (`layout.part_axis`): its dominant edge direction, the length-weighted mode of the edge bearings in 1 degree bins. Of the directions square to it, the panels face the one closest to south, as before.
3. **Groups** (`layout.roof_groups`): touching parts less than 3 degrees apart are one group (ASSUMPTION). A part under 30 m2 takes the axis of the neighbour it shares the longest wall with (ASSUMPTION). The group's axis is the area-weighted mean.
4. **Placing.** Each group is placed on its own axis, with the sunlight of its own direction. No panel crosses from one group to another, and panels of two groups stay one normal row gap apart. `--target-kwp` still caps the whole roof.

Until 11 Dec 2026 a roof with a single part gave exactly the panels it gave before; the facing test below can now turn them. `<out>_yield.json` lists the groups under `parts`: `group`, `axis_deg`, `facing_az_deg`, `area_m2`, `panels`. The headline `azimuth_deg` is that of the group with the most panels.

The five worked examples, rerun on 10 Dec 2026 (540 W, East-West, neat blocks; before -> now):

| Building | Groups (their axes) | Panels | kWh/yr |
|---|---|---|---|
| Escola Pere IV | 2 (37.3, 45.4 deg) | 184 -> 172 | 125,565 -> 117,025 |
| Escola Bogatell | 4 (45.6, 45.1, 89.6, 46.2 deg) | 316 -> 364 | 216,691 -> 246,465 |
| Pallars 180 | 3, panels on one (46.1 deg) | 180 -> 180 | 131,290 -> 131,180 |
| A160 | 2, panels on one (46.3 deg) | 372 -> 354 | 233,865 -> 219,961 |
| CEP9 Institut (modelled) | 1 (38.6 deg) | 128 -> 138 | 84,894 -> 91,358 |

CEP9's axis moved by only 0.05 degrees and still gained 10 panels, so a change of a few percent is the placement's own sensitivity. Its match with the real blocks fell from IoU 0.54 to 0.48 (40 panels now sit where the photo shows none, against 28). The tables further down are the 30 Nov 2026 runs, kept as a record.

## Which way each group faces (11 Dec 2026)

Of the directions square to a wall, the panels used to face the one closest to south. Poblenou's streets stand about 45 degrees off north, so two directions are almost equally close, and a 1 degree change in a wall turned the panels 90 degrees. The direction hardly changes an East-West pair's energy (0.12%); it changes **how many panels fit**. So step 03 now tests both (`shade_yield.choose_facings`):

1. **Two directions per group** (`layout.facing_candidates`): the one closest to south, and the one a quarter turn from it. South rows never face more than 90 degrees from south.
2. **Test.** The group is placed both ways in the website's main layout (540 W neat; South at the tilt found before the test) and its yearly kWh worked out, shade included. The way with more kWh is kept.
3. **Tie:** within 1% (ASSUMPTION: the model's noise), the panels run the same way as the largest group's. If both ways are about 45 degrees off those (within 3 degrees), or for the largest group itself, nothing changes.
4. **One way per group for every layout and panel type** (ASSUMPTION), so switching layouts on the website never turns panels round.

`<out>_yield.json` shows both results under `parts`: `facing_tested` (`az`, `panels`, `kwh`; the first is the direction used before), `facing_chosen` and `reason`. `--placement legacy` and `--orient south` (true south) are not tested.

Worked examples rerun on 11 Dec 2026 (540 W neat East-West; before -> now). Pallars 180 and CEP9 keep their East-West direction, so they were not rerun and their yield files do not list `facing_tested` yet:

| Building | Groups turned | Panels | kWh/yr |
|---|---|---|---|
| Escola Pere IV | both (the two wings now face 98 degrees apart: 127.3 and 225.4) | 172 -> 200 | 117,025 -> 137,269 |
| Escola Bogatell | the largest | 364 -> 374 | 246,465 -> 255,415 |
| Pallars 180 | none | 180 | 131,180 |
| A160 | the one with panels | 354 -> 364 | 219,961 -> 223,113 |
| CEP9 Institut (modelled) | none East-West; the South what-if turned (98 -> 109 panels) | 138 | 91,358 |

One direction for every layout has a cost: the test looks at 540 W neat, and some "fill the roof" layouts lose a little by it: A160 540 W -3.7% (382 -> 366 panels, now slightly under 540 W neat's energy), Pere IV South 540 W -4.0%, Bogatell South 420 W -0.3%, CEP9 South 420 W -2.5% and 540 W -1.1%.

## Block-first placement (30 Nov 2026, the default)

**What changed.** Until now every layout was "fill the usable area, then keep the good panels". That left panels scattered along corridors and around plant rooms, single half-rows, and blocks on different offsets. Real plants (CEP9: 4 tidy rectangles, all whole pairs, on one grid lined up with the walls) are built the other way round. Now both client options, every panel size in `panels.csv` and both row types are placed **block-first** (`step02_pv_capacity/blocks.py`):

1. Work in the roof's own frame (the building's long axis). Lay **one shared grid** of units over the LiDAR good zone. A unit is a whole East-West pair (2 panels back to back) or one south-row panel slot. The grid offset is the one that fits the most units, tried every 5 cm.
2. Take the **largest rectangle** of free units that meets the option's rules, keep it as a block, and repeat until none is left.
3. **Per-block shift:** for each block, every shift of its own grid is tried, every 5 cm, up to half a unit each way, always including no shift along each axis. The block moves when that gains at least one full row or column and loses none (`own_offset_gain` = 1). Areas the shared grid cannot use at all are also tried on other offsets, every 0.5 m, with the same gain rule.
4. **Tail:** a block may take up to `tail_rows` (1) extra row of whole pairs beyond each end, continuing its columns on the same grid and touching it. The tail is part of the block, not a block of its own; real plants often fill a leftover end this way.
5. After each block, keep its gaps free (0.02 m side gap, 0.40 m pair gap, or the access path if larger).
6. **Sunlight per block:** the block's mean yield, with each panel judged against the 90th-percentile point facing the same way, must reach `min_share`, and its mean shade loss must stay under `max_shade`. The sunlight comes from a field computed once on points 1 m apart over the good zone (`yield_field.py`; ASSUMPTION: 1 m spacing). The placed panels are then computed exactly as before (`energy.yield_for_layout`).
7. Never single panels, never lone half-rows. **Only placed panels are drawn.**

**The two client options** ("best blocks" was removed on 30 Nov 2026) differ only in strictness (`options.make_block_options`). All rules are in metres or mÂ² of panel surface, so they mean the same for 420 W (1.72 m) and 540 W (2.28 m) panels:

| Option | Rules |
|---|---|
| `max` Fill the roof | smallest blocks (1 pair, or 2 panels of a south row), no yield cut, block shade loss at most 40% |
| `neat` Neat blocks | at least **31 mÂ²** of panels; at least **2 panels or 4.5 m** along the rows, whichever is shorter (540 W: 2 panels = 4.58 m; 420 W: 2 panels = 3.46 m, so narrow strips stay); **0.6 m walkway around plant rooms and 0.6 m around skylights**; a tail of up to 1 row; block yield at least **75%** of the roof's best; shade at most 40% |

**Walkways.** Obstacles are the non-usable parts more than 1 m inside the roof outline and larger than 1 mÂ² (`blocks.EDGE_BAND_M`, `MIN_OBSTACLE_M2`; ASSUMPTIONS). Parapets and courtyard walls get none. Each obstacle is split by its LiDAR cells:
- **Plant rooms:** parts 1 m or more above the main roof (`blocks.LOW_OBSTACLE_M`, ASSUMPTION) get `walkway_m`.
- **Skylights and low glass:** the lower parts get `skylight_walkway_m`.

The split is per cell because the LiDAR merges the Institut's three skylights (90th-percentile height 0.48-0.59 m each) with a taller neighbour into one 69 mÂ² piece. Taken as a whole, that piece has a 90th-percentile height of 1.28 m.

Flags:
- `--placement blocks|legacy` (legacy = the earlier method)
- `--target-kwp 58.32`: sunniest blocks first, stop at the cap; both options; whole pairs or rows
- block rules: `--neat-min-area`, `--neat-min-length`, `--neat-min-depth`, `--walkway`, `--skylight-walkway`, `--tail-rows`, `--access-path`, `--neat-min-share`, `--max-shade`
- grid: `--ew-pair-gap`, `--ew-side-gap`, `--edge-tolerance`

**Seeding is off.** The layout never sees the real panels: neither step 02's detected rectangles (`--merge-existing-panels` in step 02 and `--existing-panels` in step 03 are opt-in, legacy only) nor the answer key below.

### The answer key (CEP9)

`data\roof\cep9_real_blocks_reference.geojson`, used for scoring only: the four real blocks redrawn from Breno's count on the Google Maps photo (`Project Notes/references/cep9/cep9-panels-counted-on-aerial.png`, 30 Nov 2026):
- D, big SE block: 7 along Ã— 5 pairs = 70
- C, centre: 7 Ã— 2 = 28
- B, top strip: 5 Ã— 1 = 10
- A, NW strip: 2 Ã— 5 + 1 extra pair = 22

The real plant is 108 panels [CEP9 tender; CEP9, 27 Nov 2026]: blocks B, C and D. Block A (the 22-panel yellow strip) is visible on the photo but is not in use and not counted in the 108 (4 Dec 2026; ASSUMPTION: likely a separate or inactive system); it is drawn grey on the website. Sizes come from the panel (2.279 Ã— 1.134 m at 10Â°), the 0.02 m side gap and the 0.40 m pair gap. Picture: `data\roof\cep9_real_blocks_reference.png`. Step 02's old traces are kept in `data\roof\cep9_old_traces_step02.geojson` for the record.

### Calibration round 1 (540 W, East-West, neat)

1,536 sets in 21 minutes on 8 cores (`calibrate_blocks.GRID_ROUND1`, `data\pv\calibration\cep9_grid.csv`, top 5 in `cep9_top5.json` and `cep9_top5.png`):
- min area 20.7-41.3 mÂ², min depth 0 / 4.5 m, min length 4.5 / 6.5 / 11.0 m
- walkway 0.6 / 1.0 m, access path 0 / 1.0 m
- block yield 70-85%, pair gap 0.25 / 0.40 m, edge tolerance 0 / 0.25 m

The 1,536 sets gave only 50 distinct layouts. **Chosen: set #2** (31 mÂ², 4.5 m, 0.6 m walkway, measured 0.40 m pair gap): 106 panels in 4 blocks, 70,586 kWh, IoU 0.547. Set #1 had a higher IoU (0.587, 108 panels, 73,098 kWh), but only by shrinking the pair gap to 0.25 m. That contradicts the 0.40 m measured on this roof, which the answer key itself is drawn with. The block yield cut, the access path and the minimum depth had no effect on this roof.

### Calibration round 2 (30 Nov 2026, after Breno's review of round 1)

New general rules: the per-block shift, the separate skylight walkway, the "2 panels or 4.5 m" length rule and the tail. The neat minimum area (16, 20, 24, 31 mÂ²) was retested with the skylight walkway (0, 0.3, 0.6 m): 12 sets in 17 s.

```
python -m step03_simulate_generation.calibrate_blocks --lat 41.404361 --lon 2.2 --laz-dir data\lidar --usable data\roof\cep9_yellow_good_usable.geojson --reference data\roof\cep9_real_blocks_reference.geojson --photo-count 130 --official-count 108 --real-kwh 73750 --real-blocks 4 --out data\pv\calibration\cep9_round2
```

The 12 sets gave only 4 distinct layouts. Exact kWh, panels on each real block (centre within 0.3 m of it) and pictures are in `data\pv\calibration\cep9_round2.json` and `cep9_round2.png` (the real plant first):

| Set | Min area | Skylight walkway | Panels | Blocks | kWh/yr | kWh/kWp | IoU | On D / C / A / B (real 70 / 28 / 22 / 10) | On no real block |
|---|---|---|---|---|---|---|---|---|---|
| **R2-a (chosen)** | **31 mÂ²** | **0.6 m** | **128** | **4** | 84,894 | 1,228 | **0.540** | 60 / 20 / 20 / 0 | 28 |
| R2-b | 16-31 mÂ² (same result) | 0 | 174 | 5 | 116,231 | 1,237 | 0.538 | 60 / **28** / **22** / 8 | 56 |
| R2-c | 16-24 mÂ² (same result) | 0.6 m | 140 | 5 | 92,552 | 1,224 | 0.523 | 60 / 20 / 20 / 6 | 34 |
| R2-d | 16-31 mÂ² (same result) | 0.3 m | 152 | 5 | 100,799 | 1,228 | 0.498 | 60 / 20 / 23 / 2 | 47 |
| Round 1 choice (for comparison) | 31 mÂ² | (one 0.6 m walkway) | 106 | 4 | 70,586 | 1,233 | 0.547 | 60 / 14 / 20 / 0 | 12 |
| Real plant | | | 130 photo / 108 official | 4 | 73,750 | 1,265 | 1 | 70 / 28 / 22 / 10 | 0 |

**What each rule adds or removes:**
- **Per-block shift:** three of the four R2-a blocks now use their own offset, and the centre block C gains a full row of 3 pairs along (14 â†’ 20 panels). **Block D still gets 60 of 70.** Its real 7 Ã— 5 footprint does not fit the LiDAR good zone with the 0.25 m edge tolerance. No shift within 3 m fits a 7 Ã— 5 block of whole pairs, because one unit at its north-west corner and three at its south-east end fall outside. With a 0.5 m tolerance it would fit 0.2 m from the real block. The largest-rectangle rule then prefers 6 Ã— 6 pairs (36 units) to 7 Ã— 5 (35): its 6th pair row lies north-east of the real block and counts as "on no real block". **So D is limited by the good zone and the tolerance, not by the offset rule.** The tolerance was not changed: it was tested in round 1, and the choice is yours.
- **Skylight walkway 0 instead of 0.6 m (R2-b):** C gets both pair rows (28 of 28) and B gets 8 of 10. But the corridor north of the skylights also fills: 56 panels on no real block, 174 in all, kWh +58%.
- **Skylight walkway 0.3 m (R2-d):** in between: 152 panels, the lowest IoU.
- **Minimum area 16-24 mÂ² instead of 31 (R2-c):** adds a small block on the top strip B (6 panels) and one more elsewhere. That makes 5 blocks and 140 panels.
- **Tail:** in R2-b the NW strip A gets its extra pair as a tail, 22 of 22, one block. In R2-a its tail lands one row further, so 20 are on A.
- **The extra block by the north-east plant room** (north-east of the east courtyard) appears in every set (12-18 panels). No rule removes it: shade, yield and size all pass there. The real plant probably keeps it free for access, and we have no general rule for that.

**Chosen: R2-a.** It has the best IoU (0.540), 4 blocks like the real plant, and 128 panels against the photo's 130. Its kWh (84,894) is 15% above the reported 73,750 because 28 panels sit where the real plant has none (D's 6th row and the plant-room block). Against round 1 it adds 22 panels: 6 on C and 16 on no real block.

**Tuned on CEP9:** neat minimum area 31 mÂ² (rounds 1 and 2), plant-room walkway 0.6 m (round 1), skylight walkway 0.6 m (round 2). **General rules, not tuned:** per-block shift (gain 1), tail (1 row), length "2 panels or 4.5 m" (the 4.5 m itself came from round 1). **Not tuned** (no effect on CEP9): block yield 75%, min depth 0, access path 0, the fill rules. The pair gap stays the measured 0.40 m and the edge tolerance 0.25 m. **A160 is the independent test**, run unchanged below.

### Results with the chosen settings (unchanged on both buildings, East-West, roof treated as empty)

```
python -m step03_simulate_generation.shade_yield --lat 41.404361 --lon 2.2 --laz-dir data\lidar --usable data\roof\cep9_yellow_good_usable.geojson --panel cep9_540 --compare-wp 420,540 --layout neat --orient eastwest --out data\pv\cep9_institut_blocks
python -m step03_simulate_generation.shade_yield --lat 41.404361 --lon 2.2 --laz-dir data\lidar --usable data\roof\cep9_yellow_good_usable.geojson --panel cep9_540 --compare-wp 540 --layout neat --orient eastwest --target-kwp 58.32 --out data\pv\cep9_institut_blocks_58kwp
python -m step03_simulate_generation.shade_yield --lat 41.39920581 --lon 2.19309956 --laz-dir data\lidar --usable data\roof\a160_good_usable.geojson --panel cep9_540 --compare-wp 420,540 --layout neat --orient eastwest --out data\pv\a160_blocks
```

**Institut** (`data\pv\cep9_institut_blocks_grid.png`; IoU against the answer key; outside = panel centres more than 0.3 m outside the real blocks):

| Option | Panel | Panels | kWp | kWh/yr | kWh/kWp | Blocks | IoU | Outside |
|---|---|---|---|---|---|---|---|---|
| Fill the roof | 420 W | 308 | 129.36 | 156,597 | 1,211 | 18 | 0.44 | 142 |
| Neat blocks | 420 W | 188 | 78.96 | 97,253 | 1,232 | 5 | 0.45 | 64 |
| Fill the roof | 540 W | 222 | 119.88 | 144,170 | 1,203 | 16 | 0.45 | 98 |
| **Neat blocks** | **540 W** | **128** | **69.12** | **84,894** | **1,228** | **4** | **0.54** | **28** |
| Real plant | 540 W | 108 official / 130 photo | 58.32 | 73,750 | 1,265 | 4 | 1 | 0 |

Like for like at the real size (`--target-kwp 58.32`, `data\pv\cep9_institut_blocks_58kwp`): fill the roof stops at **108 panels, 58.32 kWp, 72,169 kWh** (âˆ’2.1% against 73,750). Neat blocks stop at **102 panels, 55.08 kWp, 68,986 kWh**: whole blocks, trimmed by whole columns. With 420 W panels, neat now keeps the NW strip (2 panels of 420 W = 3.46 m, under 4.5 m): IoU 0.45, against 0.37 in round 1.

**A160, the independent test** (`data\pv\a160_blocks_grid.png`; the real roof has PV of unknown size, so it is treated as empty; no answer key):

| Option | Panel | Panels | kWp | kWh/yr | kWh/kWp | Blocks |
|---|---|---|---|---|---|---|
| Fill the roof | 420 W | 544 | 228.48 | 261,209 | 1,143 | 8 |
| Neat blocks | 420 W | 470 | 197.40 | 225,177 | 1,141 | 2 |
| Fill the roof | 540 W | 404 | 218.16 | 246,616 | 1,130 | 5 |
| Neat blocks | 540 W | 372 | 200.88 | 233,865 | 1,164 | 3 |

Round 1 gave A160 540 W neat 356 panels and 420 W neat 464; the tails and per-block shifts add 16 and 6. The 75% block yield cut keeps big blocks with shaded parts (1,141-1,164 kWh per kWp). In the photo the panels on the west side seem to spill past the roof edge: that is the 7-floor building leaning in the orthophoto, not panels off the LiDAR outline.

**"Best blocks" removed (30 Nov 2026).** The places changed:
- **Code:** `options.py` (the legacy `OPTIONS` entry, `BEST_SHARE`, `make_block_options`), `shade_yield.py` (`--best-min-share` removed, `--layout` choices and help texts), `step09_publish_report/export_site_data.py` (`SITE_OPTIONS`), `step09_publish_report/update_roof.py` (rules card).
- **Website:** `app.js` (tab order), `index.html` ("How this layout was made").
- **Tests:** `test_step02_eastwest.py` and `test_step03_simulate_generation.py` (three tests now use an explicit 93% / 16 mÂ² neat rule; the variants test expects fill and neat only).
- **Docs:** this README, the step 02 README and `Project Notes/references/SOURCES.md`.
- **Data:** the 16 old `data\pv\*_hourly_*_best.csv` files.

The CEP9 case file, steps 04-09 and `roi.py` never used "best": they read the main hourly file. Old yield files (for example `examples\cep9_both\cep9_yield.json`) still list a "best" variant as a record of those runs. Nothing reads it.

**The tables above this section** (cut-offs, block sizes, shade limit, "real panel rectangles first") describe the earlier fill-then-keep method, still available as `--placement legacy`.

