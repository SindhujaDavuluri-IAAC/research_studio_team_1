"""AI estimates for every large non-residential roof in Barcelona, with no network at all.

    py -m surrogate.bcn hosts        # pick the hosts from the city-wide Catastro bulk index, tag district / barri
    py -m surrogate.bcn estimate     # predict --find-guests --catastro-data local --host-area auto for each host
    py -m surrogate.bcn write        # -> UI/data/ai_estimates_bcn.json

Building data: the whole-municipality INSPIRE ATOM index (catastro_atom index --city). The host's floor area by use
comes from its cached Consulta_DNPRC reply when there is one (the Poblenou roofs, studied buildings), otherwise from
the bulk files (local_catastro.host_bulk). Every network connection is blocked while estimating: a code path that
tries one stops the whole run at once (LiveRequestBlocked), it is not skipped quietly.
Results go to data/surrogate/_bcn_estimates.jsonl one line per host as soon as it is done, so a stopped run resumes
where it was (hosts already there are skipped).
"""
from __future__ import annotations

import argparse
import contextlib
import json
import socket
import subprocess
import time
import traceback

from surrogate import catastro_cache, districts, local_catastro
from surrogate.catastro_atom import CITY_INDEX
from surrogate.collect_runs import DATA, PIPELINE, _load
from surrogate import addresses
from surrogate.poblenou import CHECK_SIZE_M2, KEEP_USES, _atom_date, _r, _rng, studied_plots, to_wgs

OUT = DATA / "surrogate"
HOSTS = OUT / "bcn_hosts.json"
ESTIMATES = OUT / "_bcn_estimates.jsonl"
UI_JSON = PIPELINE.parent / "UI" / "data" / "ai_estimates_bcn.json"
POBLENOU_JSON = PIPELINE.parent / "UI" / "data" / "ai_estimates.json"
BULK_UI = PIPELINE.parent / "UI" / "data" / "ai_bulk_check.json"
MIN_FOOTPRINT_M2 = 400.0      # ASSUMPTION: a "large" roof (as in Poblenou)
TRAINED_DISTRICT = "Sant Martí"     # every studied building is in Sant Martí: other districts are extrapolated
MAX_JSON_MB = 8.0
PROGRESS_EVERY = 200


class LiveRequestBlocked(BaseException):
    """A code path tried to reach the network during the offline city run. BaseException, so step 07's
    `except Exception` around each plot cannot swallow it."""


@contextlib.contextmanager
def no_network():
    """Block every socket connection and every Catastro cache miss for a `with` block."""
    def refuse(*a, **k):
        raise LiveRequestBlocked(f"network connection attempted: {a[1:] if len(a) > 1 else a}")

    saved = socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo
    socket.socket.connect = socket.socket.connect_ex = refuse
    socket.create_connection = socket.getaddrinfo = refuse
    catastro_cache.install()
    offline_before, catastro_cache.OFFLINE = catastro_cache.OFFLINE, True
    try:
        yield
    finally:
        socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo = saved
        catastro_cache.OFFLINE = offline_before


@contextlib.contextmanager
def memory_neighbour_cache():
    """Step 07 reads and rewrites its whole Catastro answers JSON for every search; for thousands of hosts one dict in
    memory is used instead (filled from the local index, never written)."""
    from step05_forecast_demand import baseline_profiles as dm
    shared: dict = {}
    saved = dm.load_cache, dm.save_cache
    dm.load_cache, dm.save_cache = (lambda path: shared), (lambda cache, path: None)
    try:
        yield shared
    finally:
        dm.load_cache, dm.save_cache = saved


def use_city_index():
    local_catastro.INDEX = CITY_INDEX
    local_catastro.index.cache_clear()
    return local_catastro.index()


