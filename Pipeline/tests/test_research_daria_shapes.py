import numpy as np
import pandas as pd
import pytest

from step05_forecast_demand import demand_dataset
from step05_forecast_demand.barcelona_pseudo_demand import nominal_to_utc
from step05_forecast_demand.research_daria_shapes import convert, read_shapes


def input_series(year=2025):
    start = pd.Timestamp(f'{year}-01-01', tz='Europe/Madrid').tz_convert('UTC')
    end = pd.Timestamp(f'{year + 1}-01-01', tz='Europe/Madrid').tz_convert('UTC')
    times = pd.date_range(start, end, inclusive='left', freq='h').tz_localize(None).to_numpy(dtype='datetime64[m]')
    return demand_dataset.Series('office', 'base', 'utc', times, np.ones(len(times)),
                                 origin='SYNTHETIC_TEST', typology='office', sharing_eligible=False, hypothetical=True)


def test_dst_preserves_daily_totals_and_redistributes_local_clock_hours():
    shapes = {('office', day, month): np.full(24, 1 / 24) for day in ('weekday', 'saturday', 'sunday') for month in range(1, 13)}
    utc, values, _, fallbacks = convert(input_series(), shapes, {pd.Timestamp('2025-04-21').date()})
    as_local = pd.Series(values, index=utc.tz_convert('Europe/Madrid'))
    # Input is one kWh per actual hour, so the two transition days contain 23 and 25 kWh.
    assert as_local.loc['2025-03-30'].sum() == pytest.approx(23)
    assert as_local.loc['2025-03-30'].iloc[2] == pytest.approx(2 * 23 / 24)
    assert as_local.loc['2025-10-26'].sum() == pytest.approx(25)
    assert as_local.loc['2025-10-26'].iloc[2] == pytest.approx(25 / 48)
    assert as_local.loc['2025-10-26'].iloc[3] == pytest.approx(25 / 48)
    assert fallbacks == 1
    assert values.sum() == pytest.approx(8760)


def test_leap_year_clock_is_8784_hours_and_conserves_energy():
    times, values = nominal_to_utc(np.ones(8784), 2024)
    assert len(times) == 8784 and values.sum() == pytest.approx(8784)


def test_duplicate_shape_hour_is_rejected(tmp_path):
    path = tmp_path / 'shapes.csv'
    path.write_text('type,sector,day_type,month,hour,share\noffice,services,weekday,1,0,1\noffice,services,weekday,1,0,1\n', encoding='utf-8')
    with pytest.raises(ValueError, match='unique'):
        read_shapes(path)
