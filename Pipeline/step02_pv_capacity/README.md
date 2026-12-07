# Step 02: Evaluate PV capacity

**Roadmap:** input = ICGC LiDAR + imagery, obstacle masks, panel specification, exclusion rules â†’ output = usable mÂ², panel count, installed kWp, layout and confidence.

| File | What it does | From V1 |
|---|---|---|
| `lidar_roof.py` | Groups 0.5 m LiDAR cells into flat surfaces; anything sticking out is an obstacle; marks lower roofs (>7 m below the main roof) and roofs on the exclusion list | step2, unchanged |
| `grid.py` | The 0.5 m grid helper | step2, unchanged |
| `ortho.py` | Downloads the ICGC orthophoto (only for the preview picture) | step2, unchanged |
| `read_roof.py` | Address â†’ usable area, obstacles, pictures. **LiDAR only** | step2, AI model removed |
| `layout.py` | Panel rows on the usable area, 10Â° tilt. Panels come from `panels.csv`: `residential_420` (420 W, 1.722 Ã— 1.134 m, ASSUMPTION) or `cep9_540` (540 W, 2.279 Ã— 1.134 m, from the CEP9 tender). Row direction: `--orient building` (default), `south` or `search`, see below | step3, extended |

Usable area = the LiDAR "good zone": the free main-level surface, keeping pieces where at least one panel fits. It is built from the 0.5 m cells' edges (`grid.cells_to_polygon`), with no extra erosion. **Since 30 Nov 2026 (block-first placement) the rectangles of panels already installed are NOT added** (`--merge-existing-panels` adds them, opt-in): layouts and their scores use the LiDAR good zone alone. In step 03 a panel edge may cross this boundary by 0.25 m, half a LiDAR cell (`--edge-tolerance`, ASSUMPTION). **Since 30 Nov 2026 no extra setback is taken off by default** (until then: 1 m along the edge and 0.5 m around obstacles, for which no source was found). Panels can go anywhere inside the good zone, up to its edge. **A real project may need a setback** for fire access or maintenance (CTE DB-SI, local fire rules, the owner's rules). Switch it on with `--edge-setback 1 --obstacle-clearance 0.5` (any values) in `read_roof` (and in step 03 when it reads the roof itself, without `--usable`). See "General packing rules (30 Nov 2026)" below.

## No LiDAR tile yet: "PVGIS only" (`roof_source.py`, 3 Dec 2026)

ICGC serves LiDAR tiles only through its download viewer (scripts get HTTP 401). When no tile in `data\lidar` (the default `--laz-dir`) covers the **whole** Catastro footprint, `read_roof` and step 03 `shade_yield` do not stop. They print one line, e.g. `No LiDAR tile covers p180 (needs full1km432583): using PVGIS only`, add the tile name to `data\lidar\missing_tiles.txt`, and fall back:

- usable roof = the Catastro footprint minus 0.5 m (ASSUMPTION), one flat roof, **no obstacles** (unknown, not zero);
- the same block-first layouts and hourly model, with **PVGIS's terrain horizon** (`printhorizon`, what `usehorizon=1` applies) instead of the LiDAR shade: no shade from nearby buildings;
- existing panels: still found on the orthophoto, but without the LiDAR "rough" check.

Every output carries `roof_source`: `"lidar"` or `"pvgis_only"` (step 02 and 03 JSON, step 04 `host_summary.json`, step 07 summaries, step 08 `roi_summary.json`, step 09 owner and case files). The website puts an asterisk on each `pvgis_only` number. Add the tile and rerun the building: the LiDAR result overwrites the same files.

## Existing panels vs room for new ones (`existing_panels.py`, 21 and 26 Nov 2026)

Step 02 now reads every roof from the step 01 footprint, the LiDAR **and** the orthophoto. Panels already on the roof are found on the photo as neutral grey or blue, textured areas (the bare roof here is warm-coloured and smooth). Then they are checked against the LiDAR: a panel block must sit on a roof surface, not on a wall. The LiDAR also gives each block's "ripple", meaning the stripes that tilted panel rows make. All limits are ASSUMPTIONS, tuned by eye on the two CEP9 roofs.

**Rectangles (26 Nov 2026).** Real panels sit in neat rectangular groups, so each panel blob becomes one or more rectangles (`fit_rectangles`):
1. The angle is the roof's longest edge or that + 90Â°, whichever the strongest edges in the photo follow (checked with a structure tensor on the photo).
2. In that frame, the blob is cut where a row or column holds less than 50% of the fullest one, so an L gives two rectangles.
3. Each part is boxed and snapped to whole panels (pitch along the row = panel length + 0.05 m; across = panel width x cos 10Â° + 0.18 m), when that changes its area by less than 15%; otherwise the fitted size is kept and counted by area. The panel may lie with its long side along or across the rectangle; the one that fits better is kept.
4. Rectangles closer than 0.5 m are merged (if the joint box is not mostly empty); those under 2 panels or under 60% blob pixels are dropped.

The 50% cut, 0.5 m merge, 60% fill and 15% snap are ASSUMPTIONS. The 0.18 m between existing rows was measured once on the Institut photo (the brightness repeats every 1.30 m across the rows); the photo is about 0.25 m per pixel, so it is approximate.