def hosts() -> dict:
    """Plots with >= 400 m2 of footprint whose main building (largest footprint) is not residential or agricultural,
    the studied buildings left out. Largest footprint first."""
    from shapely.ops import unary_union
    t0 = time.time()
    d = use_city_index()
    if not districts.available():
        try:
            districts.download()
        except Exception as e:  # noqa: BLE001 - no tagging, logged
            print(f"district / barri boundaries not available ({type(e).__name__}: {e}): no tagging")
    tagging = districts.available()
    studied = studied_plots()
    counts = {"plots_with_buildings": len(d["buildings"]), "footprint_400": 0, "residential_or_agri": 0,
              "no_use": 0, "studied": 0, "kept": 0}
    out = []
    for ref, bs in d["buildings"].items():
        fp = sum(b["footprint"].area for b in bs)
        if fp < MIN_FOOTPRINT_M2:
            continue
        counts["footprint_400"] += 1
        main = max(bs, key=lambda b: b["footprint"].area)
        use = main["current_use"]
        if use in local_catastro.SKIP_USES:
            counts["residential_or_agri"] += 1
            continue
        if not use:
            counts["no_use"] += 1
            continue
        if ref in studied:
            counts["studied"] += 1
            continue
        kind, estimated = local_catastro.kind_of_use(use)
        c = unary_union([b["footprint"] for b in bs]).centroid
        lon, lat = to_wgs(c.x, c.y)
        dist, barri = districts.tag(c.x, c.y) if tagging else (None, None)
        out.append({"refcat": ref, "lat": round(lat, 6), "lon": round(lon, 6), "footprint_m2": round(fp, 1),
                    "current_use": use, "use_label": KEEP_USES.get(use, use), "kind": kind,
                    "kind_estimated": estimated, "district": dist, "barri": barri})
    out.sort(key=lambda h: -h["footprint_m2"])
    counts["kept"] = len(out)
    counts["by_use"] = {u: sum(h["current_use"] == u for h in out) for u in KEEP_USES}
    counts["untagged"] = sum(h["district"] is None for h in out)
    res = {"min_footprint_m2": MIN_FOOTPRINT_M2, "counts": counts, "seconds": round(time.time() - t0, 1),
           "district_source": json.loads(districts.SOURCE.read_text(encoding="utf-8")) if districts.SOURCE.exists() else None,
           "hosts": out}
    HOSTS.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(counts, ensure_ascii=False), f"({res['seconds']} s) -> {HOSTS}")
    return res


def _done() -> dict:
    done = {}
    if ESTIMATES.exists():
        for line in ESTIMATES.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["ok"] or r["refcat"] not in done:
                done[r["refcat"]] = r
    return done


def estimate(limit: int | None = None) -> dict:
    """predict(find=True, catastro="local", host_area="auto") for each host not yet done, offline."""
    import os
    from surrogate import predict as pr
    os.chdir(PIPELINE)
    hs = json.loads(HOSTS.read_text(encoding="utf-8"))["hosts"][:limit]
    use_city_index()
    done = _done()
    todo = [h for h in hs if not done.get(h["refcat"], {}).get("ok")]
    print(f"{len(hs)} hosts, {len(hs) - len(todo)} already done, {len(todo)} to do", flush=True)
    t_all, n = time.time(), 0
    with no_network(), memory_neighbour_cache(), open(ESTIMATES, "a", encoding="utf-8") as f:
        for h in todo:
            t0 = time.time()
            missed = catastro_cache.stats.get("missed", 0)
            try:
                res = pr.predict(h["refcat"], find=True, save=False, catastro="local", host_area="auto")
                if catastro_cache.stats.get("missed", 0) > missed:
                    # step 07 swallows a failing plot: a Catastro call not in the cache means a live request was tried
                    raise LiveRequestBlocked(f"{h['refcat']}: a Catastro reply was asked for that is not on disk")
                rec = {"refcat": h["refcat"], "ok": True, "host": h, "result": res}
            except LiveRequestBlocked:
                f.flush()
                raise
            except Exception as e:  # noqa: BLE001 - one bad host should not stop the run
                rec = {"refcat": h["refcat"], "ok": False, "host": h, "error": f"{type(e).__name__}: {str(e)[:200]}",
                       "trace": traceback.format_exc()[-600:]}
            rec["seconds"] = round(time.time() - t0, 2)
            f.write(json.dumps(rec, ensure_ascii=False, default=float) + "\n")
            n += 1
            if n % PROGRESS_EVERY == 0 or n == len(todo):
                f.flush()
                el = time.time() - t_all
                print(f"{n}/{len(todo)} done, {el / n:.2f} s per host, {el / 60:.1f} min so far, about "
                      f"{(len(todo) - n) * el / n / 60:.0f} min left", flush=True)
    done = _done()
    print(f"estimated {sum(r['ok'] for r in done.values())}, failed {sum(not r['ok'] for r in done.values())}, "
          f"{time.time() - t_all:.0f} s; Catastro cache {catastro_cache.stats}", flush=True)
    return done


