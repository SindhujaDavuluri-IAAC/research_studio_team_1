import numpy as np
import pytest

from step08_compare_investment.research_fixed_comparison import account, money


def test_fixed_allocation_conserves_each_hour_and_does_not_credit_guest_export_to_host():
    gen = np.array([10., 4.])
    host = np.array([1., 8.])
    guest = np.array([2., 3.])
    used, excess = account(gen, host, guest, [0.4, 0.6])
    np.testing.assert_allclose(used.sum(axis=0) + excess.sum(axis=0), gen)
    np.testing.assert_allclose(excess[0], [3, 0])
    np.testing.assert_allclose(excess[1], [4, 0])
    result, _, _ = money(gen, host, guest, [0.4, 0.6], np.array([1, 1]), np.array([.2, .2]), np.array([.05, .05]))
    assert sum(result['monthly']['export_kwh']) == pytest.approx(3)
    assert result['guest_sales_eur'] == pytest.approx((2 + 2.4) * .2 * .9)


@pytest.mark.parametrize('beta', [[.4, .4], [.4, .6000005], [-.1, 1.1], [float('nan'), 1]])
def test_invalid_fixed_coefficients_are_rejected(beta):
    with pytest.raises(ValueError):
        account([1.], [1.], [1.], beta)
