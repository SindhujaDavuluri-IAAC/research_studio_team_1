# Part E: neighbour demand fix (8 Dec 2026)

Breno's "Sharing tab text and number fixes" prompt, part E. Branch `demand-fix-part-e`, made from `main` at 2346539e.

## The bug

Step 05 (`baseline_profiles.py`) gave each neighbour building a floor area of
**(footprint of all its buildings) x (floors of its tallest part)**.
A plot with an 11-floor tower and low wings was counted as 11 floors everywhere.
On the worked examples' top-5 partners this was up to 2.1 times too much (8 of 20 rows more than 1.3 times; see the
Part D table). Partner offices also used 120 kWh/m2, while the host offices use EMAS 79 / 97 / 115.

## What changed (E1 and E2)

| | Before | After |
|---|---|---|
| Floor area above ground | footprint x tallest part's floors | sum over Catastro building parts of (part footprint x that part's floors above ground), as the sports centres' covered floor already was |
| Blocks of flats | shops = footprint x 1 floor, flats = footprint x (floors - 1) | shops = ground floor area (parts with 1+ floor), flats = the rest |
| Partner offices | 120 kWh/m2 | EMAS 79 / 97 / 115 kWh/m2 (low / base / high, the run's scenario) |
| Partner schools, shops, homes' kWh rates | unchanged | unchanged (schools 60, shops 100, flats 1,000 + 18 kWh/m2): **open questions for Breno** |

- `step05_forecast_demand/baseline_profiles.py`: `floor_areas`, `building_from_catastro` (adds `floor_area_m2`,
  `ground_floor_m2`, `floor_area_source` to the Catastro cache; old cache entries fetch their parts once; if Catastro
  does not answer, the old estimate is kept and a warning is printed), `predict_yearly` (new `floor_area_m2`,
  `ground_floor_m2`, `scenario`), `PARTNER_OFFICE_KWH_PER_M2`.
- `step07_share_energy/candidates.py`: passes the floor areas and `--dataset-scenario` to `predict_yearly`.
- Hosts are not changed (step 04 and run_all_properties' own Catastro floor areas).
- Tests: `tests/test_step05_partner_floor_area.py`, `tests/test_tools_diagnose_partner_floor_area.py`
  (with a real Catastro reply in `tests/data/`).

## On the laptop (needs internet for Catastro)

From the repository root, in PowerShell:

```powershell
# 1. Python, once
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

# 2. tests
cd Pipeline
python -m pytest -q tests/test_step05_partner_floor_area.py tests/test_tools_diagnose_partner_floor_area.py tests/test_step07_fixed_shares.py tests/test_step08_roi.py

# 3. DIAGNOSTIC FIRST: is the bug real? (about 1 minute, reads only)
python tools/diagnose_partner_floor_area.py
```

The diagnostic asks Catastro again for the top 5 partners of each worked example and prints four checks:

- **A**: the website's kWh = the old formula on the cache (the website really came from the old floor area)
- **B**: the cache = Catastro today
- **C**: old floor area more than 1.3 x the per-part sum (the fix)
- **D**: old floor area more than 1.3 x Catastro's own official area minus the floors below ground
  (a second measure that does not use the floor counts above ground)

The bug is real if A and B hold for almost every row and rows are flagged by both C and D.
It saves `Pipeline/data/diagnostics/partner_floor_area_check.csv`. **Stop here and send the result to Breno.**

```powershell
# 4. the rerun (E3), one worked example at a time; keep the laptop awake and online
python run_all_properties.py --only esc_pereiv --from-step 7 --all-layouts --south
python run_all_properties.py --only esc_bogatell --from-step 7 --all-layouts --south
python run_all_properties.py --only p180 --from-step 7 --all-layouts --south
python run_all_properties.py --only a160 --from-step 7 --all-layouts --south

# 5. before / after table for the team
python tools/compare_demand_fix.py
```

`--from-step 7` reuses the roofs, host tables and prices on disk and reruns the neighbours, steps 07-09 and the
website files. The first run is slower: it adds the floor areas to every plot in the Catastro cache (two Catastro
requests per plot, once). `compare_demand_fix.py` saves `Pipeline/data/diagnostics/demand_fix_before_after.md`.

The other screening buildings (sa65, atrium_22, smart22, ...) keep their old partner demand until they are rerun
the same way.
