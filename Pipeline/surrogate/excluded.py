"""Studied buildings left out of the AI's training and roof rules (surrogate/excluded_buildings.json).

Their real runs stay in real_runs.csv and on the website as studied buildings. train.py, roof_shape.py,
quantiles.py and the kWp / kWh range rule of the estimate writers (predict.real_ratios) skip them by default;
`py -m surrogate.train --include-excluded` puts them back for one training run.
"""
from __future__ import annotations

import json
from pathlib import Path

FILE = Path(__file__).with_name("excluded_buildings.json")


def excluded() -> dict[str, str]:
    """{building id: reason}; empty when the file is missing."""
    if not FILE.exists():
        return {}
    return json.loads(FILE.read_text(encoding="utf-8"))


def ids() -> set[str]:
    return set(excluded())