Each reading reports:
- `existing_panels_m2` (rectangle area) and `existing_panels_estimate` (panels per row x rows, summed), plus `existing_panels_pixels_m2` (the raw pixels, for comparison) and every rectangle under `existing_panel_rectangles`;
- `usable_empty_roof_m2`, the roof as if no panels were there;
- `usable_new_only_m2`, room for new panels beside the existing ones (the rectangles are taken out).

`--roof-state empty` (default) or `existing` picks which one goes to step 03. `<out>_existing_panels.geojson` holds one feature per rectangle; `<out>_existing_panels_pixels.geojson` keeps the raw pixels for debugging; the preview outlines the rectangles in dark blue.

**CEP9, 540 W panels (`--panel-wp 540`):**

| Roof | Rectangles | Area | Panels estimate | Old pixel area | Real |
|---|---|---|---|---|---|
| Institut Quatre Cantons (yellow) | 4 (was 7) | 280.1 mÂ² (was 310; 268.5 on 27 Nov) | 95 (was 105; 91 on 27 Nov) | 291 mÂ² | **all 108 CEP9 panels**, 279 mÂ² of panel [CEP9 tender; CEP9, 27 Nov 2026] |
| Escola Pere IV (red) | 5 | 333 mÂ² | 111 | 321 mÂ² | **not part of CEP9** [CEP9, 27 Nov 2026]: another installation |

**Existing-panel check on the Institut (Breno, by eye on the photo, 27 Nov 2026):** of the 7 rectangles on `data\roof\cep9_yellow_existing_numbered.png`, 4 are real panels: the big block in the south-east (1), the block in the middle-left (2), the long strip on the north-west side (3) and the thin strip in the upper middle (5). Rectangles 4, 6 and 7 are not panels. They are listed in `not_panels.csv` ("checked by eye, Breno 27 Nov 2026") and stay on the roof as obstacles, like the water heaters on the red roof. Now **4 rectangles, 268.5 mÂ², about 91 panels**, against the real **108 panels and 279 mÂ² of panel** [CEP9 tender]: 4% less area and 16% fewer panels. Our rectangles count panels on a south-row pitch; the real plant is East-West, back to back [CEP9, 27 Nov 2026], so more panels fit on the same area. **Correction from CEP9 (email from CÃ©sar Ochoa, 27 Nov 2026):** all 108 panels are on the Institut, and Escola Pere IV is not part of CEP9. `examples/cep9_actual.json` lists these 4 blocks (`update_roof.refresh_actual_blocks`). The panel rows on the red roof belong to another installation, kept under `red_roof_what_if`.

**Second check on the Institut (Breno, visual check of the ICGC aerial photo, 30 Nov 2026):**
- **Rectangle 2 is longer.** It now runs south-east over the lower part of old rectangle 4: 5 panels per row instead of 4, the same 4 rows and the same 5.01 m width. The length is snapped to whole 540 W panels along the row (5 Ã— 2.329 m âˆ’ 0.05 m = 11.59 m; the 0.40 m East-West gap is across the rows, so it does not apply here). It grows from 46.4 mÂ² and 16 panels to **58.0 mÂ² and 20 panels**. The LiDAR ridge heights end 1.5-2.3 m past the old edge, and the photo shows panels up to old rectangle 4's outer edge, so the fifth panel slightly overshoots the real end (about 4% of the area; the detector's own rule snaps anything within 15%).
- **Rectangle 4 is gone as a panel rectangle.** Its lower part is now in rectangle 2. Its top part is a **skylight (A, 11.1 mÂ²)**.
- **Rectangles 6 and 7 are skylights (B, 11.1 mÂ², and C, 7.0 mÂ²).**
- **Rectangles 1, 3 and 5 are unchanged.**

The corrections live in `manual_rectangles.geojson` (`existing_panels.py` step 8). A `panels` feature replaces any detected rectangle more than half inside it. A `skylight` feature is an obstacle: no panels in any layout, and photo blobs mostly inside it are not read as panels. The three Institut rows in `not_panels.csv` were removed because this file now covers them. Step 02 writes the skylights to `<out>_obstacles.geojson`. **Result: 4 rectangles, 280.1 mÂ², 95 panels** (60 + 20 + 10 + 5), against the real **108 panels and 279 mÂ² of panel** [CEP9 tender]: the area now matches within 0.4%, and the count is 12% short. Our count uses a south-row pitch; East-West pairs pack more panels on the same area. The picture `data\roof\cep9_yellow_existing_numbered.png` shows the rectangles with their 27 Nov numbers and the skylights as A, B and C.

**The rectangle check (general rule, `existing_panels.py` step 7, ASSUMPTIONS):** a rectangle is dropped when it is **rough**: LiDAR ripple above 0.10 m (`ROUGH_RIPPLE_M`, height spread after removing a tilted plane) AND more than 10% of its cells more than 0.10 m above the roof around it (`ROUGH_RAISED_SHARE`, `RAISED_M`). The size minimum is only the detector's own (2 panels). LiDAR measures of the 7 rectangles (27 Nov 2026, before the 30 Nov correction):

