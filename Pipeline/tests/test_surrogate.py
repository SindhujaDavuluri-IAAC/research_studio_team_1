"""Offline checks of the AI surrogate.

- 20 variants from one real building, train (with the three sharing inputs), predict every target
- the three sharing inputs of surrogate/features.py
- the schema of UI/data/ai_estimates.json (the beta page's data)

Uses the pipeline data already on disk (no internet); writes only to pytest's tmp folder.
"""
import json
import math
import random

import numpy as np
import pandas as pd
import pytest

from surrogate import features as F
from surrogate import make_variants as mv
from surrogate import predict as pr
from surrogate import train as tr
from surrogate.collect_runs import PIPELINE

BUILDING = "esc_pereiv"
UI_JSON = PIPELINE.parent / "UI" / "data" / "ai_estimates.json"


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(PIPELINE)
    monkeypatch.setattr(mv, "WORK", tmp_path / "work")
    monkeypatch.setattr(tr, "MODELS", tmp_path / "models")
    monkeypatch.setattr(pr, "MODELS", tmp_path / "models")
    monkeypatch.setattr(tr, "FEATURES", tr.FEATURES)      # set_features below changes it: restored afterwards
    return tmp_path


@pytest.fixture(scope="module")
def pool():
    import os
    old = os.getcwd()
    os.chdir(PIPELINE)
    try:
        yield mv.Pool()
    finally:
        os.chdir(old)


def test_variants_train_predict(isolated, pool):
    pool.buildings = [BUILDING]
    rng = random.Random(1)
    rows = [mv.build(pool, mv.draw(pool, rng, i)) for i in range(20)]
    assert len(rows) == 20
    assert all(r["base_building"] == BUILDING and r["yearly_kwh"] > 0 for r in rows)
    assert all(0 <= r["n_guests"] <= mv.MAX_GUESTS for r in rows)
    assert all(len(r["guest_ids"].split("|") if r["guest_ids"] else []) == r["n_guests"] for r in rows)
    assert not any((isolated / "work").glob("v*")), "variant work folders are cleaned up"
    for r in rows:
        r.update(F.variant_features(pool, r, r["guest_ids"].split("|") if r["guest_ids"] else []))

    real = pd.read_csv(tr.OUT / "real_runs.csv")
    d = pd.concat([real[real.base_building == BUILDING], pd.DataFrame(rows)], ignore_index=True, sort=False)
    d["yearly_kwh"] = d["kwp"] * d["kwh_per_kwp"]
    d[tr.OPTION] = tr.option_label(d)
    for c in tr.NUMERIC:
        d[c] = pd.to_numeric(d[c]).fillna(0)
    tr.set_features(True)
    tr.fit_final(d, tr.error_bands(d, tr.fit_predict(d, d)))

    r0 = rows[0]
    out = pr.estimate({k: r0[k] for k in tr.FEATURES})
    assert set(out) == set(tr.TARGETS) | {tr.OPTION}
    for t in tr.TARGETS:
        assert out[t]["low"] <= out[t]["estimate"] <= out[t]["high"], t
    assert out[tr.OPTION]["estimate"] in {"A", "B"}


# ---- the three sharing inputs ----

def test_guest_daytime_share():
    share = F.daytime_share_by_kind()
    assert 0 < share["home"] < share["office"] < 1          # offices use more of their day 10:00-17:00 than homes
    assert math.isnan(F.guest_daytime_share([]))
    assert F.guest_daytime_share([("office", 500.0)]) == pytest.approx(share["office"])
    mixed = F.guest_daytime_share([("office", 300.0), ("home", 100.0)])
    assert mixed == pytest.approx(0.75 * share["office"] + 0.25 * share["home"])
    assert F.guest_daytime_share([("unknown_use", 1.0)]) == pytest.approx(share["home"])   # unknown = home shape


