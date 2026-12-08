"""Explicit, hypothetical year replay for an isolated A160 integration test.

No measurement or installed system is represented. The original source is kept.

Defaults are A160's (no arguments: as before). For another site (2 Dec 2026, e.g. the CEP9
side run on the contract dataset):
    python -m step04_read_host_demand.research_solar_replay --solar data\\pv\\cep9_institut_108_hourly.csv ^
        --dataset examples\\pseudo_demand_bcn_2025\\cep9_hourly_demand_scenarios.csv --building-id quatre_cantons ^
        --dest data\\research\\cep9_contract_2025 --case "CEP9 side run; not the website benchmark"
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from step04_read_host_demand.host_table import read_hourly
from step02_pv_capacity.roof_source import roof_source_of_solar
from step05_forecast_demand import demand_dataset

SOURCE = Path('data/pv/a160_blocks_hourly_540_neat.csv')
DATASET = Path('../Datasets/synthetic/a160_pseudo_demand_bcn_2025/a160_hourly_demand_scenarios.csv')
DEST = Path('data/research/a160_2025_replay')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(source=None, dataset=None, dest=None, building_id='A160', scenario='base', case='A160 only; not CEP9'):
    SOURCE_, DATASET_, DEST_ = Path(source or SOURCE), Path(dataset or DATASET), Path(dest or DEST)
    return _build(SOURCE_, DATASET_, DEST_, building_id, scenario, case)


def _build(SOURCE, DATASET, DEST, building_id, scenario, case):
    times, generation = read_hourly(SOURCE)
    if len(times) != 8760 or not np.isfinite(generation).all() or (generation < 0).any():
        raise SystemExit('Expected 8760 nonnegative finite solar values')
    if len(np.unique(times)) != len(times) or not np.all(np.diff(times) == np.timedelta64(60, 'm')):
        raise SystemExit('Solar timestamps must be unique and continuous')
    if not all(str(t).startswith('2023-') and str(t).endswith(':30') for t in times):
        raise SystemExit('Expected the documented 2023 solar sample at minute 30')
    demand = demand_dataset.load(DATASET).get((building_id, scenario))
    if demand is None or demand_dataset.errors(demand) or demand.time_kind != 'utc' or len(demand.times) != 8760:
        raise SystemExit(f'Expected a complete verified-format {building_id} {scenario} profile')
    targets = demand.times + np.timedelta64(30, 'm')
    source_by_key = {str(t)[5:]: float(value) for t, value in zip(times, generation)}
    values = np.array([source_by_key[str(t)[5:]] for t in targets])
    if not np.isclose(values.sum(), generation.sum(), rtol=0, atol=1e-6):
        raise SystemExit('Replay must preserve annual generation')
    DEST.mkdir(parents=True, exist_ok=True)
    out = DEST / 'hypothetical_solar_2025_replay.csv'
    with out.open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['time_utc', 'kwh'])
        writer.writerows((str(t), f'{v:.8f}') for t, v in zip(targets, values))
    meta = {
        'case': case, 'building_id': building_id, 'research_only': True, 'hypothetical': True,
        'energy_sharing_eligible': False, 'source_solar': str(SOURCE), 'source_sha256': sha(SOURCE),
        'demand_dataset': str(DATASET), 'demand_sha256': sha(DATASET), 'output_sha256': sha(out),
        'rows': len(targets), 'generation_kwh': float(values.sum()),
        'roof_source': roof_source_of_solar(SOURCE),
        'method': 'Replay 2023 solar on the 2025 local-demand UTC clock by matching UTC month, day, hour and minute. First target hour uses the source December 31 hour (cyclic boundary). No averaging, weather prediction or lost energy.',
        'limitations': 'Hypothetical model yield, not measured existing A160 generation. 2023 weather replayed onto 2025: no same-weather demand. The 30-minute PVGIS sample is paired with the containing demand clock hour, not exact interval overlap. Scenario-only, no agreement or billing eligibility.',
    }
    (DEST / 'solar_replay.provenance.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
    print(f'Research-only replay: {len(targets)} hours, {values.sum():,.1f} kWh -> {out}')
    return out


def main():
    ap = argparse.ArgumentParser(description='Research-only: replay a 2023 solar year onto a contract dataset clock')
    ap.add_argument('--solar', help=f'step 03 hourly solar (default {SOURCE})')
    ap.add_argument('--dataset', help=f'contract demand dataset (default {DATASET})')
    ap.add_argument('--building-id', default='A160', help='the host in the dataset (its clock is used)')
    ap.add_argument('--scenario', default='base')
    ap.add_argument('--dest', help=f'output folder (default {DEST})')
    ap.add_argument('--case', default='A160 only; not CEP9')
    args = ap.parse_args()
    build(args.solar, args.dataset, args.dest, args.building_id, args.scenario, args.case)


if __name__ == '__main__':
    main()
