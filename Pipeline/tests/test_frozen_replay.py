import pytest
import numpy as np

from step07_share_energy.frozen_replay import replay
from step07_share_energy.research_a160_frozen_replay import select_group


def run(test_demand=None, plan_times=None, test_times=None):
    return replay(['office', 'school', 'homes'],
                  plan_times or ['2025-01-01T10:00:00Z', '2025-01-01T11:00:00Z'],
                  [10, 10], [[10, 10], [10, 0], [0, 10]],
                  test_times or ['2025-01-02T10:00:00Z', '2025-01-02T11:00:00Z'],
                  [10, 10], test_demand or [[10, 10], [0, 0], [10, 10]])


def test_frozen_plan_is_used_for_separate_period_with_multiple_participants():
    result = run()
    assert result['frozen_coefficients'] == pytest.approx({'office': .5, 'school': .25, 'homes': .25})
    assert result['host_only']['used_kwh'] == 20
    assert result['fixed_share']['used_kwh'] == 15
    assert result['fixed_share']['excess_kwh'] == 5
    assert result['change_in_used_kwh'] == -5
    assert result['fixed_share']['participants']['school']['excess_kwh'] == 5


def test_changing_evaluation_demand_does_not_change_frozen_plan():
    assert run()['frozen_coefficients'] == run([[0, 0], [10, 10], [0, 0]])['frozen_coefficients']


@pytest.mark.parametrize('bad', [
    ['2025-01-01T11:00:00Z', '2025-01-01T12:00:00Z'],
    ['2025-01-02T10:00:00', '2025-01-02T11:00:00'],
    ['2025-01-02T10:00:00Z', '2025-01-02T12:00:00Z'],
    ['2025-01-02T10:00:00+01:00', '2025-01-02T11:00:00+01:00'],
])
def test_rejects_overlapping_or_invalid_evaluation_time(bad):
    with pytest.raises(ValueError):
        run(test_times=bad)


def test_rejects_negative_demand():
    with pytest.raises(ValueError):
        run([[-1, 0], [0, 0], [0, 0]])


def test_group_screen_can_choose_host_only_and_compares_every_group():
    selected, count = select_group(np.array([10., 10.]), np.array([[10., 10.], [0., 0.], [0., 0.]]))
    assert selected == (0,)
    assert count == 4
