"""Part B: an AI estimate for every large non-residential roof in Poblenou.

    py -m surrogate.poblenou find        # step 01 Catastro: plots in the box, then buildings per plot -> candidates
    py -m surrogate.poblenou estimate    # predict --find-guests for each (about 9 s each), largest first
    py -m surrogate.poblenou estimate --half a --wait-hours 2.5   # only half a of prefetch_todo.csv
    py -m surrogate.poblenou write       # UI/data/ai_estimates.json

Every Catastro reply is cached in data/surrogate/catastro_cache/ (not committed), so a restart reuses it; estimates
already made are kept in data/surrogate/_poblenou_estimates.jsonl and skipped on a restart.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import traceback

import numpy as np
from pyproj import Transformer

from surrogate import addresses, catastro_cache
from surrogate.collect_runs import DATA, PIPELINE, _load

OUT = DATA / "surrogate"
# ASSUMPTION: a footprint above this is probably a whole site (port, fair, campus), not one roof: flagged on the card
CHECK_SIZE_M2 = 30_000
BOX = {"lat": (41.392, 41.412), "lon": (2.185, 2.215)}    # ASSUMPTION: the Poblenou core
MIN_FOOTPRINT_M2 = 400.0                                  # ASSUMPTION: a "large" roof
MAX_BUILDINGS = 400                                       # ASSUMPTION: cap, largest footprints first
# Catastro INSPIRE currentUse values kept. INSPIRE has no separate education or sports use: both are in
# 4_3_publicServices, so that whole class is kept (hospitals and civic centres too). ASSUMPTION.
KEEP_USES = {"3_industrial": "industrial", "4_1_office": "office", "4_2_retail": "commercial",
             "4_3_publicServices": "public services (education, sports, ...)"}
CANDIDATES = OUT / "poblenou_candidates.json"
ESTIMATES = OUT / "_poblenou_estimates.jsonl"
UI_JSON = PIPELINE.parent / "UI" / "data" / "ai_estimates.json"
TILE_HALF = 550     # step 01 parcels' own tile size
to_utm = Transformer.from_crs("EPSG:4326", "EPSG:25831", always_xy=True).transform
to_wgs = Transformer.from_crs("EPSG:25831", "EPSG:4326", always_xy=True).transform


def studied_plots() -> dict:
    """Plot reference -> building id of every studied building in run_all/status.json (skipped)."""
    return {p[:14]: b for b, s in _load(DATA / "run_all" / "status.json").items() for p in s.get("plots") or []}


def find():
    from step01_select_host import catastro, parcels
    catastro_cache.install()
    x0, y0 = to_utm(BOX["lon"][0], BOX["lat"][0])
    x1, y1 = to_utm(BOX["lon"][1], BOX["lat"][1])
    xs = np.arange(x0 + TILE_HALF, x1 + TILE_HALF, 2 * TILE_HALF)
    ys = np.arange(y0 + TILE_HALF, y1 + TILE_HALF, 2 * TILE_HALF)
    plots = {}
    for cx in xs:
        for cy in ys:
            for p in parcels.download_parcels(cx, cy, TILE_HALF):
                lon, lat = to_wgs(p["point"].x, p["point"].y)
                if BOX["lat"][0] <= lat <= BOX["lat"][1] and BOX["lon"][0] <= lon <= BOX["lon"][1]:
                    plots.setdefault(p["refcat"], (p, lat, lon))
    studied = studied_plots()
    counts = {"plots_in_box": len(plots), "studied_skipped": 0, "plot_under_400m2": 0, "no_building": 0,
              "footprint_under_400m2": 0, "use_not_kept": 0, "error": 0, "kept": 0}
    uses_seen, errors, kept = {}, [], []
    for i, (ref, (p, lat, lon)) in enumerate(sorted(plots.items())):
        if ref in studied:
            counts["studied_skipped"] += 1
            continue
        if p["area_m2"] < MIN_FOOTPRINT_M2:          # a building can't be bigger than its plot
            counts["plot_under_400m2"] += 1
            continue
        try:
            buildings, parts = catastro.buildings_for_refcat(ref)
        except catastro.CatastroError as e:
            counts["no_building"] += 1
            continue
        except Exception as e:  # noqa: BLE001 - one bad plot should not stop the search
            counts["error"] += 1
            errors.append((ref, f"{type(e).__name__}: {str(e)[:120]}"))
            continue
        fp = sum(b["footprint"].area for b in buildings)
        main = max(buildings, key=lambda b: b["footprint"].area)
        use = main["current_use"] or "unknown"
        uses_seen[use] = uses_seen.get(use, 0) + 1
        if fp < MIN_FOOTPRINT_M2:
            counts["footprint_under_400m2"] += 1
            continue
        if use not in KEEP_USES:
            counts["use_not_kept"] += 1
            continue
        from shapely.ops import unary_union
        c = unary_union([b["footprint"] for b in buildings]).centroid
        blon, blat = to_wgs(c.x, c.y)
        kept.append({"refcat": ref, "footprint_m2": round(fp, 1), "catastro_use": use, "use_label": KEEP_USES[use],
                     "lat": round(blat, 6), "lon": round(blon, 6), "year_built": main["year_built"],
                     "floors_max": max((q["floors_above_ground"] or 0 for q in parts), default=None)})
        if i % 100 == 0:
            print(f"  {i}/{len(plots)} plots checked, {len(kept)} kept, cache {catastro_cache.stats}")
    counts["kept"] = len(kept)
    kept.sort(key=lambda r: -r["footprint_m2"])
    res = {"box": BOX, "min_footprint_m2": MIN_FOOTPRINT_M2, "kept_uses": KEEP_USES, "counts": counts,
           "main_uses_seen": dict(sorted(uses_seen.items(), key=lambda kv: -kv[1])), "errors": errors,
           "buildings": kept}
    CANDIDATES.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(counts), "cache", catastro_cache.stats)
    return res


def address(ref: str) -> str | None:
    """The tax address Catastro gives the plot (Consulta_DNPRC 'ldt'), through the cache."""
    import run_all_properties as rap
    try:
        d = rap.requests.get(rap.DNPRC, params={"Provincia": "", "Municipio": "", "RefCat": ref}, timeout=60).json()
    except Exception:  # noqa: BLE001
        return None

    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("ldt"), str):
                return o["ldt"]
            for v in o.values():
                r = walk(v)
                if r:
                    return r
        elif isinstance(o, list):
            for v in o:
                r = walk(v)
                if r:
                    return r
        return None
    a = walk(d)
    return " ".join(a.replace("BARCELONA (BARCELONA)", "").split()) if a else None


def _dnprc_cached(ref: str) -> bool:
    import run_all_properties as rap
    params = {"Provincia": "", "Municipio": "", "RefCat": ref}
    return (catastro_cache.CACHE / f"{catastro_cache._key(rap.DNPRC, params)}.txt").exists()


def _catastro_open() -> bool:
    """One uncached request: does Catastro answer again (the hourly limit lifted)?"""
    import requests
    import run_all_properties as rap
    try:
        r = requests.get(rap.DNPRC, params={"Provincia": "", "Municipio": "", "RefCat": "2936566DF3823F"}, timeout=60)
        return r.status_code == 200
    except Exception:  # noqa: BLE001
        return False


def _wait_for_catastro(deadline: float) -> bool:
    while time.time() < deadline:
        if _catastro_open():
            return True
        print(f"Catastro still refusing; next try in 5 min ({(deadline - time.time()) / 60:.0f} min left)", flush=True)
        time.sleep(300)
    return False


def estimate(limit: int = MAX_BUILDINGS, wait_hours: float = 0.0, half: str | None = None, catastro: str = "live",
             redo_estimated: bool = False):
    """wait_hours: on Catastro's hourly limit, pause and retry the same building until this much time has passed.
    half: only the buildings of that half of prefetch_todo.csv (the other half comes from a teammate's cache zip).
    catastro: building data from the local INSPIRE ATOM copy first ("auto"), only local, or live (local_catastro.py).
    redo_estimated: only the buildings whose neighbours were estimated, not searched, searched again now."""
    import os
    from surrogate import predict as pr
    os.chdir(PIPELINE)
    catastro_cache.install()
    cands = json.loads(CANDIDATES.read_text(encoding="utf-8"))["buildings"][:limit]
    if half:
        import csv
        keep = {r["refcat"] for r in csv.DictReader(open(OUT / "prefetch_todo.csv", encoding="utf-8")) if r["half"] == half}
        cands = [c for c in cands if c["refcat"] in keep]
    done = {}
    if ESTIMATES.exists():
        for line in ESTIMATES.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["ok"] or r["refcat"] not in done:
                done[r["refcat"]] = r          # a later success replaces an earlier failure
    if redo_estimated:
        cands = [c for c in cands if done.get(c["refcat"], {}).get("guests_estimated")]
        done = {}
        # the buildings whose host Consulta_DNPRC reply is already cached first: they need no live request, so they
        # are not held up behind one that waits for Catastro's hourly limit
        cands.sort(key=lambda c: not _dnprc_cached(c["refcat"]))
        print(f"{len(cands)} to search again; host Consulta_DNPRC already cached for "
              f"{sum(_dnprc_cached(c['refcat']) for c in cands)}", flush=True)
    t_all = time.time()
    deadline = t_all + wait_hours * 3600
    with open(ESTIMATES, "a", encoding="utf-8") as f:
        for i, c in enumerate(cands):
            if c["refcat"] in done and done[c["refcat"]]["ok"]:
                continue                         # failures are tried again on a restart
            for attempt in range(50):
                rec = _one(pr, c, catastro)
                if rec["ok"] or not rec["error"].startswith("LimitReached") or not wait_hours:
                    break
                if not _wait_for_catastro(deadline):
                    break
            f.write(json.dumps(rec, ensure_ascii=False, default=float) + "\n")
            f.flush()
            done[c["refcat"]] = rec
            print(f"{i + 1}/{len(cands)} {c['refcat']} {'ok' if rec['ok'] else rec['error']} "
                  f"({rec['seconds']:.1f} s)", flush=True)
            if not rec["ok"] and rec["error"].startswith("LimitReached") and wait_hours and time.time() > deadline:
                print("Catastro limit and wait time over: stopping, the rest stay to do", flush=True)
                break
    print(f"estimated {sum(r['ok'] for r in done.values())}, failed {sum(not r['ok'] for r in done.values())}, "
          f"{time.time() - t_all:.0f} s; cache {catastro_cache.stats}")
    return done


def _one(pr, c, catastro: str = "live") -> dict:
    """predict --find-guests for one candidate -> a record (ok or failed with the reason)."""
    t0 = time.time()
    refused = catastro_cache.stats.get("refused", 0)
    missed = catastro_cache.stats.get("missed", 0)
    try:
        from surrogate import local_catastro
        live_before = local_catastro.stats["live"]
        res = pr.predict(c["refcat"], find=True, save=False, catastro=catastro)
        if catastro_cache.stats.get("refused", 0) > refused:
            # step 07 skips a plot whose request fails, so a refusal would quietly drop guests: not kept
            raise catastro_cache.LimitReached("Catastro hourly request limit reached during the guest search")
        if catastro_cache.stats.get("missed", 0) > missed:
            raise catastro_cache.CacheMiss("some replies of the guest search are not in the cache (offline)")
        rec = {"refcat": c["refcat"], "ok": True, "candidate": c, "address": address(c["refcat"]),
               "result": res, "catastro": catastro,
               "live_building_calls": local_catastro.stats["live"] - live_before}
        if catastro != "live":
            rec["guests_source"] = "searched_local"
    except BaseException as e:  # noqa: BLE001 - SystemExit from a step counts as a failure of this item
        if isinstance(e, KeyboardInterrupt):
            raise
        rec = {"refcat": c["refcat"], "ok": False, "candidate": c,
               "error": f"{type(e).__name__}: {str(e)[:200]}", "trace": traceback.format_exc()[-600:]}
    rec["seconds"] = round(time.time() - t0, 1)
    return rec


# ASSUMPTION: the model knows office, school and sports. INSPIRE's use cannot tell a school or a sports hall from
# other public services, and industrial / retail have no kind of their own, so without the Consulta_DNPRC uses
# every building estimated without a search is taken as an office.
KIND_FROM_INSPIRE = {"4_1_office": "office", "3_industrial": "office", "4_2_retail": "office",
                     "4_3_publicServices": "office"}


def estimate_without_search(limit: int = MAX_BUILDINGS):
    """The buildings still without an estimate, with NO Catastro request (offline cache only): footprint and use from
    the building search (poblenou_candidates.json), floor area from the building parts that search cached (step 05's
    covered_floor: part footprint x floors above ground), guests = the median of the real 100 m searches."""
    import os
    from run_all_properties import covered_floor
    from surrogate import predict as pr
    os.chdir(PIPELINE)
    catastro_cache.install()
    catastro_cache.OFFLINE = True
    cands = json.loads(CANDIDATES.read_text(encoding="utf-8"))["buildings"][:limit]
    ok = set()
    for line in ESTIMATES.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["ok"]:
            ok.add(r["refcat"])
    made, left_out = 0, []
    with open(ESTIMATES, "a", encoding="utf-8") as f:
        for c in cands:
            if c["refcat"] in ok:
                continue
            t0 = time.time()
            reason = None
            kind = KIND_FROM_INSPIRE.get(c.get("catastro_use"))
            if not c.get("footprint_m2"):
                reason = "no footprint on disk"
            elif not kind:
                reason = f"no use on disk ({c.get('catastro_use')})"
            else:
                try:
                    floor = covered_floor([c["refcat"]])
                except Exception as e:  # noqa: BLE001 - the parts are not in the cache
                    floor, reason = 0, f"no building parts on disk ({type(e).__name__})"
                if not reason and not floor:
                    reason = "covered floor is 0 (no floors above ground on disk)"
            if reason:
                rec = {"refcat": c["refcat"], "ok": False, "candidate": c, "error": f"left out: {reason}",
                       "guests_estimated": True}
                left_out.append((c["refcat"], reason))
            else:
                res = pr.predict(c["refcat"], kind=kind, find=False, save=False, known={
                    "footprint_m2": c["footprint_m2"], "floor_m2": floor, "uses": {},
                    "floor_source": "covered floor = Catastro building parts' footprint x floors above ground, from the "
                                    "Part B building search (no new request); kind from the INSPIRE use (ASSUMPTION)"})
                res["assumptions"]["guests"] = ("not searched: median guest count and demand of the real 100 m "
                                                "searches (ASSUMPTION)")
                rec = {"refcat": c["refcat"], "ok": True, "candidate": c, "address": address(c["refcat"]),
                       "result": res, "guests_estimated": True}
                made += 1
            rec["seconds"] = round(time.time() - t0, 2)
            f.write(json.dumps(rec, ensure_ascii=False, default=float) + "\n")
    print(f"estimated without a search: {made}; left out: {len(left_out)} {left_out}; "
          f"Catastro requests sent: 0 (cache hits {catastro_cache.stats['hits']}, misses {catastro_cache.stats.get('missed', 0)})")
    return made, left_out


def compare_local(limit: int = MAX_BUILDINGS):
    """Accuracy of the local copy: the buildings already estimated with live requests (their neighbour search done
    live), again with --catastro local (host DNPRC from the reply cache, nothing sent). Writes local_vs_live.csv."""
    import csv
    import os
    from surrogate import predict as pr
    os.chdir(PIPELINE)
    catastro_cache.install()
    catastro_cache.OFFLINE = True
    # step 07 reads its own JSON cache of neighbour info (filled by the live searches) before asking Catastro: give
    # it an empty one, so every neighbour comes from the local copy
    scratch = OUT / "_local_compare"
    scratch.mkdir(exist_ok=True)
    (scratch / "catastro_cache.json").write_text("{}", encoding="utf-8")
    pr.OUT = scratch
    live = {}
    for line in ESTIMATES.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["ok"] and not r.get("guests_estimated") and not r.get("guests_source"):
            live[r["refcat"]] = r
    rows = []
    for ref, r in live.items():
        a = r["result"]
        try:
            b = pr.predict(ref, find=True, save=False, catastro="local")
        except BaseException as e:  # noqa: BLE001
            if isinstance(e, KeyboardInterrupt):
                raise
            rows.append({"refcat": ref, "error": f"{type(e).__name__}: {str(e)[:120]}"})
            continue
        ea, eb = a["estimate"], b["estimate"]
        rows.append({"refcat": ref, "guests_live": a["inputs"]["n_guests"], "guests_local": b["inputs"]["n_guests"],
                     "guest_kwh_live": round(a["inputs"]["guest_demand_kwh"]),
                     "guest_kwh_local": round(b["inputs"]["guest_demand_kwh"]),
                     "shared_kwh_live": ea["shared_kwh"]["estimate"], "shared_kwh_local": eb["shared_kwh"]["estimate"],
                     "option_live": ea["recommended"]["estimate"], "option_local": eb["recommended"]["estimate"],
                     "kwp_live": a["inputs"]["kwp"], "kwp_local": b["inputs"]["kwp"]})
    out = OUT / "local_vs_live.csv"
    keys = sorted({k for r in rows for k in r}, key=lambda k: (k != "refcat", k))
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    ok = [r for r in rows if "error" not in r]
    shared = np.array([abs(r["shared_kwh_local"] - r["shared_kwh_live"]) for r in ok])
    summary = {"buildings": len(rows), "compared": len(ok), "errors": len(rows) - len(ok),
               "same_option_pct": round(100 * np.mean([r["option_live"] == r["option_local"] for r in ok]), 1),
               "same_guest_count_pct": round(100 * np.mean([r["guests_live"] == r["guests_local"] for r in ok]), 1),
               "median_abs_guest_count_diff": float(np.median([abs(r["guests_local"] - r["guests_live"]) for r in ok])),
               "median_abs_guest_kwh_diff_pct": round(100 * float(np.median(
                   [abs(r["guest_kwh_local"] - r["guest_kwh_live"]) / max(r["guest_kwh_live"], 1) for r in ok])), 1),
               "median_abs_shared_kwh_diff": float(np.median(shared)),
               "median_shared_kwh_live": float(np.median([r["shared_kwh_live"] for r in ok]))}
    (OUT / "local_vs_live.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary), f"-> {out}")
    return summary


def _r(v, step):
    return None if v is None or v != v else int(round(v / step) * step)


def _rng(e, step):
    return [_r(e["low"], step), _r(e["high"], step)]


def _atom_date():
    """The day the INSPIRE ATOM bulk files were downloaded (surrogate/catastro_atom.py), or None."""
    p = DATA / "surrogate" / "atom" / "download.json"
    if not p.exists():
        return None
    days = sorted({x["downloaded"] for x in json.loads(p.read_text(encoding="utf-8"))})
    return days[-1] if days else None


def write():
    meta = _load(OUT / "models" / "meta.json")
    # the commit that holds the saved models (not HEAD, which moves on with every later commit)
    version = subprocess.run(["git", "log", "-1", "--format=%h", "--", "data/surrogate/models"], capture_output=True,
                             text=True, cwd=PIPELINE).stdout.strip()
    cands = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    last = {}
    for l in ESTIMATES.read_text(encoding="utf-8").splitlines():
        r = json.loads(l)
        if r["ok"] or not last.get(r["refcat"], {}).get("ok"):
            last[r["refcat"]] = r          # the latest good record wins (a local search replaces an estimate)
    recs = list(last.values())
    from surrogate import predict as pr
    ratios = pr.real_ratios(_load(DATA / "run_all" / "status.json"))
    entries = []
    studied = studied_plots()     # a building studied in full since it was estimated: shown as studied, not estimated
    for r in recs:
        if not r["ok"] or r["refcat"] in studied:
            continue
        res, c, e = r["result"], r["candidate"], r["result"]["estimate"]
        i = res["inputs"]
        ir = pr.size_ranges(i["kwp"], i["yearly_kwh"], ratios)      # recomputed: the range rule changed after some runs
        opt = e["recommended"]["estimate"]
        pay = e["payback_b"] if opt == "B" else e["payback_a"]
        ad = addresses.lookup().get(r["refcat"]) or {}
        entries.append({
            "id": r["refcat"], "name": ad.get("address") or r.get("address") or f"Catastro {r['refcat']}",
            "address": ad.get("address"), "postcode": ad.get("postcode"),
            "check_size": c["footprint_m2"] > CHECK_SIZE_M2,
            "lat": c["lat"], "lon": c["lon"], "kind": res["kind"], "catastro_use": c["use_label"],
            "footprint_m2": _r(c["footprint_m2"], 1),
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
            "npv_b_eur": None if (not r.get("guests_estimated") or r.get("guests_source")) and i["n_guests"] == 0 else
            {"estimate": _r(e["npv_b"]["estimate"], 100), "low": _rng(e["npv_b"], 100)[0], "high": _rng(e["npv_b"], 100)[1]},
            "payback_years": {"estimate": round(pay["estimate"], 1), "low": round(pay["low"], 1),
                              "high": round(pay["high"], 1), "option": opt},
            "guests": ("searched_local" if r.get("guests_source") == "searched_local"
                       else "estimated" if r.get("guests_estimated") else i["n_guests"]),
            "guest_count": None if r.get("guests_estimated") and r.get("guests_source") != "searched_local"
            else i["n_guests"],
            "model_version": version,
        })
    out = {"note": "AI estimate. Instant estimate, not a study. Run the full study to confirm.",
           "model_version": version, "made": time.strftime("%Y-%m-%d"),
           "trained_on": {"real_runs": meta["rows"]["real"], "real_buildings": len(_load(OUT / "metrics.json")["leave_one_building_out"]["per_building"]), "variants": meta["rows"]["variant"]},
           "ranges": "surplus, NPV A, NPV B and payback B: this building's own 10-90 range from quantile models, calibrated with each studied building left out (surrogate/quantiles.py); the others: 80th percentile of the error with each studied building left out of training",
           "rounding": "euros to the nearest 100, kWh to the nearest 100",
           "box": BOX, "counts": {**cands["counts"], "estimated": len(entries),
                                  "guests_searched": sum(isinstance(e["guests"], int) for e in entries),
                                  "guests_searched_local": sum(e["guests"] == "searched_local" for e in entries),
                                  "guests_estimated": sum(e["guests"] == "estimated" for e in entries),
                                  "left_out": [[r["refcat"], r["error"]] for r in recs if not r["ok"]]},
           "guests_estimated_note": "Neighbours estimated, not searched: the median guest count and demand of the "
                                    "real 100 m searches, because Catastro refused new requests (hourly limit). "
                                    "Kind taken as office (ASSUMPTION).",
           "catastro_download": _atom_date(),
           "studied_from": "UI/data/buildings.json (grey pins, linked to index.html?building=<id>)",
           "buildings": entries}
    m = _load(OUT / "metrics.json")["leave_one_building_out"]["real_rows"]
    out["accuracy"] = {
        "how": "leave one building out: each studied building hidden from training in turn, its real runs estimated",
        "rows": [["Share used in the building", m["self_use_share"]["within_10pct"]],
                 ["Surplus a year", m["surplus_kwh"]["within_10pct"]],
                 ["Option A, 25-year value", m["npv_a"]["within_10pct"]],
                 ["Option B, 25-year value", m["npv_b"]["within_10pct"]],
                 ["Option B payback", m["payback_b"]["within_10pct"]],
                 ["Best option right (A or B)", m["recommended"]["accuracy"]]],
        "note": f"The best option was right in {m['recommended']['accuracy']:.0%} of the hidden cases. Sharing money "
                f"(option B) is the least certain part: within 10% in only {m['npv_b']['within_10pct']:.0%} of cases. "
                "The model copies our full study, so it can never be more accurate than the study itself."}
    import shutil
    if (OUT / "learning_curve.png").exists():
        shutil.copyfile(OUT / "learning_curve.png", UI_JSON.parent / "ai_learning_curve.png")
    UI_JSON.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"-> {UI_JSON}: {len(entries)} buildings "
          f"(A {sum(e['recommended'] == 'A' for e in entries)}, B {sum(e['recommended'] == 'B' for e in entries)})")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=["find", "estimate", "estimate-without-search", "compare-local", "write"])
    ap.add_argument("--find-guests", action="store_true", help="kept for the command line of the brief: estimate "
                    "always runs predict --find-guests")
    ap.add_argument("--catastro", default="live", choices=["auto", "local", "live"],
                    help="building data for estimate: local INSPIRE ATOM copy first (auto), only local, or live")
    ap.add_argument("--redo-estimated", action="store_true",
                    help="estimate: only the buildings whose neighbours were estimated, searched again")
    ap.add_argument("--offline", action="store_true", help="no Catastro request: cached replies only")
    ap.add_argument("--limit", type=int, default=MAX_BUILDINGS)
    ap.add_argument("--half", choices=["a", "b"], help="estimate only this half of prefetch_todo.csv")
    ap.add_argument("--wait-hours", type=float, default=0.0, help="wait out Catastro's hourly limit for up to this long")
    a = ap.parse_args(argv)
    import os
    os.chdir(PIPELINE)
    sys.stdout.reconfigure(line_buffering=True)
    if a.what == "find":
        return find()
    if a.what == "estimate":
        if a.offline:
            catastro_cache.install()
            catastro_cache.OFFLINE = True
        return estimate(a.limit, a.wait_hours, a.half, a.catastro, a.redo_estimated)
    if a.what == "compare-local":
        return compare_local(a.limit)
    if a.what == "estimate-without-search":
        return estimate_without_search(a.limit)
    return write()


if __name__ == "__main__":
    main()
