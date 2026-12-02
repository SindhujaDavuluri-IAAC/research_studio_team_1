import numpy as np
import pytest

from step08_compare_investment import costs
from step08_compare_investment.research_case_finance import compare
from step08_compare_investment import research_fixed_comparison as previous, roi


def inputs():
    n = 8760
    return {'gen': np.ones(n), 'demands': np.vstack([np.ones(n), np.zeros(n)]),
            'beta': [.5, .5], 'months': np.ones(n, dtype=int), 'pvpc': np.full(n, .2),
            'spot': np.full(n, .05), 'kwp': 10., 'costs': costs.values(costs.load_costs()),
            'guest_member_counts': [1], 'discount': .1}


def test_common_accounting_never_credits_guest_excess_to_host():
    result = compare(**inputs())
    host = result['options']['host_only']['energy']
    sharing = result['options']['fixed_share']['energy']
    assert host['host_used_kwh'] == 8760
    assert sharing['host_used_kwh'] == 4380
    assert sharing['guest_excess_kwh'] == 4380
    assert sharing['host_excess_kwh'] == 0
    assert result['options']['fixed_share']['finance']['year1']['grid_income_eur'] == 0
    assert result['energy_sharing_eligible'] is False


def test_missing_full_year_or_invalid_shares_are_rejected():
    params = inputs(); params['beta'] = [.6, .6]
    with pytest.raises(ValueError):
        compare(**params)
    params = inputs(); params['gen'] = params['gen'][:-1]
    with pytest.raises(ValueError, match='full aligned year'):
        compare(**params)


def test_host_only_has_no_guest_connection_cost():
    params = inputs(); params['demands'] = params['demands'][:1]; params['beta'] = [1.]; params['guest_member_counts'] = []
    result = compare(**params)
    assert 'fixed_share' not in result['options']
    assert result['options']['host_only']['finance']['capex_parts']['option_eur'] == 0


def test_generic_fixed_share_finance_agrees_with_existing_two_participant_accounting():
    p = inputs(); p['demands'][1, :] = .25
    result = compare(**p)['options']['fixed_share']['finance']
    money, _, _ = previous.money(p['gen'], p['demands'][0], p['demands'][1], p['beta'],
                                 p['months'], p['pvpc'], p['spot'], discount=p['discount'])
    connection = roi.connection_terms('legal', [{'id': 'guest', 'count': 1}], p['costs'], 0.)
    expected = roi.build_option('fixed_share', money, p['kwp'], p['costs'], connection['capex_eur'], connection['yearly_eur'])
    assert result['npv_eur'] == pytest.approx(expected['npv_eur'])
