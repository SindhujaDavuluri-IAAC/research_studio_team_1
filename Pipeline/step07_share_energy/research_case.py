"""Run a site-independent, synthetic-only sharing experiment from a JSON case.

Paths in the case are relative to the pipeline working directory. Inputs must
cover the same full UTC year; time alignment is never inferred across years.
This research runner does not decide eligibility or create an agreement.
"""
import argparse
import csv
import hashlib
import json
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from step05_forecast_demand import demand_dataset
from step07_share_energy.frozen_replay import replay
from step07_share_energy.research_a160_frozen_replay import select_group


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_solar(path, convention, naive_utc=False):
    if convention not in ('utc_hour_start', 'sample_in_containing_utc_hour'):
        raise ValueError('Specify a supported solar timestamp convention')
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if len(rows) not in (8760, 8784):
        raise ValueError('Solar must have a complete year of hourly data')
    stamps, values = [], []
    for row in rows:
        t = pd.Timestamp(row['time_utc'])
        if pd.isna(t):
            raise ValueError('Solar timestamps must explicitly identify UTC')
        if t.tzinfo is None and naive_utc:
            t = t.tz_localize('UTC')
        if t.tzinfo is None or t.utcoffset() != timedelta(0):
            raise ValueError('Solar timestamps must explicitly identify UTC or declare the naive-UTC assumption')
        if t.second or t.microsecond or t.nanosecond or (convention == 'utc_hour_start' and t.minute):
            raise ValueError('Solar timestamp does not match the declared convention')
        stamps.append(t.tz_convert('UTC'))
        values.append(float(row['kwh']))
    index = pd.DatetimeIndex(stamps)
    if not np.all((index[1:] - index[:-1]) == pd.Timedelta(hours=1)):
        raise ValueError('Solar timestamps must be unique, consecutive UTC hours')
    solar = np.asarray(values, dtype=float)
    if not np.isfinite(solar).all() or (solar < 0).any():
        raise ValueError('Solar must be finite and nonnegative')
    return index, solar


def run(case_path):
    case_path = Path(case_path)
    case = json.loads(case_path.read_text(encoding='utf-8'))
    case_id = case.get('case_id')
    ids, scenarios = case.get('participants'), case.get('scenarios')
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError('A case_id is required')
    if not isinstance(ids, list) or not ids or len(ids) > 13 or any(not isinstance(i, str) or not i.strip() for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('Specify a host and up to 12 unique participant IDs')
    if not isinstance(scenarios, list) or not scenarios or any(not isinstance(s, str) or not s for s in scenarios) or len(set(scenarios)) != len(scenarios):
        raise ValueError('Specify unique demand scenarios')
    if case.get('research_only') is not True or not str(case.get('solar_source', '')).strip():
        raise ValueError('Research-only flag and solar source are required')
    solar_path, profiles_path = Path(case['solar_csv']), Path(case['demand_csv'])
    times, solar = read_solar(solar_path, case.get('solar_time_convention'), case.get('solar_naive_timestamps_are_utc') is True)
    hours = times.floor('h')
    split = pd.Timestamp(case['evaluation_start_utc'])
    if pd.isna(split) or split.tzinfo is None or split.utcoffset() != timedelta(0) or split != split.floor('h'):
        raise ValueError('Evaluation start must be an explicit whole UTC hour')
    plan = np.asarray(hours < split)
    if not plan.any() or plan.all() or split != hours[~plan][0]:
        raise ValueError('Evaluation start must match a solar hour and leave a planning period')
    data = demand_dataset.load(profiles_path)
    # demand_dataset takes UTC datetime64 values and matches the containing
    # hour. Synthetic override is restricted to this labelled research runner.
    demand_times = times.tz_localize(None).to_numpy(dtype='datetime64[m]')
    results = []
    for scenario in scenarios:
        loads, sources = [], {}
        for participant in ids:
            series = data.get((participant, scenario))
            if series is None:
                raise ValueError(f'Missing {participant}/{scenario}; no silent proxy fallback')
            if series.time_kind != 'utc':
                raise ValueError(f'{participant}/{scenario} requires explicit UTC demand')
            value, source = demand_dataset.demand(data, participant, scenario, demand_times, allow_ineligible=True)
            loads.append(value)
            sources[participant] = {'origin': series.origin, 'typology': series.typology,
                                    'hypothetical': series.hypothetical, 'source_label': source,
                                    'warnings': [s for s in series.issues if s.startswith('warning')]}
        loads = np.asarray(loads)
        selected, groups = select_group(solar[plan], loads[:, plan])
        chosen = replay([ids[i] for i in selected], hours[plan], solar[plan], loads[list(selected)][:, plan],
                        hours[~plan], solar[~plan], loads[list(selected)][:, ~plan])
        all_members = replay(ids, hours[plan], solar[plan], loads[:, plan],
                             hours[~plan], solar[~plan], loads[:, ~plan])
        results.append({'scenario': scenario, 'demand_sources': sources, 'all_participants': all_members,
                        'planning_selection': {'participants': [ids[i] for i in selected],
                            'groups_compared': groups, 'objective': 'Maximum planning-period group solar use; fewer participants break ties.',
                            'held_out_replay': chosen}})
    inputs = {'case': sha(case_path), 'solar': sha(solar_path), 'demand': sha(profiles_path)}
    sidecar = profiles_path.with_suffix('.provenance.json')
    if sidecar.exists():
        inputs['demand_provenance'] = sha(sidecar)
    return {'case_id': case_id, 'research_only': True, 'hypothetical': True,
            'energy_sharing_eligible': False, 'not_a_recommendation': True,
            'solar_source': case['solar_source'], 'solar_time_convention': case['solar_time_convention'],
            'solar_naive_timestamps_are_utc': case.get('solar_naive_timestamps_are_utc') is True,
            'time_approximation': ('Solar samples are paired with containing demand hours, not exact interval overlap.'
                                   if case['solar_time_convention'] == 'sample_in_containing_utc_hour' else None),
            'input_paths': {'case': str(case_path), 'solar': str(solar_path), 'demand': str(profiles_path)},
            'input_sha256': inputs, 'evaluation_start_utc': split.isoformat(),
            'limitations': ['Synthetic research scenarios, not local validation.',
                'Participant eligibility, consent, finance and site suitability are not checked.',
                'Groups and coefficients are selected separately by scenario using planning data only.'],
            'results': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = run(args.case)
    if args.out.resolve() in {args.case.resolve(), Path(result['input_paths']['solar']).resolve(), Path(result['input_paths']['demand']).resolve()}:
        raise ValueError('Output must not overwrite an input')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(f"Research-only case {result['case_id']}: {len(result['results'])} scenarios -> {args.out}")


if __name__ == '__main__':
    main()
