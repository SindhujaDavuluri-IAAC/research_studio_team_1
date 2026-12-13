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
