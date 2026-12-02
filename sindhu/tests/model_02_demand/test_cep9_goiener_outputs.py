"""Check the research datasets are complete and retain their safety labels."""
import csv
import json
import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'datasets/synthetic/cep9_goiener'


def test_scenario_years_and_targets():
    manifest = json.loads((ROOT / 'provenance.json').read_text(encoding='utf-8'))
    hours, sums = defaultdict(set), defaultdict(float)
    with (ROOT / 'hourly_demand_scenarios.csv').open(encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            key = row['building_id'] + ':' + row['scenario']
            timestamp = datetime.fromisoformat(row['timestamp_nominal_local'])
            value = float(row['demand_kwh'])
            assert timestamp.year == 2023 and timestamp.tzinfo is None
            assert timestamp not in hours[key]
            assert math.isfinite(value) and value >= 0
            assert row['hypothetical'] == 'true'
            assert row['training_eligible'] == row['energy_sharing_eligible'] == 'false'
            hours[key].add(timestamp)
            sums[key] += value
    assert len(hours) == 15
    assert set(hours) == set(manifest['annual_targets_kwh'])
    for key in hours:
        assert len(hours[key]) == 8760
        assert math.isclose(sums[key], manifest['annual_targets_kwh'][key], abs_tol=0.00001)


def test_typology_templates_normalized():
    counts, totals = defaultdict(int), defaultdict(float)
    with (ROOT / 'hourly_typology_templates.csv').open(encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            value = float(row['fraction_of_assumed_annual_kwh'])
            assert math.isfinite(value) and value >= 0
            counts[row['source_typology']] += 1
            totals[row['source_typology']] += value
    assert len(counts) == 10
    assert {'education', 'office', 'household', 'hospitality'} <= set(counts)
    assert all(n == 8760 for n in counts.values())
    assert all(math.isclose(v, 1, abs_tol=0.00000001) for v in totals.values())