def _entry(r: dict, ratios: dict, version: str, names: dict) -> dict:
    from surrogate import predict as pr
    res, h, e = r["result"], r["host"], r["result"]["estimate"]
    i = res["inputs"]
    ir = pr.size_ranges(i["kwp"], i["yearly_kwh"], ratios)
    opt = e["recommended"]["estimate"]
    pay = e["payback_b"] if opt == "B" else e["payback_a"]
    ad = addresses.lookup().get(r["refcat"]) or {}
    return {
        "id": r["refcat"], "name": ad.get("address") or names.get(r["refcat"]) or f"Catastro {r['refcat']}",
        "address": ad.get("address"), "postcode": ad.get("postcode"),
        "check_size": h["footprint_m2"] > CHECK_SIZE_M2,
        "lat": h["lat"], "lon": h["lon"], "kind": res["kind"], "catastro_use": h["use_label"],
        "footprint_m2": _r(h["footprint_m2"], 1),
        "kwp": {"estimate": round(i["kwp"], 1), "low": round(ir["kwp"][0], 1), "high": round(ir["kwp"][1], 1)},
        "yearly_kwh": {"estimate": _r(i["yearly_kwh"], 100), "low": _r(ir["yearly_kwh"][0], 100),
                       "high": _r(ir["yearly_kwh"][1], 100)},
        "self_use_share": {k: round(e["self_use_share"][k], 3) for k in ("estimate", "low", "high")},
        "surplus_kwh": {"estimate": _r(e["surplus_kwh"]["estimate"], 100), "low": _rng(e["surplus_kwh"], 100)[0],
                        "high": _rng(e["surplus_kwh"], 100)[1]},
        "shared_kwh": {"estimate": _r(e["shared_kwh"]["estimate"], 100), "low": _rng(e["shared_kwh"], 100)[0],
                       "high": _rng(e["shared_kwh"], 100)[1]},
        "recommended": opt,
        "option_probability": e["recommended"]["probabilities"],
        "npv_a_eur": {"estimate": _r(e["npv_a"]["estimate"], 100), "low": _rng(e["npv_a"], 100)[0],
                      "high": _rng(e["npv_a"], 100)[1]},
        "npv_b_eur": None if not i["n_guests"] else
        {"estimate": _r(e["npv_b"]["estimate"], 100), "low": _rng(e["npv_b"], 100)[0], "high": _rng(e["npv_b"], 100)[1]},
        "payback_years": {"estimate": round(pay["estimate"], 1), "low": round(pay["low"], 1),
                          "high": round(pay["high"], 1), "option": opt},
        "guests": "searched_local", "guest_count": i["n_guests"],
        "model_version": version,
        "district": h["district"], "barri": h["barri"],
        "host_area": res["host_area"], "kind_estimated": bool(res["kind_estimated"]),
        "extrapolated": h["district"] != TRAINED_DISTRICT,
    }


RANGED = ["kwp", "yearly_kwh", "self_use_share", "surplus_kwh", "shared_kwh", "npv_a_eur", "npv_b_eur", "payback_years"]


def _shared_ranges(entries: list) -> dict:
    """One range table per target, used instead of a range per building when the file is too big: the median
    low / estimate and high / estimate ratios over all buildings (a building's range = its value x these)."""
    import numpy as np
    table = {}
    for t in RANGED:
        lo, hi = [], []
        for e in entries:
            v = e.get(t)
            if isinstance(v, dict) and v["estimate"]:
                lo.append(v["low"] / v["estimate"])
                hi.append(v["high"] / v["estimate"])
        table[t] = {"low_x": round(float(np.median(lo)), 3), "high_x": round(float(np.median(hi)), 3)}
    for e in entries:
        for t in RANGED:
            if isinstance(e.get(t), dict):
                e[t] = e[t]["estimate"] if t != "payback_years" else {"estimate": e[t]["estimate"], "option": e[t]["option"]}
    return table