| Rectangle | Real? | Panels | Ripple | Cells raised > 0.1 m | Result |
|---|---|---|---|---|---|
| 1 | yes | 60 | 0.068 m | 0% | kept |
| 2 | yes | 16 | 0.067 m | 0% | kept |
| 3 | yes | 10 | 0.065 m | 0% | kept |
| 5 | yes | 5 | 0.042 m | 0% | kept |
| 4 | no | 8 | 0.142 m | 12% | dropped: rough |
| 6 | no | 4 | 0.167 m | 27% | dropped: rough |
| 7 | no | 2 | 0.117 m | 31% | dropped: rough |

The rough test alone separates them. A size minimum cannot: the real strip 5 (5 panels, one row) is smaller than the false rectangle 4 (8 panels). A ripple window alone does not carry over either: on the Escola Pere IV the real 75-panel block ripples 0.26 m (steeper rows) and an 18-panel block 0.01 m; the rough test keeps both. Not tested on A160 yet (no existing-panel reading there). The hand list (`not_panels.csv`) is kept as Breno's check.

**CEP9 validation, Institut only (rerun 30 Nov 2026 after the second check), 540 W, roof treated as empty, skylights A, B and C as obstacles (usable roof 624.5 mÂ²; 610.5 on 27 Nov).** Real: 108 panels, 58.32 kWp, 73,750 kWh a year [CEP9 presentation]; real rectangles 1, 2, 3 and 5 = 280.0 mÂ².

| Layout | Edge setback | Panels | vs 108 | kWh a year | vs 73,750 | kWh per kWp | IoU with the real rectangles | Panels inside them |
|---|---|---|---|---|---|---|---|---|
| South rows, fill the roof | 1 m | 93 | âˆ’14% | 66,629 | âˆ’10% | 1,327 | 0.35 | 51 |
| South rows, neat | 1 m | 55 | âˆ’49% | 39,282 | âˆ’47% | 1,323 | 0.40 | 48 |
| South rows, neat + one-deep rows | 1 m | 82 | âˆ’24% | 58,665 | âˆ’20% | 1,325 | 0.36 | 48 |
| **East-West, fill the roof** | 1 m | **108** | 0% | 73,727 | 0% | **1,264** | 0.44 | 67 |
| East-West, neat | 1 m | 67 | âˆ’38% | 45,408 | âˆ’38% | 1,255 | 0.45 | 58 |
| East-West, best | 1 m | 52 | âˆ’52% | 35,370 | âˆ’52% | 1,260 | 0.38 | 48 |
| **East-West, neat + one-deep rows (CEP9 default)** | 1 m | **95** | **âˆ’12%** | 64,789 | âˆ’12% | 1,263 | 0.42 | 61 |
| East-West, best + one-deep rows | 1 m | 78 | âˆ’28% | 53,329 | âˆ’28% | 1,266 | 0.42 | 56 |
| South rows, fill the roof | 0.5 m (test) | 105 | âˆ’3% | 75,082 | +2% | 1,324 | 0.40 | 63 |
| East-West, fill the roof | 0.5 m (test) | 121 | +12% | 82,062 | +11% | 1,256 | 0.47 | 72 |
| East-West, neat | 0.5 m (test) | 75 | âˆ’31% | 50,923 | âˆ’31% | 1,257 | 0.50 | 63 |
| East-West, neat + one-deep rows | 0.5 m (test) | 108 | 0% | 72,749 | âˆ’1% | 1,247 | 0.49 | 70 |

On 27 Nov (before the second check: usable roof 610.5 mÂ², the whole of old rectangle 4 an obstacle) East-West neat + one-deep rows gave 91 panels and East-West fill the roof 103.

