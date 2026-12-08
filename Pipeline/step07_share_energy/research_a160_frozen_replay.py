"""A160 synthetic research replay, with fixed shares learned before evaluation.

Run from pipeline/: python -m step07_share_energy.research_a160_frozen_replay
The solar sample is paired with its containing demand hour as an approximation.
No outcomes are eligible for real-world sharing or investment decisions.
"""
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

from step04_read_host_demand.host_table import read_host_table, read_hourly
from step05_forecast_demand import demand_dataset
from step07_share_energy.frozen_replay import replay
from step07_share_energy import allocation

ROOT = Path('data/research/a160_2025_replay')
PROFILES = Path('../Datasets/synthetic/a160_pseudo_demand_bcn_2025/a160_hourly_demand_scenarios.csv')
PARTICIPANTS = ('A160', 'NH_POBLENOU', 'ITAEB', 'CDG95_97')
SPLIT = np.datetime64('2025-10-01T00:00')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def select_group(generation, demands):
    """Exhaustive research screen based only on the supplied planning hours."""
    ranking = []
    for size in range(len(demands)):
        for guests in itertools.combinations(range(1, len(demands)), size):
            indices = (0,) + guests
            beta = allocation.fixed(generation, demands[list(indices)])[:, 0]
            score = float(np.minimum(beta[:, None] * generation, demands[list(indices)]).sum())
            ranking.append((score, indices))
    return max(ranking, key=lambda row: (row[0], -len(row[1])))[1], len(ranking)


def main():
    meta = json.loads((ROOT / 'solar_replay.provenance.json').read_text(encoding='utf-8'))
    solar_path = ROOT / 'hypothetical_solar_2025_replay.csv'
    if sha(solar_path) != meta['output_sha256'] or sha(PROFILES) != meta['demand_sha256']:
        raise ValueError('Solar replay or demand inputs have changed; regenerate and review provenance')
    times, solar = read_hourly(solar_path)
    if len(times) != 8760 or not np.all(times.astype('datetime64[m]').astype('int64') % 60 == 30):
        raise ValueError('Expected the documented hourly solar samples at minute 30')
    # Explicit approximation: label each solar sample by its containing demand
    # hour. This does not claim that the generation is an exact interval total.
    hours = times.astype('datetime64[h]').astype('datetime64[m]')
    utc = pd.to_datetime(hours, utc=True)
    plan = hours < SPLIT
    if not plan.any() or plan.all():
        raise ValueError('Planning and evaluation periods must both have data')
    data = demand_dataset.load(PROFILES)
    results = []
    for scenario in ('low', 'base', 'high'):
        host = read_host_table(ROOT / scenario / 'host')
        if not np.array_equal(host['times'], times) or not np.allclose(host['generation_kwh'], solar, atol=1e-4, rtol=0):
            raise ValueError(f'{scenario} host does not match the recorded solar replay')
        vectors = []
        for participant in PARTICIPANTS:
            value = demand_dataset.demand(data, participant, scenario, times, allow_ineligible=True)
            if value is None:
                raise ValueError(f'Missing synthetic profile: {participant}/{scenario}')
            vectors.append(value[0])
        loads = np.asarray(vectors)
        if not np.allclose(loads[0], host['host_demand_kwh'], atol=1e-4, rtol=0):
            raise ValueError(f'{scenario} host demand does not match the synthetic contract')
        result = replay(PARTICIPANTS, utc[plan], solar[plan], loads[:, plan],
                        utc[~plan], solar[~plan], loads[:, ~plan])
        result['scenario'] = scenario
        # Select a group only on the planning period, including the empty
        # group. The held-out period never participates in selection or shares.
        selected, groups_compared = select_group(solar[plan], loads[:, plan])
        chosen = replay([PARTICIPANTS[i] for i in selected], utc[plan], solar[plan],
                        loads[list(selected)][:, plan], utc[~plan], solar[~plan], loads[list(selected)][:, ~plan])
        result['planning_selected_group'] = {'participants': [PARTICIPANTS[i] for i in selected],
            'planning_objective': 'Highest group solar use; fewer participants break ties. No cost or eligibility screen.',
            'planning_groups_compared': groups_compared, 'held_out_replay': chosen}
        results.append(result)
    record = {'research_only': True, 'hypothetical': True, 'energy_sharing_eligible': False,
              'validation_of_real_buildings': False,
              'participant_selection': 'All three previously identified A160 candidates; no selection based on evaluation data.',
              'planning_split': 'Before 2025-10-01T00:00Z; evaluation starts at that timestamp.',
              'time_approximation': meta['limitations'],
              'limitations': ['Synthetic GoiEner/Barcelona-fitted demand; not site measurements.',
                              '2023 modelled weather replayed on 2025; no matching 2025 observed generation.',
                              'Temporal holdout uses related synthetic profiles, not independent site validation.',
                              'Fixed shares, candidate participation and eligibility are hypothetical.',
                              'No tariff, financial results or legal conclusions are calculated.'],
              'inputs_sha256': {'solar': sha(solar_path), 'profiles': sha(PROFILES)}, 'results': results}
    dest = ROOT / 'frozen_temporal_replay.json'
    dest.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(f'Research-only synthetic replay: {len(results)} scenarios -> {dest}')


if __name__ == '__main__':
    main()