def test_pv_offday_and_estimated_surplus(pool):
    shape = F.pv_shape_of(pool.roi_inputs(pool.base_runs[0]["run"])["host_dir"])
    assert shape.sum() == pytest.approx(1.0)
    none = F.pv_features(shape, 100_000, "office", "closed", 0.0)
    assert none["est_surplus_kwh"] == pytest.approx(100_000, abs=1) and none["est_surplus_share"] == pytest.approx(1.0)
    huge = F.pv_features(shape, 100_000, "office", "closed", 1e9)
    assert huge["est_surplus_kwh"] == 0
    # weekends are 2/7 of the days, plus the public holidays: between 28% and 40% of the PV
    assert 0.28 < none["pv_offday_share"] < 0.40
    # an office open at weekends uses more of the weekend PV than one that is closed
    open_ = F.pv_features(shape, 100_000, "office", "open", 80_000)["est_surplus_kwh"]
    closed = F.pv_features(shape, 100_000, "office", "closed", 80_000)["est_surplus_kwh"]
    assert open_ < closed


def test_host_shapes_sum_to_one():
    for kind in ("office", "school", "sports"):
        for weekend in ("open", "closed"):
            assert F.host_shape(kind, weekend).sum() == pytest.approx(1.0)


def test_features_on_disk_follow_the_pipeline():
    real = pd.read_csv(tr.OUT / "real_runs.csv")
    for c in F.NEW_COLUMNS:
        assert c in real, c
    # the estimated surplus (step 05 kind shape) tracks the pipeline's surplus (the real hourly host table)
    assert np.corrcoef(real.est_surplus_kwh, real.surplus_kwh)[0, 1] > 0.99
    assert real.guest_daytime_share.isna().eq(real.n_guests.eq(0)).all()     # no guests <-> no share
    assert F.median_pv_shape().sum() == pytest.approx(1.0)


# ---- UI/data/ai_estimates.json ----

RANGE_KEYS = ("kwp", "yearly_kwh", "self_use_share", "surplus_kwh", "shared_kwh", "npv_a_eur", "payback_years")


@pytest.mark.skipif(not UI_JSON.exists(), reason="UI/data/ai_estimates.json not written yet")
def test_ai_estimates_schema():
    d = json.loads(UI_JSON.read_text(encoding="utf-8"))
    assert d["model_version"] and d["buildings"]
    assert d["trained_on"]["real_runs"] == 702 and d["trained_on"]["variants"] > 0
    assert {"rows", "note"} <= set(d["accuracy"])
    studied = {p[:14] for s in json.loads((PIPELINE / "data" / "run_all" / "status.json").read_text(encoding="utf-8")).values()
               for p in s["plots"]}
    ids = [b["id"] for b in d["buildings"]]
    assert len(ids) == len(set(ids)) and not set(ids) & studied
    box = d["box"]
    for b in d["buildings"]:
        assert len(b["id"]) == 14 and b["name"]
        assert box["lat"][0] - 0.002 <= b["lat"] <= box["lat"][1] + 0.002
        assert box["lon"][0] - 0.002 <= b["lon"] <= box["lon"][1] + 0.002
        assert b["kind"] in {"office", "school", "sports"}
        assert b["footprint_m2"] >= 400
        assert b["recommended"] in {"A", "B"}
        assert b["model_version"] == d["model_version"]
        assert b["guests"] == "estimated" or (isinstance(b["guests"], int) and b["guests"] >= 0)
        for k in RANGE_KEYS + (("npv_b_eur",) if b["npv_b_eur"] else ()):
            r = b[k]
            assert r["low"] <= r["estimate"] <= r["high"], (b["id"], k)
        for k in ("npv_a_eur", "npv_b_eur", "yearly_kwh", "surplus_kwh", "shared_kwh"):
            if b[k]:
                assert all(v % 100 == 0 for v in (b[k]["estimate"], b[k]["low"], b[k]["high"])), (b["id"], k)
        assert 0 <= b["self_use_share"]["estimate"] <= 1
        if b["guests"] == "estimated":          # median guests of the real searches (more than 0)
            assert b["npv_b_eur"] is not None and b["kind"] == "office"
        else:
            assert (b["npv_b_eur"] is None) == (b["guests"] == 0)
        if b["guests"] == 0:
            assert b["recommended"] == "A"
    c = d["counts"]
    assert c["guests_searched"] + c["guests_estimated"] == len(d["buildings"])