What it shows:
- **East-West matches the real yield per kWp:** 1,255-1,266 kWh per kWp against the real 1,265, and against 1,327 for south rows (âˆ’5%: the half facing 39Â° gets less sun).
- **The East-West pattern reproduces the real blocks.** Laid inside each real rectangle (with 0.2 m tolerance for the rectangles' exact snapped sizes), it fits **60, 20 and 10** panels in blocks 1, 2 (extended) and 3, the same as the photo. Block 5 is 1.8 m deep, so only one half-row of 3 panels fits; its real panels may run the other way. South rows fit 48, 15, 8 and 3.
- **With the default 1 m setback, East-West neat + one-deep rows gives 95 panels (âˆ’12%)**, just outside the 10% goal. The rest of the gap is the setback. The real blocks 1 and 3 run to about 0.2 m from the building outline (block 2: 1.0 m, block 5: 2.4 m), and the 1 m setback leaves part of them empty. We found no rule to cite for the setback (searched the CTE fire guidance and installer guides: they mention firefighter access and safety distances, without a figure), so 1 m stays the default and 0.5 m is only shown as a test (108 panels, 0%).

```
python -m step03_simulate_generation.shade_yield --lat 41.404361 --lon 2.2 --laz-dir data\lidar --usable data\roof\cep9_yellow_usable.geojson --panel cep9_540 --layout neat --case cep9 --out data\pv\cep9_institut_ew
```

The picture `data\pv\cep9_institut_layout_check.png` shows East-West neat + one-deep rows on the photo, with the two halves of each pair in two colours, the real rectangles in blue and the skylights in light blue.


```
python -m step03_simulate_generation.shade_yield --lat 41.404361 --lon 2.2 --laz-dir data\lidar --usable data\roof\cep9_yellow_usable.geojson --panel cep9_540 --max-panels 108 --out data\pv\cep9_institut
```

**Extra case "what if the school next door joined" (both roofs, roof treated as empty, `cep9_540` panel):** 540 W neat blocks give red 70 + yellow 63 = 133 panels and 96,731 kWh. (With the old 2.28 x 1.13 m size it was 61 + 63 = 124.) This used to be called the CEP9 validation; it is not, because the red roof is not part of CEP9.

Two rules on the red roof, both from Breno (21 Nov 2026):
- The light-blue rows are mostly panels. The two northernmost rows are **solar water heaters**: they are listed in `not_panels.csv`, are not counted as panels, and stay on the roof as obstacles.
- The **south-east part** (464 mÂ²) has no panels in reality, probably kept free for a future extension (ASSUMPTION, not confirmed). For the validation it is left out with `--reserved examples\cep9_reserved.geojson`. Without it the red roof gets 92 panels and both roofs 155.

To run it:

```
python -m step02_pv_capacity.read_roof "CamÃ­ Antic de ValÃ¨ncia 35, Barcelona" --laz-dir data\lidar --reserved examples\cep9_reserved.geojson --out data\roof\cep9_red --panel-wp 540
python -m step02_pv_capacity.read_roof --lat 41.404361 --lon 2.2 --laz-dir data\lidar --out data\roof\cep9_yellow --panel-wp 540
python -m step03_simulate_generation.shade_yield "CamÃ­ Antic de ValÃ¨ncia 35, Barcelona" --laz-dir data\lidar --usable data\roof\cep9_red_usable.geojson --panel cep9_540 --layout neat --out data\pv\cep9_v2\red
python -m step03_simulate_generation.shade_yield --lat 41.404361 --lon 2.2 --laz-dir data\lidar --usable data\roof\cep9_yellow_usable.geojson --panel cep9_540 --layout neat --out data\pv\cep9_v2\yellow
python -m step03_simulate_generation.combine_roofs --roof red=data\pv\cep9_v2\red_yield.json --roof yellow=data\pv\cep9_v2\yellow_yield.json --out data\pv\cep9_v2\cep9
python -m step09_publish_report.update_roof --yield examples\cep9_both\cep9_yield.json --actual examples\cep9_actual.json --label "..." --below-note "..."
```

```
python -m step02_pv_capacity.read_roof "Carrer de Jordi Girona 29, Barcelona" --laz-dir data\lidar --out nexus2
```

Outputs: `nexus2.json` (numbers), `nexus2_usable.geojson` (QGIS), `nexus2_preview.png`, `nexus2_photo.png`, `nexus2_height.png`.

Panel count and kWp come out of step 03 (`shade_yield` lays the panels and drops shaded ones).

**Roofs already in use** (sports courts, gardens): list them in `data\roof_exclusions.csv` (`refcat,reason`) and they get 0 usable mÂ².

**Left out from V1:** the U-Net photo model (`model.py`, `train.py`, `dataset.py`). Midterm reviewers said this step does not need AI. It is still in the V1 repository if we want it back.

## Open items

- **East-West layout option: done (27 Nov 2026),** see `layout.lay_out_ew` and step 03 `--orient eastwest`; the CEP9 case uses it by default through its case file. The edge setback is 0 by default since 30 Nov 2026 (general rule, see "General packing rules"). The yellow strip (block A, 22 panels) is not in use and not counted in the 108 (team decision, 4 Dec 2026; ASSUMPTION: likely a separate or inactive system). Still open: traced rectangles smaller than the photo blocks; empty roof areas the real plant keeps free.
- **Existing-panel detection, done 27 Nov 2026, corrected 30 Nov 2026:** rectangle 2 extended, and the top of old 4 plus old 6 and 7 are skylights (`manual_rectangles.geojson`); strip 5 is real. Still to do: test the rule on A160.

## East-West layout (`layout.lay_out_ew`, step 03 `--orient eastwest`)

Panels go in **back-to-back pairs along the building**: one half faces the building's south-side direction (219Â° on the Institut), the other the opposite way (39Â°), both at 10Â°, so the high edges meet at a ridge. Pattern: **pair, gap, pair, gap ...** (Breno, from the photo, 27 Nov 2026). No gap is left for shade, because at 10Â° the two halves lean against each other.

| Number | Value | Source |
|---|---|---|
| Tilt | 10Â° | CEP9's real plant, "Delta Wing" [CEP9, email from CÃ©sar Ochoa, 27 Nov 2026] |
| Gap at the ridge | 0 m | back to back [CEP9, 27 Nov 2026; photo] |
| Gap after every pair | **0.40 m** | **measured on ICGC orthophoto / LiDAR, ~0.25 m per pixel, approximate**: real block 1 repeats every 2.63 m on the photo and 2.66 m in the LiDAR, minus the pair's depth 2 Ã— 1.134 m Ã— cos 10Â° = 2.234 m. Check: 5 pairs in block 1's 12.79 m. Racking makers put the walkway in this gap: 150 mm [Schletter FixGrid East-West manual](https://portal.segensolar.co.za/reseller/docs/03_20201220_installation_guide_FixGrid_EW_FixGrid_EW.PDF), 8 in = 0.20 m [Unirac RMDT manual](https://ladpw.org/bsd/lib/fp/Small%20Residential%20Rooftop%20Solar%20Energy%20Systems/LA%20County%20Recognized%20UL%202703%20Racking%20Systems/Unirac%20RMDT%20Ballast%20System%20Installation%20Guide.PDF) |
| Extra walkways every few pairs | none | none on the photo; none in the manuals above |
| Gap between panels side by side in a row | **0.02 m** (since 30 Nov 2026; south rows keep 0.05 m) | the clamp gap: [EcoFasten ClickFit guide](https://pw.lacounty.gov/bsd/lib/fp/Small%20Residential%20Rooftop%20Solar%20Energy%20Systems/LA%20County%20Recognized%20UL%202703%20Racking%20Systems/EcoFasten%20Clickfit%20Installation%20Guide.pdf) adds 3/4 in (19 mm) per gap; [Unirac RM5 guide](https://unirac.com/document/rm5-install-guide/) allows 1/4-1 in (6-25 mm) |
| Direction | **pair ridge and each panel's long side parallel to the building's long axis** (the longest edge of the footprint's minimum rotated rectangle); the two halves face square to it (Institut: 218.5Â° and 38.5Â°). Laid out in the roof's own frame, then rotated back to the map | rule for every roof (Breno, 30 Nov 2026); real CEP9 plant: halves 218.5Â° / 38.5Â° |
| Grid fitting | offsets every 0.05 m along and across the rows (was 0.25 m), in the long-axis frame; the fit with the **most whole pairs** wins (then the most panels) | ASSUMPTION, packing method |

Since 30 Nov 2026 the 0.40 m pair gap is the **general default for every East-West roof** (ASSUMPTION: a typical walkway, measured once on the CEP9 photo; the two manuals give 0.15-0.20 m, so 0.40 m is on the safe side). Step 03 flags: `--ew-pair-gap`, `--ew-side-gap`.

## General packing rules (30 Nov 2026)

Goal: pack panels the way real East-West flat-roof plants do, **with the same rules on every roof**. There are no per-site counts, no CEP9-only settings and no fixed block sizes. CEP9 was used only afterwards, as a blind check (below). What changed, all with defaults you can change:

| Rule | Old | New default | Flag |
|---|---|---|---|
| Edge setback | 1 m | **0** | step 02 `--edge-setback` |
| Obstacle clearance | 0.5 m | **0** | step 02 `--obstacle-clearance` |
| East-West: gap inside a pair / after a pair | 0 / 0.40 m | 0 / 0.40 m (now the general default) | step 03 `--ew-pair-gap` |
| East-West: gap side by side | 0.05 m | **0.02 m** | step 03 `--ew-side-gap` |
| East-West grid offsets | every 0.25 m, building long axis | **every 0.05 m, long axis, most whole pairs** | â€” |
| Neat blocks: yield cut-off | 85% of p90 | **75%** | step 03 `--neat-min-share` |
| Neat blocks: smallest block | 12 mÂ² | **6 mÂ²** (in practice 4 panels, the 2 x 2 minimum) | step 03 `--neat-min-area` |
| Neat blocks: width | 2 panels both ways | 2 panels both ways, **an East-West pair counts as 2**, so a single column of whole pairs is kept; no single panels, no lone halves | â€” |
| Panel edge across the good-zone boundary | 0 (fully inside the cells) | **0.25 m** (half a LiDAR cell, ASSUMPTION) | step 03 `--edge-tolerance` |
| Rectangles of panels already installed | usable only where the LiDAR reads them as flat | usable and filled first (2183f5f); **OFF again since block-first placement (30 Nov 2026)**: layouts use the LiDAR alone | step 02 `--merge-existing-panels`, step 03 `--existing-panels` (legacy, opt-in) |
| Shade limit | 0.4 | **0.4, unchanged**: 0.5 and 0.6 add no neat panel on either test roof (table in the step 03 README) | step 03 `--max-shade` |

**Panel loss table (STEP 1, before the change).** Institut (yellow), 540 W, East-West, neat blocks, old rules, no case settings: 67 panels. The table starts from the ideal and adds the old rules one at a time. The last column switches only that rule off, starting from 67. Script: the same functions as step 02/03, with the old values.

| Rule added (old value) | Neat panels left | Removed | That rule alone off, from 67 |
|---|---|---|---|
| Ideal: LiDAR good zone (896.8 mÂ²), side gap 0.02 m, offsets every 0.05 m, no limits | 171 | â€” | â€” |
| Grid offsets every 0.25 m | 169 | 2 | +6 |
| Side gap 0.05 m | 168 | 1 | +5 |
| Obstacle buffer 0.5 m (zone 896.8 â†’ 752.8 mÂ²) | 124 | **44** | â€” |
| Edge setback 1 m (zone â†’ 624.5 mÂ²) | 105 | **19** | +15 |
| Shade limit 0.4 | 105 | 0 | 0 |
| Yield cut-off 85% of p90 | 105 | 0 | 0 |
| Min width 2 panels (drops the single columns of pairs on the narrow left strip) | 75 | **30** | +20 |
| Min block 12 mÂ² | 67 | 8 | +8 |

The pair spacing (0 inside, 0.40 m after) was the same before and after, so it removes nothing.

### Blind check (30 Nov 2026)

Both roofs: East-West, 540 W (`cep9_540`), neat blocks, roof treated as empty, **no `--case`** and no site setting. "Old" = the code of commit 67b0f59 run unchanged. "New" = this commit. Outputs are in `data\pv\blind_check\`; pictures: `institut_new_check.png`, `a160_new_check.png`, `a160_old_check.png` (layout on the ICGC photo), `<run>_options.png`.

```
python -m step02_pv_capacity.read_roof --lat 41.404361 --lon 2.2 --laz-dir data\lidar --out data\roof\cep9_yellow_good --panel-wp 540
python -m step03_simulate_generation.shade_yield --lat 41.404361 --lon 2.2 --laz-dir data\lidar --usable data\roof\cep9_yellow_good_usable.geojson --panel cep9_540 --compare-wp 540 --layout neat --orient eastwest --out data\pv\blind_check\institut_new
python -m step02_pv_capacity.read_roof --lat 41.39920581 --lon 2.19309956 --laz-dir data\lidar --out data\roof\a160_good --panel-wp 540
python -m step03_simulate_generation.shade_yield --lat 41.39920581 --lon 2.19309956 --laz-dir data\lidar --usable data\roof\a160_good_usable.geojson --panel cep9_540 --compare-wp 540 --layout neat --orient eastwest --out data\pv\blind_check\a160_new
```

**Institut.** Real: 108 panels in blocks B, C and D; the photo also shows block A, not in use (photo count Breno, `Project Notes/references/cep9/cep9-panels-counted-on-aerial.png`, project files): pink 7 Ã— 10 = 70, green 7 Ã— 4 = 28, blue 5 Ã— 2 = 10, yellow 2 Ã— 10 + 1 pair = 22. Official: 108 panels, 58.32 kWp, 73,750 kWh a year [CEP9 presentation; CEP9 tender]. The yellow strip (block A, exactly 22 panels) is treated as not in use and not counted in the 108 (4 Dec 2026, ASSUMPTION: likely a separate or inactive system); the real plant is the other three blocks, 70 + 28 + 10 = 108. IoU is measured against our four real rectangles (1, 2, 3, 5 = 280.1 mÂ², the step 02 reading after Breno's checks).

| Rule set | Panels | Without the yellow strip | kWp | kWh a year | kWh per kWp | IoU with the real rectangles |
|---|---|---|---|---|---|---|
| Real (photo / official) | 130 | 108 | 58.32 (official) | 73,750 (official) | 1,265 | 1 |
| Old, neat | 67 | 67 | 36.18 | 45,408 | 1,255 | 0.45 |
| **New, neat** (with edge tolerance and real rectangles first) | **162** | **152** | 87.48 | 109,433 | 1,251 | **0.50** |
| New, neat, before edge tolerance and real rectangles (3b5f299) | 138 | 131 | 74.52 | 93,227 | 1,251 | 0.42 |
| New, neat, before the long-axis fix (rows turned to the short axis, d31b522) | 136 | 128 | 73.44 | 92,215 | 1,256 | 0.50 |
| Old, fill the roof | 108 | 100 | 58.32 | 73,727 | 1,264 | 0.44 |
| New, fill the roof | 209 | 199 | 112.86 | 139,837 | 1,239 | 0.40 |

"Without the yellow strip" subtracts the panels whose centre lies within 1 m of rectangle 3.

Per block (panels whose centre is within 1 m of the real rectangle; IoU of those panels with that rectangle):

| Block (photo) | Photo | Our traced rectangle holds | Old neat | New neat | New, before edge tolerance and real rectangles | New, before the long-axis fix |
|---|---|---|---|---|---|---|
| Pink, big bottom-right (rect 1) | 70 (7 Ã— 10) | 60 (6 Ã— 10) | 50 (0.68) | 62 (0.79) | 65 (0.64) | 60 (0.75) |
| Green, centre (rect 2) | 28 (7 Ã— 4) | 20 (5 Ã— 4) | 8 (0.25) | 20 (0.78) | 18 (0.51) | 18 (0.59) |
| Yellow, left strip (rect 3) | 22 (2 Ã— 10 + 2) | 10 (1 Ã— 10) | 0 | 10 (0.72) | 7 (0.07) | 8 (0.54) |
| Blue, top strip (rect 5) | 10 (5 Ã— 2) | 5 (5 Ã— 1) | 0 | 9 (0.54) | 8 (0.72) | 6 (0.66) |
| Elsewhere (no real panels there) | 0 | â€” | 9 | **61** | 40 | 44 |

**Real vs ours on each real rectangle (30 Nov 2026, after the edge tolerance and real-rectangles-first rules).** Here a panel counts only when it lies fully on the rectangle (plus the 0.25 m tolerance). Real: the step 02 trace, panels per row Ã— half-rows. Ours: half-rows / panels.

| Rectangle | Real | 540 W neat, before | 540 W neat, after | 420 W neat, before | 420 W neat, after |
|---|---|---|---|---|---|
| 1 (big SE block) | 6 Ã— 10 = 60 | 9 / 45 | **10 / 60** | 9 / 63 | 10 / 80 |
| 2 (centre) | 5 Ã— 4 = 20 | 4 / 11 | **4 / 20** | 3 / 14 | 4 / 24 |
| 3 (NW strip) | 1 Ã— 10 = 10 | 0 / 0 | **10 / 10** | 9 / 9 | 10 / 10 |
| 5 (top strip, 1.8 m deep) | 5 Ã— 1 = 5 | 1 / 3 | **2 / 6** | 0 / 0 | 2 / 10 |
| Whole roof | 108 official, about 130 on the photo | 138 panels, 74.52 kWp, 93,227 kWh | **162 panels, 87.48 kWp, 109,433 kWh** | 197, 82.74 kWp, 103,890 kWh | 220, 92.40 kWp, 115,633 kWh |

kWh per kWp: 1,251 before and after (540 W). "Fill the roof", 540 W: 168 â†’ 209 panels.

**Why rows were missing, and the general fixes (30 Nov 2026).** Diagnosis on rectangles 1 and 3, in the roof's own frame:
- Rectangle 1 is 13.93 m along the rows Ã— 12.79 m across. 6 panels of 540 W need 6 Ã— 2.279 + 5 Ã— 0.02 = 13.77 m along. 5 pairs need 5 Ã— 2.234 + 4 Ã— 0.40 = 12.77 m across. So the real block has only 0.15 m and 0.02 m to spare. Rectangle 3 is 2.28 m along (exactly one 540 W panel) Ã— 12.78 m across.
- The good zone covers both almost fully (0.2 and 0.1 mÂ² missing), and it is already built from the LiDAR cells' edges, not their centres. So **neither edge loss nor erosion was the cause**. The pair gap, shade and yield weren't either: the panels were also missing in "fill the roof".
- **Cause 1, the panel-fully-inside check against 0.5 m cells.** A rectangle turned 38.5Â° to the raster has a staircase edge, so a block packed as tight as the real one doesn't fit. Laid only on the exact trace: 54 of 60 and 0 of 10. With a 0.25 m tolerance: 60 and 10.
- **Cause 2, the grid origin.** One grid for the whole roof is offset from the real blocks: on rectangle 3 it placed 0 panels of 540 W.

Fixes, the same for every roof:
- A panel edge may cross the good-zone boundary by up to **0.25 m**, half a LiDAR cell (ASSUMPTION: LiDAR resolution tolerance). `--edge-tolerance`, in East-West and south rows.
- **The rectangles of panels already installed count as usable.** In step 02 (roof treated as empty) they are merged with the good zone (`usable_lidar_only_m2` keeps the LiDAR-only figure). In step 03 (East-West) each rectangle is filled first with its own grid, then the rest of the roof with one grid. A 0.40 m gap (`SEED_GAP_M`, ASSUMPTION: the pair walkway) is kept from the seeded panels. They are found next to `--usable` (`<out>_existing_panels.geojson`, only when step 02 treated the roof as empty); `--existing-panels` and `--ignore-existing-panels` change that. No counts are given: only the rectangles. **Superseded on 30 Nov 2026:** with block-first placement (step 03 README) this seeding is off by default, so layouts can be scored fairly against the real plant.
- The 5 cm grid-offset search stays.

What it shows:
- **Every real rectangle now holds at least its real count** (60, 20, 10 and 6 against 60, 20, 10 and 5).
- **But the total is now above both real figures** (162 against about 130 on the photo and 108 official; 152 against 108 without yellow). 101 panels sit on or next to the real blocks. **61 go on parts of the roof the real plant leaves empty:** the long corridor north of the skylights, the raised north-west end, the strip north-east of block 1. The tolerance also lets more panels in there. Our rules have no reason to leave those areas empty: no shade, yield or size rule removes them. The real plant probably keeps them free for access or by choice, and we have no general rule for that yet.
- **Every block is short of the photo. The first reason is our traced rectangles, not a layout rule.** With the tender's 2.279 m panel along the row, the traced pink block (13.92 m) holds 6 per row, not 7 (7 need 16.0 m). The green trace holds 20, not 28. The yellow trace is one panel wide (2.28 m), not two. The blue trace is 1.8 m deep, less than one pair (2.234 m). So either the photo blocks are larger than our traces, or the real panel lies another way than the tender size suggests. This needs the photo, and no rule was changed for it.
- **Where the layout used to be short even of the trace** (green 18 of 20, yellow 7 of 10), the cause was the whole-roof grid and the cell staircase. Fixed by the two rules above.
- **Direction fixed (30 Nov 2026, after Breno's check of the picture).** The first version also tried rows along the short axis and kept it on the Institut (1 more whole pair), so its halves faced 128.5Â° and 308.5Â°: wrong. Now the rule for every roof: the ridge and each panel's long side run parallel to the long axis, so the halves face 218.5Â° and 38.5Â°, like the real plant. Neat: 136 â†’ 138 panels, 1,256 â†’ 1,251 kWh per kWp. The IoU went down (0.50 â†’ 0.42), because the one grid for the whole roof is now offset from the real big block: its rows start about a pair north-west of the real ones (`institut_new_check.png`). A160 is unchanged (it already ran along its long axis).
- **Yield per kWp stays right:** 1,251-1,256 kWh per kWp, against the real 1,265.

**A160** (roof treated as empty; the real roof has PV of unknown size): old neat **188 panels** (101.52 kWp, 131,271 kWh, 1,293 kWh per kWp) â†’ new neat **276 panels** (149.04 kWp, 187,597 kWh, 1,259 kWh per kWp). Fill the roof: 330 â†’ 357. Usable area 1,248.5 â†’ 1,324.2 mÂ². **After the edge tolerance and real rectangles first:** neat **291 panels** (157.14 kWp, 199,546 kWh, 1,270 kWh per kWp), fill the roof 372. Step 02 finds rectangles worth about 408 panels of existing PV on A160 (not checked by eye), and they now add to the usable area: 1,324.2 â†’ 1,392.7 mÂ². The new run kept the building axis (halves 135.9Â° / 315.9Â°). In `a160_new_check.png` the panels on the west side seem to spill past the roof edge. That is the building leaning in the orthophoto (7 floors), not panels off the roof: the layout follows the LiDAR outline.

Not rerun: the ROI (step 08), which still uses the 108-panel plant. No more follow-up with CEP9 is planned (4 Dec 2026). The website's roof section shows the latest Institut run.

The yield model uses each half's own azimuth. In step 03's neat blocks, each half is judged against the best panels facing the same way, so the half that faces away from the sun is not called "weak" by design. With `--one-deep-rows 4`, a single row of at least 4 panels also counts as a block (ASSUMPTION: the real strips 3 and 5 are one row deep); in East-West a pair is already 2 rows deep.

**Default only for the CEP9 case:** `step01_select_host/cases/cep9.json` has `"layout": {"orient": "eastwest", "one_deep_rows": 4}` on the Institut roof, and step 03 reads it with `--case cep9`. Every other case keeps south rows. The code has no CEP9 special case.

## Which way the panel rows point (`--orient` in step 03)

A flat roof is a free choice: rows can follow the building's walls, face due south, or sit at any angle in between. Rows square to the walls waste the least roof, but turned a few degrees they sometimes fit more panels. Panels turned away from south make a little less (at 10Â° tilt, 45Â° off south costs about 2.5%: an ASSUMPTION, `yield_factor` in `layout.py`).

| `--orient` | What it does |
|---|---|
| `building` (default, as in V1) | rows along the building edge nearest south |
| `south` | rows facing due south |
| `search` | lays the panels out every 5Â° from -45Â° to +45Â° around the building's axis (and at due south), scores each by panels Ã— sun factor, keeps the best, and prints the table |

**Test on the CEP9 roof (15 Nov 2026, usable area from step 02, building axis 136Â°):** the panel count moves between 194 and 207 (420 W) and between 136 and 152 (540 W) as the rows turn. The best is due south (+45Â° from the building axis) with 207 panels of 420 W, against 201 along the building axis. So on this roof turning the rows gains about 3%, not the large gain expected; other roofs may differ. Run `--orient search` on the A160 roof to compare. To be checked against another tool: see the Google Solar slot below.

## Checking our layout against another tool

The website can show a second tool's panel plan next to ours (`export_site_data --compare-image <file> --compare-caption "..."`). The best candidate is Google's Solar API / Project Sunroof view of the same roof. We have not got one yet: it needs a screenshot or an API key from a team member (do not paste the key in the repository).

**Test sites and LiDAR tiles.** Poblenou: sheets **433583 and 433584** (CEP9 school) and **432583** (A160 office), as named in `Sites/*.json`. Sheet 433584 has no building class, so the code treats its class-1 points as building. The old Eixample sheets 430582 and 430583 belong to V1 and are not used by the website. UPC Campus Nord needs its sheets listed in `Sites/upc_campus_nord.json` (still marked CHECK).


## Block-first placement and the real CEP9 blocks (30 Nov 2026)

Panel placement is now block-first for every option and panel size (`blocks.py`; step 03 README, "Block-first placement"). Briefly: one shared grid of whole East-West pairs (or whole south rows) in the roof's own frame, the largest valid rectangles first, block rules in metres and mÂ², and sunlight judged per block.

The real CEP9 panel blocks were redrawn from Breno's count on the Google Maps photo (`Project Notes/references/cep9/cep9-panels-counted-on-aerial.png`): D 7 Ã— 5 pairs = 70, C 7 Ã— 2 = 28, B 5 Ã— 1 = 10, A 2 Ã— 5 + 1 extra pair = 22; total 130. They are in `data\roof\cep9_real_blocks_reference.geojson` (picture `cep9_real_blocks_reference.png`). The file is an **answer key only**: the layout code never reads it (a test checks this), and `step03_simulate_generation/calibrate_blocks.py` and step 09's "Actual" tab use it to compare.

Each block covers its old trace (95-100%) and grows where the photo shows panels, staying inside the LiDAR good zone minus the skylights (99-100%). The old step 02 traces are kept in `data\roof\cep9_old_traces_step02.geojson`.

**Why the old trace of the NW strip (rectangle 3) was short:** it held one column of exactly 5 pairs (12.78 m), while the real strip has 2 columns and an extra pair on the outer column (6 pair-rows there). The detector cuts a photo blob where a row holds under 50% of the fullest row. The extra pair fills 1 of 2 columns, exactly 50%, so it was cut. Why the outer column was lost is not known; possibly it merges with the parapet in the photo. The "real panel rectangles first" rule then copied the short trace into the layout.

**Round 2 (30 Nov 2026):** block-first placement now also has a per-block grid shift, a separate skylight walkway (obstacle parts under 1 m above the roof, per LiDAR cell), the length rule "2 panels or 4.5 m, whichever is shorter", and tails. The "best blocks" option is removed. Results: step 03 README, "Calibration round 2".


