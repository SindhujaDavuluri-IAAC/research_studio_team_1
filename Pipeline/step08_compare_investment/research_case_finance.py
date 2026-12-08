"""Site-independent, fixed-allocation financial accounting for research cases.

Callers must supply one full aligned year and already-frozen coefficients.
Prices, participant counts, PV size and costs are explicit assumptions; no
eligibility, agreement or billing method is established by this calculation.
Battery dispatch is deliberately excluded from this accounting boundary.
"""
import numpy as np

from step08_compare_investment import roi


def compare(gen, demands, beta, months, pvpc, spot, kwp, costs, guest_member_counts, discount):
    gen, demands, beta = np.asarray(gen, float), np.asarray(demands, float), np.asarray(beta, float)
    months, pvpc, spot = np.asarray(months), np.asarray(pvpc, float), np.asarray(spot, float)
    if gen.ndim != 1 or len(gen) not in (8760, 8784) or demands.ndim != 2 or demands.shape[1] != len(gen):
        raise ValueError('A full aligned year of generation and participant demand is required')
    n = demands.shape[0]
    if n < 1 or beta.shape != (n,) or len(guest_member_counts) != n - 1:
        raise ValueError('Coefficients and guest member counts must match participants')
    if any(not isinstance(x, int) or isinstance(x, bool) or x < 1 for x in guest_member_counts):
        raise ValueError('Each guest needs a positive integer member count')
    if any(x.shape != gen.shape for x in (months, pvpc, spot)):
        raise ValueError('Months and prices must align with generation')
    if not all(np.isfinite(v).all() for v in (gen, demands, beta, pvpc, spot)) or (gen < 0).any() or (demands < 0).any() or (beta < 0).any() or not np.isclose(beta.sum(), 1, atol=1e-9, rtol=0):
        raise ValueError('Energy and coefficients must be finite and nonnegative; shares must sum to one')
    if not np.isin(months, np.arange(1, 13)).all() or not np.isfinite(kwp) or kwp <= 0 or not np.isfinite(discount) or not 0 <= discount <= 1:
        raise ValueError('Month, PV capacity or guest discount is invalid')

    def option(shares, name, extra_capex=0., extra_yearly=0.):
        assigned = shares[:, None] * gen
        used = np.minimum(assigned, demands)
        excess = assigned - used
        if not np.allclose((used + excess).sum(axis=0), gen, atol=1e-6, rtol=0):
            raise AssertionError('Hourly solar not conserved')
        host_used = used[0]
        money = {'battery_kwh': 0., 'cycles_per_year': 0.,
                 'host_saving_eur': float((host_used * pvpc).sum()),
                 'guest_sales_eur': float((used[1:].sum(axis=0) * pvpc * (1 - discount)).sum()),
                 'monthly': roi._monthly_from_hours(months, excess[0], spot, demands[0] - host_used, pvpc)}
        financial = roi.build_option(name, money, kwp, costs, extra_capex, extra_yearly)
        return {'energy': {'generation_kwh': float(gen.sum()), 'host_used_kwh': float(host_used.sum()),
                           'guest_used_kwh': float(used[1:].sum()), 'host_excess_kwh': float(excess[0].sum()),
                           'guest_excess_kwh': float(excess[1:].sum())},
                'finance': financial}

    host = np.zeros(n); host[0] = 1.
    result = {'no_investment_npv_eur': 0., 'host_only': option(host, 'host_only')}
    if n > 1:
        guests = [{'id': str(i), 'count': count} for i, count in enumerate(guest_member_counts)]
        connection = roi.connection_terms('legal', guests, costs, 0.)
        result['fixed_share'] = option(beta, 'fixed_share', connection['capex_eur'], connection['yearly_eur'])
        result['fixed_share']['connection_assumptions'] = connection
    return {'research_only': True, 'not_a_recommendation': True, 'energy_sharing_eligible': False,
            'assumptions': ['Full-year inputs and frozen coefficients supplied by caller.',
                            'Fixed shares applied to all generation; host is participant zero.',
                            'Guest excess is not credited to the host.',
                            'Legal-route connection costs and PVPC tariff are assumptions requiring site review.',
                            'No battery; no independent legal, tariff or site validation.'],
            'options': result}
