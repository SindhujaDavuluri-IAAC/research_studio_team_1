import numpy as np
import pytest

from step06_prices_and_battery import battery_types
from step08_compare_investment.research_fixed_battery import battery_flows


def test_fixed_share_battery_keeps_guest_share_and_conserves_energy():
    gen = np.array([0., 8., 0., 0.])
    host = np.ones(4)
    guest = np.ones(4)
    price = np.array([.15, .10, .25, .20])
    spot = np.full(4, .04)
    battery = {**battery_types.get('lfp'), 'kwh': 2.}
    flows = battery_flows(gen, host, guest, [.4, .6], price, spot, battery)
    np.testing.assert_allclose(flows['guest_used'] + flows['guest_export'], .6 * gen)
    assert (flows['host_used'] <= host + 1e-6).all()
    total = (flows['host_used'].sum() + flows['guest_used'].sum() + flows['host_export'].sum()
             + flows['guest_export'].sum() + flows['curtail'].sum() + flows['losses'] + flows['soc_end'])
    assert total == pytest.approx(gen.sum(), abs=1e-6)


def test_fixed_share_battery_rejects_invalid_coefficients():
    with pytest.raises(ValueError):
        battery_flows(np.ones(3), np.ones(3), np.ones(3), [.5, .6], np.ones(3), np.ones(3),
                      {**battery_types.get('lfp'), 'kwh': 2.})