def write() -> dict:
    meta = _load(OUT / "models" / "meta.json")
    version = subprocess.run(["git", "log", "-1", "--format=%h", "--", "data/surrogate/models"], capture_output=True,
                             text=True, cwd=PIPELINE).stdout.strip()
    from surrogate import predict as pr
    ratios = pr.real_ratios(_load(DATA / "run_all" / "status.json"))
    hdoc = json.loads(HOSTS.read_text(encoding="utf-8"))
    names = {b["id"]: b["name"] for b in json.loads(POBLENOU_JSON.read_text(encoding="utf-8"))["buildings"]
             if not b["name"].startswith("Catastro ")} if POBLENOU_JSON.exists() else {}
    recs = list(_done().values())
    studied = studied_plots()     # a building studied in full since it was estimated: shown as studied, not estimated
    entries = [_entry(r, ratios, version, names) for r in recs if r["ok"] and r["refcat"] not in studied]
    order = {h["refcat"]: k for k, h in enumerate(hdoc["hosts"])}
    entries.sort(key=lambda e: order.get(e["id"], 1e9))
    by_district = {}
    for e in entries:
        s = by_district.setdefault(e["district"] or "(none)", {"hosts": 0, "A": 0, "B": 0})
        s["hosts"] += 1
        s[e["recommended"]] += 1
    m = _load(OUT / "metrics.json")["leave_one_building_out"]["real_rows"]
    bulk = _load(OUT / "bulk_vs_dnprc.json") if (OUT / "bulk_vs_dnprc.json").exists() else None
    out = {"note": "AI estimate. Instant estimate, not a study. Run the full study to confirm.",
           "model_version": version, "made": time.strftime("%Y-%m-%d"),
           "trained_on": {"real_runs": meta["rows"]["real"], "real_buildings": len(_load(OUT / "metrics.json")["leave_one_building_out"]["per_building"]), "variants": meta["rows"]["variant"]},
           "ranges": "surplus, NPV A, NPV B and payback B: this building's own 10-90 range from quantile models, calibrated with each studied building left out (surrogate/quantiles.py); the others: 80th percentile of the error with each studied building left out of training",
           "rounding": "euros to the nearest 100, kWh to the nearest 100",
           "area": "Barcelona municipality", "min_footprint_m2": MIN_FOOTPRINT_M2,
           "trained_district": TRAINED_DISTRICT,
           "extrapolated_note": "Outside the area the model was trained on: every studied building is in Sant Martí.",
           "counts": {**hdoc["counts"], "estimated": len(entries),
                      "failed": [[r["refcat"], r["error"]] for r in recs if not r["ok"]],
                      "A": sum(e["recommended"] == "A" for e in entries),
                      "B": sum(e["recommended"] == "B" for e in entries),
                      "host_area_dnprc": sum(e["host_area"] == "dnprc" for e in entries),
                      "host_area_bulk": sum(e["host_area"] == "bulk_estimate" for e in entries),
                      "kind_estimated": sum(e["kind_estimated"] for e in entries),
                      "extrapolated": sum(e["extrapolated"] for e in entries)},
           "by_district": dict(sorted(by_district.items())),
           "catastro_download": _atom_date(),
           "district_source": hdoc.get("district_source"),
           "accuracy": {"leave_one_building_out": {k: m[k]["within_10pct"] for k in
                                                   ("self_use_share", "surplus_kwh", "npv_a", "npv_b", "payback_b")}
                        | {"recommended": m["recommended"]["accuracy"]},
                        "bulk_vs_dnprc": bulk and next(x for x in bulk["summaries"]
                                                       if x["mapping_public_services"] == bulk["kept"])},
           "buildings": entries}
    text = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    if len(text.encode("utf-8")) > MAX_JSON_MB * 1e6:
        out["range_table"] = _shared_ranges(entries)
        out["ranges"] = ("one range per target for every building (range_table: the building's value x low_x .. x "
                         "high_x), the median of the per-building 80th-percentile ranges, to keep the file under "
                         f"{MAX_JSON_MB:g} MB")
        text = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    UI_JSON.write_text(text, encoding="utf-8")
    if bulk:     # small file for the page's accuracy panel, so the Poblenou view does not load the city file
        BULK_UI.write_text(json.dumps({"kept": bulk["kept"], "summaries": bulk["summaries"],
                                       "how": "buildings with a cached Consulta_DNPRC reply (the Poblenou roofs and the "
                                              "studied buildings): the AI estimate with the host floor area by use "
                                              "from Consulta_DNPRC vs from the Catastro bulk files"},
                                      ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"-> {UI_JSON}: {len(entries)} buildings, {len(text.encode('utf-8')) / 1e6:.2f} MB "
          f"(A {out['counts']['A']}, B {out['counts']['B']}); range table: {'range_table' in out}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=["hosts", "estimate", "write"])
    ap.add_argument("--limit", type=int, help="only the first N hosts (largest footprints)")
    a = ap.parse_args(argv)
    return {"hosts": hosts, "estimate": lambda: estimate(a.limit), "write": write}[a.what]()


if __name__ == "__main__":
    main()
