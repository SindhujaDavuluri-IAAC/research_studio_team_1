"""Experiment (8 Dec 2026, not published): P180 South with the rows facing true south (azimuth 180) instead of
layout.facing_azimuth (135.8 deg for P180). Same inputs, tilts 10-35, shade rules, panel types and options as the
published South run (run_all_properties.south_cmd); only the azimuth changes, by replacing facing_azimuth for this
process. Run from Pipeline/:  py data/experiments/p180_true_south/run_true_south.py"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[3]          # Pipeline/
sys.path.insert(0, str(HERE))

from step02_pv_capacity import layout              # noqa: E402

layout.facing_azimuth = lambda footprint: 180.0     # true south for every layout this process makes

import run_all_properties as rap                    # noqa: E402
from step03_simulate_generation import shade_yield  # noqa: E402

cmd = rap.south_cmd("data/pv/p180_empty_blocks", "p180")
cmd = cmd[2:]                                       # drop "-m step03_simulate_generation.shade_yield"
cmd[cmd.index("--out") + 1] = "data/experiments/p180_true_south/p180_true_south"
cmd[cmd.index("--layout") + 1] = "max"              # main picture: 540 W "Fill the roof"
print("shade_yield", " ".join(cmd))
sys.argv = ["shade_yield", *cmd]
shade_yield.main()
