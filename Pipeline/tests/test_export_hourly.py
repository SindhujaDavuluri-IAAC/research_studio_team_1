"""Step 09 hourly export for the Sharing-tab charts (6 Dec 2026)."""
import json
from pathlib import Path

import numpy as np
import pytest

from step09_publish_report import export_hourly, showcase

WEB = Path(export_hourly.WEB)


def exported():
    ids = [p["id"] for p in export_hourly.showcase_props()]
    files = [WEB / "hourly" / f"{i}.json" for i in ids]
    return [f for f in files if f.exists()]


@pytest.mark.parametrize("path", exported(), ids=lambda p: p.stem)
def test_each_file_has_8760_hours_and_spare_is_production_minus_demand(path):
    d = json.loads(path.read_text(encoding="utf-8"))
    prod = np.array(d["production_kwh"])
    assert d["hours"] == len(prod) == 8760
    assert d["scenarios"] and "base" in d["scenarios"]
    for s in d["scenarios"]:
        dem, sp = np.array(d["demand_kwh"][s]), np.array(d["spare_kwh"][s])
        assert len(dem) == len(sp) == 8760
        # spare is worked out before rounding to 0.1 kWh: allow the rounding of three values
        assert np.abs(sp - np.maximum(prod - dem, 0)).max() <= 0.1 + 1e-9
        assert (sp >= 0).all()
        assert abs(sp.sum() - d["totals"][s]["spare_kwh"]) <= 0.05 * 8760
    for day in d["days"].values():
        assert len(day["production_kwh"]) == 24
        assert all(len(v) == 24 for v in day["demand_kwh"].values())


def test_spare_is_never_negative():
    assert export_hourly.spare([5, 1, 0], [2, 3, 0]).tolist() == [3, 0, 0]


def test_a_missing_run_is_not_run_yet_not_invented(tmp_path):
    data, reason = export_hourly.build({"id": "no_such_building"}, tmp_path)
    assert data is None and "no step 04 host table" in reason


def test_representative_days_are_in_their_month_and_weekday():
    assert export_hourly.day_of(2025, 5, 2).isoformat() == "2025-05-21"      # Wednesday, 3rd full week of May
    assert export_hourly.day_of(2025, 5, 6).isoformat() == "2025-05-25"      # its Sunday
    assert export_hourly.day_of(2025, 8, 2).isoformat() == "2025-08-20"


def test_cep9_is_labelled_the_actual_case_study():
    b = showcase.mark([{"id": "cep9"}, {"id": "p180"}, {"id": "sa65"}], {"cep9", "p180"}, {"cep9"})
    assert [x["example_label"] for x in b] == ["Actual case study", "Worked example",
                                               "Screening only, not a worked example"]
