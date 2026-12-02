import csv
import json
import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2] / 'datasets/synthetic/a160_goiener'


def test_synthetic_scenarios_are_complete_labeled_and_match_assumptions():
    manifest = json.loads((ROOT / 'provenance.json').read_text(encoding='utf-8'))
    targets = {(r['building_id'], r['scenario']): float(r['annual_electricity_target_kwh']) for r in manifest['annual_assumptions']}
    counts, totals, dates = defaultdict(int), defaultdict(float), defaultdict(set)
    with (ROOT / 'hourly_demand_scenarios.csv').open(encoding='utf-8', newline='') as f:
        for r in csv.DictReader(f):
            key = (r['building_id'], r['scenario'])
            t = datetime.fromisoformat(r['timestamp_nominal_local'])
            value = float(r['demand_kwh'])
            assert t.year == 2023 and t.tzinfo is None and t not in dates[key]
            assert math.isfinite(value) and value >= 0
            assert r['data_origin'] == 'SYNTHETIC_GOIENER_ANALOG'
            assert r['hypothetical'] == 'true'
            assert r['training_eligible'] == r['energy_sharing_eligible'] == 'false'
            dates[key].add(t)
            counts[key] += 1
            totals[key] += value
    assert len(targets) == 12 and counts.keys() == targets.keys()
    assert all(v == 8760 for v in counts.values())
    assert all(math.isclose(totals[k], target, abs_tol=0.00001) for k, target in targets.items())
    assert manifest['energy_sharing_eligible'] is False
