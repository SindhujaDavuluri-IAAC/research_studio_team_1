"""GoiEner column check (8 Dec 2026): the loader reads timestamp/kWh and the metadata columns it needs, and stops
with the real column names when a file differs."""
import pytest

from step05_forecast_demand import barcelona_pseudo_demand as b


def test_real_series_file_reads(tmp_path):
    f = tmp_path / "abc.csv"
    f.write_text("timestamp,kWh,imputed\n2021-05-31 00:00:00,0.869,0\n2021-05-31 01:00:00,0.157,0\n")
    s = b.read_local_series(f)
    assert list(s.values) == [0.869, 0.157]


def test_renamed_columns_stop_with_the_real_names(tmp_path):
    f = tmp_path / "abc.csv"
    f.write_text("time,value\n2021-05-31 00:00:00,0.869\n")
    with pytest.raises(SystemExit, match=r"The file has \['time', 'value'\]"):
        b.read_local_series(f)


def test_metadata_columns():
    real = ["user", "start_date", "contracted_tariff", "self_consumption_type", "p1", "p2", "province",
            "municipality", "zip_code", "cnae"]
    b.check_columns(real, b.GOIENER_METADATA_COLUMNS, "metadata.csv")
    with pytest.raises(SystemExit, match="cnae"):
        b.check_columns([c for c in real if c != "cnae"], b.GOIENER_METADATA_COLUMNS, "metadata.csv")
