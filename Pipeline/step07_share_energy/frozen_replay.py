"""Site-independent research replay of a fixed sharing plan.

Plan and evaluation inputs must represent separate, contiguous UTC hours. This
module neither checks legal eligibility nor authorises use of demand profiles.
It is a research accounting component, not a bypass for the dataset loader.
"""
import numpy as np
import pandas as pd

from step07_share_energy import allocation


def _period(times, gen, demands, n):
    raw = list(times)
    if not raw:
        raise ValueError('Period must contain hours')
    parsed = []
    for item in raw:
        stamp = pd.Timestamp(item)
        if pd.isna(stamp) or stamp.tzinfo is None or stamp.utcoffset().total_seconds() != 0:
            raise ValueError('Timestamps must explicitly identify UTC')
        if stamp.minute or stamp.second or stamp.microsecond or stamp.nanosecond:
            raise ValueError('Timestamps must be aligned to whole hours')
        parsed.append(stamp.tz_convert('UTC'))
    index = pd.DatetimeIndex(parsed)
    if len(index) > 1 and not np.all((index[1:] - index[:-1]) == pd.Timedelta(hours=1)):
        raise ValueError('Timestamps must be ordered, unique and consecutive hourly UTC values')
    g, d = np.asarray(gen, dtype=float), np.asarray(demands, dtype=float)
    if g.shape != (len(index),) or d.shape != (n, len(index)):
        raise ValueError('Generation and participant demand must align with timestamps')
    if not np.isfinite(g).all() or not np.isfinite(d).all() or (g < 0).any() or (d < 0).any():
        raise ValueError('Energy inputs must be finite and nonnegative')
    return index, g, d


def replay(ids, plan_times, plan_generation, plan_demand, test_times, test_generation, test_demand):
    """Freeze plan-period shares, then compare them with host-only in a later period.

    The first ID is the host. A site may use any number of participants. The
    caller is responsible for sources, time alignment, consent and eligibility.
    Nothing here trains an AI model or estimates a financial return.
    """
    ids = list(ids)
    if not ids or any(not isinstance(i, str) or not i.strip() for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('Participant IDs must be nonempty and unique')
    pt, pg, pdemand = _period(plan_times, plan_generation, plan_demand, len(ids))
    tt, tg, tdemand = _period(test_times, test_generation, test_demand, len(ids))
    if pt[-1] >= tt[0]:
        raise ValueError('Evaluation must start after the entire planning period')
    beta = allocation.fixed(pg, pdemand)[:, 0]
    host_beta = np.zeros(len(ids)); host_beta[0] = 1.0

    def evaluate(shares):
        assigned = shares[:, None] * tg
        used = np.minimum(assigned, tdemand)
        excess = assigned - used
        if not np.allclose((used + excess).sum(axis=0), tg, rtol=0, atol=1e-8):
            raise AssertionError('Hourly generation not conserved')
        return {'generated_kwh': float(tg.sum()), 'used_kwh': float(used.sum()),
                'excess_kwh': float(excess.sum()),
                'participants': {identifier: {'coefficient': float(shares[i]),
                                               'used_kwh': float(used[i].sum()),
                                               'excess_kwh': float(excess[i].sum())}
                                 for i, identifier in enumerate(ids)}}

    host = evaluate(host_beta)
    sharing = evaluate(beta)
    return {'research_only': True, 'not_a_recommendation': True,
            'plan_period_utc': [pt[0].isoformat(), pt[-1].isoformat()],
            'evaluation_period_utc': [tt[0].isoformat(), tt[-1].isoformat()],
            'frozen_coefficients': dict(zip(ids, beta.tolist())),
            'host_only': host, 'fixed_share': sharing,
            'change_in_used_kwh': sharing['used_kwh'] - host['used_kwh'],
            'note': 'Frozen fixed shares are a hypothetical allocation; independent local validation and eligibility checks are required.'}
