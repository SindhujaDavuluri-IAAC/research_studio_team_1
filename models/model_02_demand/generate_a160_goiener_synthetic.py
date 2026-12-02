"""Produce research-only A160 cluster profiles using GoiEner-derived shapes."""
import csv
import hashlib
import io
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from zipfile import ZipFile

from models.model_02_demand.generate_cep9_goiener_synthetic import read_profiles, yearly_weights

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / 'datasets/synthetic/literature_reference/Roofscapes_A160_Synthetic_Data_Literature_Calibrated_Hourly_Update.zip'
MEMBER = 'datasets/synthetic/a160_cluster/electricity_benchmarks.csv'
DEST = ROOT / 'datasets/synthetic/a160_goiener'
TYPES = {'A160': 'office', 'ITAEB': 'education', 'CDG95_97': 'household', 'NH_POBLENOU': 'hospitality'}
SCENARIOS = {'low', 'base', 'high'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    # Only annual benchmark assumptions are reused. The old hourly data and
    # its US/Swiss schedule assumptions are not inputs to these profiles.
    with ZipFile(ARCHIVE) as archive:
        raw = archive.read(MEMBER)
    records = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    selected = [r for r in records if r['building_id'] in TYPES and r['scenario'] in SCENARIOS]
    keys = [(r['building_id'], r['scenario']) for r in selected]
    if len(keys) != 12 or set(keys) != {(building, scenario) for building in TYPES for scenario in SCENARIOS}:
        raise ValueError('Expected exactly one annual benchmark for each building and scenario')
    for r in selected:
        value = float(r['annual_electricity_target_kwh'])
        if not math.isfinite(value) or value <= 0:
            raise ValueError('Annual assumptions must be finite and positive')
    shapes, daily = read_profiles()
    start = datetime(2023, 1, 1)
    hours = [start + timedelta(hours=i) for i in range(8760)]
    weights = {kind: yearly_weights(kind, hours, shapes, daily) for kind in set(TYPES.values())}
    DEST.mkdir(parents=True, exist_ok=True)
    output = DEST / 'hourly_demand_scenarios.csv'
    with output.open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['scenario', 'building_id', 'source_typology', 'timestamp_nominal_local', 'demand_kwh', 'data_origin', 'hypothetical', 'training_eligible', 'energy_sharing_eligible'])
        for r in selected:
            building, scenario = r['building_id'], r['scenario']
            kind = TYPES[building]
            annual = float(r['annual_electricity_target_kwh'])
            for h, weight in zip(hours, weights[kind]):
                writer.writerow([scenario, building, kind, h.isoformat(timespec='minutes'), f'{annual * weight:.9f}', 'SYNTHETIC_GOIENER_ANALOG', 'true', 'false', 'false'])
    manifest = {
        'description': 'A160 cluster: GoiEner-derived hourly shapes scaled to historical annual literature-based assumptions, not site measurements',
        'case': 'A160, separate from CEP9', 'source_dataset': 'https://doi.org/10.5281/zenodo.7362094',
        'upstream_tables': 'external/breno_pipeline_snapshot/pipeline/examples/demand_model/',
        'upstream_table_sha256': {name: sha(ROOT / 'external/breno_pipeline_snapshot/pipeline/examples/demand_model' / name) for name in ('hourly_shape.csv', 'daily_averages.csv')},
        'benchmark_archive': str(ARCHIVE.relative_to(ROOT)), 'benchmark_archive_sha256': sha(ARCHIVE),
        'benchmark_member': MEMBER, 'benchmark_member_sha256': hashlib.sha256(raw).hexdigest(),
        'annual_assumptions': [{k: r[k] for k in ('building_id', 'scenario', 'annual_electricity_target_kwh', 'source_ids', 'benchmark_source_urls', 'derivation_note')} for r in selected],
        'method': 'Normalize GoiEner-derived monthly, seasonal and weekday/weekend typology weights for nominal 2023, then scale to each assumed annual target. The annual targets are illustrative estimates; all scenarios for a typology have the same normalized hourly shape.',
        'calendar': '2023 nominal local wall-clock labels, 8760 entries; no timezone or DST conversion, not UTC-aligned. Do not join to PV.',
        'limitations': 'GoiEner is mostly Basque Country, not Barcelona; upstream assumes source timestamps UTC without confirmation. No building-specific schedules, holidays, weather response, CEP9 or A160 meter validation. The underlying annual magnitudes require independent review and are not site measurements. No statistical confidence intervals.',
        'hypothetical': True, 'training_eligible': False, 'energy_sharing_eligible': False,
        'rows': len(hours) * len(selected), 'output_sha256': sha(output),
    }
    (DEST / 'provenance.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'Created {manifest["rows"]} research-only GoiEner-based hourly rows in {output}')
    return manifest


if __name__ == '__main__':
    run()
