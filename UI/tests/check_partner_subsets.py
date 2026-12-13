"""Read-only check of the partner choice list and its precomputed subsets in the published case files (7 Dec 2026).

    python UI/tests/check_partner_subsets.py

One row per building x schedule x layout x scenario x route (agreed = fixed shares, agreed_hourly = hourly coefficients):
candidates within 100 m, length of the ranking (the clickable choice list), default_n, communities, the sharing subsets
(partner_subsets.subsets) and the ROI subsets (roi[route].subsets), plus any missing keys.
Flags: TOO FEW if the ranking is shorter than min(5, candidates); MISMATCH if the sharing subsets are not 2^len(ranking)
or the ROI subsets differ from the sharing subsets. Removing one partner from any subset may raise the shared kWh a
little (with hourly coefficients a partner that can't use all of its share lowers the total slightly; see the
smallprint under the partner list): a rise of 1-2% is reported as WARN UP>1%, above 2% as FAIL UP>2%.
Exit code 1 if any row fails; warnings alone exit 0.
"""
import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'data'
BUILDINGS = ['esc_pereiv', 'p180', 'esc_bogatell', 'a160', 'cem_bogatell', 'cem_marbella', 'incubadora_165']
ROUTES = {'agreed': 'legal', 'agreed_hourly': 'legal_hourly'}   # sharing block -> its ROI connection
TOP_N = 5
WARN_RISE = 0.01         # a single removal raising shared kWh by 1-2%: expected hourly-coefficient effect, a warning
MAX_RISE = 0.02          # above 2%: a failure


def worst_rise(subsets):
    """The largest relative rise in shared kWh when one partner is removed from a subset -> (rise, from key, to key)."""
    worst = (0.0, None, None)
    for k, v in subsets.items():
        ids = [i for i in k.split('|') if i]
        for i in ids:
            to = '|'.join(sorted(x for x in ids if x != i))
            if to in subsets and v.get('shared_kwh'):
                rise = subsets[to]['shared_kwh'] / v['shared_kwh'] - 1
                if rise > worst[0]:
                    worst = (rise, k, to)
    return worst


def views(case, bid):
    """(case name, schedule, layout, data block with 'scenarios') for every schedule and layout in a case file. The
    closed-weekends runs (<id>__closed, the website default) sit at the top level of <id>_case.json; a separate
    <id>__closed_case.json is read too if one exists."""
    default = case.get('default_schedule') or 'typical'
    for name in case.get('schedule_order') or [default]:
        entry = (case.get('schedules') or {}).get(name) or {}
        sched = case if name == default else entry
        if not sched.get('scenarios'):
            own = DATA / f"{entry.get('case')}_case.json"
            if entry.get('case') and own.exists():
                sched = json.loads(own.read_text(encoding='utf-8'))
            else:
                continue
        cname = entry.get('case') or bid
        layouts = sched.get('layouts') or {}
        order = sched.get('layout_order') or list(layouts) or ['main']
        for lay in order:
            block = layouts.get(lay) or {}
            yield cname, name, lay, (sched if not block or block.get('main') or not block.get('scenarios') else block)


def rows():
    for bid in BUILDINGS:
        case = json.loads((DATA / f'{bid}_case.json').read_text(encoding='utf-8'))
        for cname, sched, lay, block in views(case, bid):
            for scen in block.get('scenarios_order') or case.get('scenario_order') or list(block['scenarios']):
                s = block['scenarios'].get(scen)
                if s is None:
                    continue
                cand = (s.get('guests_hourly') or s.get('guests') or {}).get('found_100m')
                for route, conn in ROUTES.items():
                    a = s.get(route)
                    if a is None:
                        continue
                    missing = []
                    comm = a.get('community')
                    if comm is None:
                        missing.append('community')
                        comm = {}
                    if comm.get('candidates') is not None:
                        cand = comm['candidates']
                    ps = a.get('partner_subsets')
                    if ps is None:
                        missing.append('partner_subsets')
                    roi = (s.get('roi') or {}).get(conn) or {}
                    if 'subsets' not in roi:
                        missing.append(f'roi.{conn}.subsets')
                    n_rank = len(comm.get('ranking') or [])
                    n_sub = len((ps or {}).get('subsets') or {})
                    n_roi = len(roi.get('subsets') or {})
                    flags = []
                    if cand is not None and n_rank < min(TOP_N, cand):
                        flags.append('TOO FEW')
                    if n_sub != 2 ** n_rank or n_roi != n_sub:
                        flags.append('MISMATCH')
                    rise = worst_rise((ps or {}).get('subsets') or {})[0]
                    if rise > MAX_RISE:
                        flags.append('FAIL UP>2%')
                    elif rise > WARN_RISE:
                        flags.append('WARN UP>1%')
                    yield [bid, cname, sched, lay, scen, route, cand, n_rank, comm.get('default_n'), len(comm.get('communities') or []),
                           n_sub, n_roi, f'{rise:+.2%}', ','.join(missing) or '-', ' '.join(flags)]


def main():
    head = ['building', 'case', 'schedule', 'layout', 'scenario', 'route', 'cand', 'ranking', 'default_n', 'communities',
            'subsets', 'roi_subsets', 'max_rise', 'missing', 'flag']
    table = [head] + [[('' if v is None else str(v)) for v in r] for r in rows()]
    w = [max(len(r[i]) for r in table) for i in range(len(head))]
    for r in table:
        print(' | '.join(c.ljust(w[i]) for i, c in enumerate(r)).rstrip())
    failed = sum(1 for r in table[1:] if r[-1] and r[-1] != 'WARN UP>1%')
    warned = sum(1 for r in table[1:] if 'WARN' in r[-1])
    print(f'\n{len(table) - 1} rows, {failed} failed, {warned} warnings (1-2% rise)')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
