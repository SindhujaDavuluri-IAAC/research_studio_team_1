# AI surrogate run log

## Setup (13 Dec 2026)
- The checkout named in the task (`OneDrive\Desktop\Rooftops_RePowered_OperableFutures2026_Team1`) does not exist. Used `C:\Users\breno\rooftops_repowered_v2` (same `origin`), worktree at `C:\Users\breno\Rooftops_surrogate` on branch `ai-surrogate` from `origin/main` (50f0bd56).
- Interpreter: `py` (Python 3.14, scikit-learn 1.9.1, pandas 3.1.1). No new venv. Run with `PYTHONUTF8=1` because `status.json` has non-ASCII names and Windows defaults to cp1252.

## Step 1: collect_runs.py
- 792 ROI folders on disk (the task said about 450). 702 rows written to `real_runs.csv` across 13 buildings.
- Skipped: CEP9 (3 folders, fixed split); `*_legal_fee0` (87 folders, a fee sensitivity run, not one of the three routes the task names). Simpler option: leave them out.
- Unreadable folders: none.
- Choices made:
  - Run identity comes from the folder name `<building>[__<wp>_<max|neat>[_south]][__closed]_<demand>_<route>`. Runs with no layout in the name use the building's `main_layout` from `run_all/status.json`.
  - `panels` and `azimuth_deg` come from the `data/pv/<building>_*yield.json` variant whose kWp matches the run's kWp (every run matched).
  - `usable_m2` and `floor_m2` are per building (from `status.json`), so the `_south` roof-part runs share the main roof's usable m2.
  - `self_use_share` = host self-consumed / generation (host alone). `surplus_kwh` = host surplus. `shared_kwh` = used by all buildings minus used by the host, from the run's own sharing summary (`fixed_share_summary.json` for legal / legal_hourly, `battery_agent_summary.json` without battery for wired). `grid_kwh` = generation minus used by all buildings.
  - Payback = simple payback (`simple_payback_y`), as in `status.json`.
  - Guests by kind = number of guest buildings per use type (office, shop, school, home). `guest_members` counts each dwelling in a home block. `guest_demand_kwh` = sum of the guests' yearly use from the sharing summary.
  - `npv_b` / `payback_b` are blank when the run had no guests (189 rows).
- Recommended option in real runs: B 364, A 338, C 0.

## Step 2: make_variants.py, 5-variant timing (13 Dec 2026)
- Command: `PYTHONUTF8=1 py -m surrogate.make_variants --max-variants 5 --seed 0 --timing`
- Each variant: the hourly PV of a real base run (legal route, base demand, open weekends) x a scale 0.5-2.0 (ASSUMPTION: linear, shading unchanged) -> step 04 `host_table.run` with a demand = on-disk hourly shape (a real host's `demand_hourly.csv`, same kind and weekend schedule) x floor m2 x step 05 kWh/m2 (`office_demand.KWH_PER_M2`, `use_demand.USES`) -> step 07 `fixed_shares.main` (legal route, `--rule host_first`) on 0-8 guests sampled from the base building's step 07 candidates -> step 08 `roi.main` (legal, with the base building's step 06 battery folder). Steps 07 and 08 keep their logic in `main()`, so they are called in-process with their own `sys.argv`; no existing file was edited.
- First attempt hung before any variant: the clock check read the wrong column, no demand shapes loaded and `draw()` looped forever. Fixed (and the loop removed) before timing.
- Seconds per variant: 0.26, 0.22, 0.25, 0.27, 0.20 (mean 0.24 s). Per step: write inputs 0.02, step 04 0.09, guests 0.01, step 07 0.07, step 08 0.06. Plus about 0.7 s once per run for imports and loading the pool. Nothing near 3 s, so `--max-variants` stays at 2000.
- Estimated total for 2000 variants: about 8 minutes (well inside `--max-hours 4`).
- Notes for the full run:
  - Guests are sampled from the base run's step 07 candidate folder that has `demand_hourly.csv` (the wired-route list, up to 5 candidates), so draws above 5 are capped (variant 0 drew 7 and got 5) and buildings with no candidates get 0 (variant 1, one_parc). Widening the pool (e.g. the legal lists that carry hourly demand) is a later choice.
  - Keeping the base building's step 06 battery result lets step 08 still pick option C (variant 1 did). Step 3 will train A vs B only, as the task says.
- Stopped here on request; the full variant run and steps 3-5 are not done yet.
