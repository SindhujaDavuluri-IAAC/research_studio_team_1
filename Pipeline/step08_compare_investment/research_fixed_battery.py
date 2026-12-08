"""Research-only battery sensitivity under a frozen two-participant allocation.

The host-owned battery may charge only from the host's fixed solar share and may
discharge only to the host. This is a hypothetical physical/accounting scenario,
not confirmation that this arrangement is legally or contractually permitted.
"""
import argparse
import json

import numpy as np
import pandas as pd

from step04_read_host_demand.host_table import read_host_table
from step05_forecast_demand import demand_dataset
from step06_prices_and_battery import battery_types, dispatch
from step08_compare_investment import costs, roi
from step08_compare_investment import research_fixed_comparison as fixed


def battery_flows(gen, host, guest, beta, pvpc, spot, battery):
    gen, host, guest, beta = [np.asarray(value, dtype=float) for value in (gen, host, guest, beta)]
    # Validate exactly the same fixed-coefficient bounds and energy grid.
    fixed.account(gen, host, guest, beta)
    host_allocation, guest_allocation = beta[0] * gen, beta[1] * gen
    guest_used = np.minimum(guest_allocation, guest)
    guest_export = guest_allocation - guest_used
    flows = dispatch.simulate_year(host_allocation, host[None, :], pvpc, spot, battery)
    direct, discharge = flows['pv_to'][0], flows['bat_to'][0]
    if not np.allclose(host_allocation, direct + flows['charge'] + flows['export'] + flows['curtail'], atol=1e-6, rtol=0):
        raise AssertionError('Host solar allocation not conserved for every hour')
    eta = np.sqrt(battery['round_trip']) if battery['kwh'] > 0 else 1.0
    prior = np.concatenate(([0.0], flows['soc'][:-1]))
    if not np.allclose(flows['soc'] - prior, eta * flows['charge'] - discharge / eta, atol=1e-6, rtol=0):
        raise AssertionError('Battery state of charge not conserved for every hour')
    host_use = direct + discharge
    if (host_use - host > 1e-6).any() or (guest_used - guest > 1e-6).any():
        raise AssertionError('Solar use exceeds demand')
    losses = float(flows['charge'].sum() - discharge.sum() - flows['soc'][-1])
    if losses < -1e-6:
        raise AssertionError('Battery loss cannot be negative')
    return {'host_used': host_use, 'guest_used': guest_used, 'host_export': flows['export'],
            'guest_export': guest_export, 'curtail': flows['curtail'], 'soc_end': float(flows['soc'][-1]),
            'losses': max(losses, 0.0), 'discharged': float(discharge.sum()), 'charge': flows['charge'],
            'solar_direct': direct, 'battery_discharge': discharge}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demand-scenario', choices=('low', 'base', 'high'), default='base')
    parser.add_argument('--price-year', type=int, choices=(2023, 2024, 2025), default=2025)
    parser.add_argument('--battery-kwh', type=float, default=10.)
    args = parser.parse_args()
    if not np.isfinite(args.battery_kwh) or args.battery_kwh <= 0 or args.battery_kwh > 1000:
        raise ValueError('Battery capacity must be positive, finite and no more than 1000 kWh for this sensitivity')
    plan_path = fixed.OUT / 'frozen_plan.json'
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    prior = json.loads((fixed.OUT / 'provenance.json').read_text(encoding='utf-8'))
    if fixed.sha(plan_path) != prior['inputs_sha256']['frozen_plan'] or plan['participants'] != ['A160', fixed.GUEST]:
        raise ValueError('The frozen plan changed; regenerate and review the fixed-share experiment')
    if any(fixed.sha(path) != prior['inputs_sha256'][name] for name, path in
           (('profiles', fixed.PROFILES), ('prices', fixed.PRICES), ('costs', costs.COSTS_CSV))):
        raise ValueError('Fixed comparison inputs changed since its frozen plan was recorded')
    host = read_host_table(fixed.ROOT / args.demand_scenario / 'host')
    guest, _ = demand_dataset.demand(demand_dataset.load(fixed.PROFILES), fixed.GUEST, args.demand_scenario,
                                      host['times'], allow_ineligible=True)
    if guest is None:
        raise ValueError('Hotel research profile is missing')
    gen, demand = host['generation_kwh'], host['host_demand_kwh']
    pvpc, spot = fixed.price_profiles(host['times'])[args.price_year]
    months = pd.to_datetime(host['times'], utc=True).tz_convert('Europe/Madrid').month.to_numpy()
    battery = {**battery_types.get('lfp'), 'kwh': args.battery_kwh}
    all_costs = costs.load_costs(); c = costs.values(all_costs)
    connection = roi.connection_terms('legal', [{'id': fixed.GUEST, 'count': 1}], c, 0.)
    results = []
    for mode, beta in (('host_only', [1., 0.]), ('fixed_share', plan['beta'])):
        flows = battery_flows(gen, demand, guest, beta, pvpc, spot, battery)
        cycles = flows['discharged'] / (battery['kwh'] * battery['usable_share'])
        money = {'battery_kwh': args.battery_kwh, 'cycles_per_year': cycles,
                 'host_saving_eur': float((flows['host_used'] * pvpc).sum()),
                 'guest_sales_eur': float((.9 * flows['guest_used'] * pvpc).sum()),
                 'monthly': roi._monthly_from_hours(months, flows['host_export'], spot,
                                                   demand - flows['host_used'], pvpc)}
        battery_cost = roi.battery_terms(args.battery_kwh, cycles, c['battery_installed_eur_per_kwh'], c, 'lfp')
        extra_capex = battery_cost['capex_eur'] + (connection['capex_eur'] if mode == 'fixed_share' else 0)
        extra_yearly = battery_cost['yearly_eur'] + (connection['yearly_eur'] if mode == 'fixed_share' else 0)
        option = roi.build_option(mode, money, 200.88, c, extra_capex, extra_yearly, battery_cost['replacements'])
        results.append({'allocation': mode, 'coefficients': beta,
                        'generation_kwh': float(gen.sum()), 'host_used_kwh': float(flows['host_used'].sum()),
                        'guest_used_kwh': float(flows['guest_used'].sum()), 'host_export_kwh': float(flows['host_export'].sum()),
                        'guest_export_kwh': float(flows['guest_export'].sum()), 'curtailed_kwh': float(flows['curtail'].sum()),
                        'battery_losses_kwh': flows['losses'], 'battery_end_soc_kwh': flows['soc_end'],
                        'battery_cycles_per_year': cycles, 'npv_eur': option['npv_eur'], 'capex_eur': option['capex_eur'],
                        'financial_inputs': money})
    out = fixed.ROOT / 'battery_sensitivity'; out.mkdir(parents=True, exist_ok=True)
    file = out / f'{args.demand_scenario}_{args.price_year}_{args.battery_kwh:g}kwh.json'
    result = {'research_only': True, 'hypothetical': True, 'energy_sharing_eligible': False, 'not_a_recommendation': True,
              'demand_scenario': args.demand_scenario, 'price_profile': args.price_year, 'battery_type': 'lfp',
              'battery_capacity_kwh': args.battery_kwh, 'frozen_plan_sha256': fixed.sha(plan_path),
              'profile_sha256': fixed.sha(fixed.PROFILES), 'price_sha256': fixed.sha(fixed.PRICES),
              'costs_sha256': fixed.sha(costs.COSTS_CSV), 'results': results,
              'limitations': ['Synthetic demand and hypothetical 2023 solar replayed to 2025; not independent validation.',
                              'Only the host share may charge a host-owned battery and discharge to the host; legal eligibility is unverified.',
                              'The controller uses perfect future price knowledge, not a validated operational forecast.',
                              'Price, tariff, battery sizing, cash flows, grid treatment and owner/guest agreements are assumptions.',
                              'One battery size only; no optimization, real control or recommendation.']}
    file.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(f'Completed research-only {args.battery_kwh:g} kWh sensitivity: {file}')


if __name__ == '__main__':
    main()
