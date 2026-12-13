"""Offline check of the AI surrogate: 20 variants from one real building, train, predict every target.

Uses the pipeline data already on disk (no internet); writes only to pytest's tmp folder.
"""
import random

import pandas as pd
import pytest

from surrogate import make_variants as mv
from surrogate import predict as pr
from surrogate import train as tr
from surrogate.collect_runs import PIPELINE

BUILDING = "esc_pereiv"


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(PIPELINE)
    monkeypatch.setattr(mv, "WORK", tmp_path / "work")
    monkeypatch.setattr(tr, "MODELS", tmp_path / "models")
    monkeypatch.setattr(pr, "MODELS", tmp_path / "models")
    return tmp_path


def test_variants_train_predict(isolated):
    pool = mv.Pool()
    pool.buildings = [BUILDING]
    rng = random.Random(1)
    rows = [mv.build(pool, mv.draw(pool, rng, i)) for i in range(20)]
    assert len(rows) == 20
    assert all(r["base_building"] == BUILDING and r["yearly_kwh"] > 0 for r in rows)
    assert all(0 <= r["n_guests"] <= mv.MAX_GUESTS for r in rows)
    assert not any((isolated / "work").glob("v*")), "variant work folders are cleaned up"

    real = pd.read_csv(tr.OUT / "real_runs.csv")
    d = pd.concat([real[real.base_building == BUILDING], pd.DataFrame(rows)], ignore_index=True, sort=False)
    d["yearly_kwh"] = d["kwp"] * d["kwh_per_kwp"]
    d[tr.OPTION] = tr.option_label(d)
    for c in tr.NUMERIC:
        d[c] = pd.to_numeric(d[c]).fillna(0)
    tr.fit_final(d, tr.error_bands(d, tr.fit_predict(d, d)))

    r0 = rows[0]
    features = {k: r0[k] for k in tr.FEATURES}
    out = pr.estimate(features)
    assert set(out) == set(tr.TARGETS) | {tr.OPTION}
    for t in tr.TARGETS:
        assert out[t]["low"] <= out[t]["estimate"] <= out[t]["high"], t
    assert out[tr.OPTION]["estimate"] in {"A", "B"}
