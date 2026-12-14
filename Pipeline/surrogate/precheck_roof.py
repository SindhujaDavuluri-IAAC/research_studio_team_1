"""Roof pre-check: run only the full pipeline's roof steps on a plot, before committing to a 20-60 min full run.

    py -m surrogate.precheck_roof <refcat> [<refcat> ...] [--force]

For each plot this calls run_all_properties.run_building itself, so steps 01-03 use exactly the full run's code and
settings: the Catastro roofs of the plot (roofs_of), step 02 read_roof (LiDAR usable surface, 540 W, roof treated as
empty) and step 03 shade_yield (East-West blocks, 420 and 540 W, neat and fill layouts) plus combine_roofs. The run
is stopped where step 05 (demand) would start, so no demand, sharing or money step runs and no website file is
written. Catastro outlines come from the local bulk index first (surrogate/local_catastro.py), live only if missing.

Result per plot (data/surrogate/precheck.csv, one row per refcat, updated in place):
refcat, footprint m2, usable m2, usable/footprint, panels, kWp (best 540 W layout: neat or fill), seconds, PASS/FAIL,
reason. PASS needs kWp >= MIN_KWP and usable/footprint >= MIN_USABLE_SHARE. A roof with no usable surface, or where
no panel fits, is a FAIL, not an error.

Pipeline outputs go to data/roof/pre_<refcat>* and data/pv/pre_<refcat>_blocks* (git-ignored run data, as for any run).
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import json
import time

from surrogate.collect_runs import DATA, PIPELINE

OUT = DATA / "surrogate" / "precheck.csv"
LOGS = DATA / "surrogate" / "_precheck"
# ASSUMPTION: both thresholds are set so the two 4-panel roofs of 14 Dec (2.16 kWp) fail. They are strict: 3 of the
# 20 studied roofs would fail too (esc_acacies 14.0 kWp, sa65 18.4 kWp, esc_marbella usable/footprint 0.149).
MIN_KWP = 20.0
MIN_USABLE_SHARE = 0.15
FIELDS = ["refcat", "footprint_m2", "usable_m2", "usable_per_footprint", "panels", "kwp", "layout", "seconds",
          "result", "reason"]


class _RoofOnly(Exception):
    """Raised where the full run would start step 05: the roof steps are done."""


@contextlib.contextmanager
def roof_steps_only(rap):
    """Patch the runner for a `with` block: stop at step 05, skip the step 09 website export and the website's
    pending marks. Restored afterwards."""
    saved = rap.demand_floor, rap.run, rap.mark_pending, rap.clear_pending
    real_run = rap.run

    def stop(*a, **k):
        raise _RoofOnly("roof steps done")

    def run(cmd, log):
        if "step09_publish_report.export_owner_data" in cmd:
            return ""
        return real_run(cmd, log)

    rap.demand_floor, rap.run = stop, run
    rap.mark_pending = lambda *a, **k: None
    rap.clear_pending = lambda *a, **k: None
    try:
        yield
    finally:
        rap.demand_floor, rap.run, rap.mark_pending, rap.clear_pending = saved


def best_540(pv_stem: str) -> tuple[int, float, str]:
    """(panels, kWp, layout) of the best 540 W layout in step 03's yield file (0 panels if none fits)."""
    y = json.loads((PIPELINE / f"{pv_stem}_yield.json").read_text(encoding="utf-8"))
    v = [x for x in y["variants"] if int(x["panel_wp"]) == 540 and x.get("panels")]
    if not v:
        return 0, 0.0, ""
    b = max(v, key=lambda x: x["kwp"])
    return int(b["panels"]), float(b["kwp"]), f"540_{b['option']}"


def check(ref: str) -> dict:
    """Run the roof steps on one plot -> one precheck.csv row."""
    import run_all_properties as rap
    from surrogate import local_catastro
    ref = ref[:14]
    pid = f"pre_{ref.lower()}"
    LOGS.mkdir(parents=True, exist_ok=True)
    prop = {"id": pid, "dataset_id": pid.upper(), "plots": [ref],
            # case_map set: the runner then reads it instead of writing a step 01 map into step01_select_host/cases
            "case_map": str((LOGS / f"{pid}_map.geojson").relative_to(PIPELINE))}
    cand = {"name": ref, "address": "", "kind": "office", "lat": None, "lon": None}
    log = {"commands": [], "file": LOGS / f"{pid}.log"}
    log["file"].write_text("", encoding="utf-8")
    row = {"refcat": ref, "footprint_m2": None, "usable_m2": None, "usable_per_footprint": None, "panels": 0,
           "kwp": 0.0, "layout": "", "result": "FAIL", "reason": ""}
    t0 = time.time()
    with local_catastro.use("auto"), roof_steps_only(rap):
        try:
            roofs, _ = rap.roofs_of(prop)
            row["footprint_m2"] = round(sum(g.area for _, g in roofs), 1)
        except Exception as e:
            row["reason"] = f"no Catastro roof outline: {str(e)[:150]}"
        if row["footprint_m2"]:
            info = rap.run_building(prop, cand, 1, log)
            stopped = str(info.get("pending") or "")
            if info.get("usable_m2") is not None:
                row["usable_m2"] = round(float(info["usable_m2"]), 1)
                row["usable_per_footprint"] = round(row["usable_m2"] / row["footprint_m2"], 3)
            pv = f"data/pv/{pid}_blocks"
            if (PIPELINE / f"{pv}_yield.json").exists() and info.get("usable_m2") is not None:
                row["panels"], row["kwp"], row["layout"] = best_540(pv)
            if "roof steps done" not in stopped and "no panel block fits" not in stopped:
                row["reason"] = stopped.replace("the run stopped at the roof step: ", "")[:200]   # e.g. no usable roof
    row["seconds"] = round(time.time() - t0, 1)
    if not row["reason"]:
        why = []
        if row["kwp"] < MIN_KWP:
            why.append(f"kWp {row['kwp']:g} < {MIN_KWP:g}" + (" (no panel fits)" if not row["panels"] else ""))
        if (row["usable_per_footprint"] or 0) < MIN_USABLE_SHARE:
            why.append(f"usable/footprint {row['usable_per_footprint'] or 0:g} < {MIN_USABLE_SHARE:g}")
        row["result"] = "FAIL" if why else "PASS"
        row["reason"] = "; ".join(why)
    return row


def saved() -> dict[str, dict]:
    if not OUT.exists():
        return {}
    return {r["refcat"]: r for r in csv.DictReader(open(OUT, encoding="utf-8"))}


def save(rows: dict[str, dict]):
    tmp = OUT.with_suffix(".csv.tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows.values())
    tmp.replace(OUT)


def precheck(refs: list[str], force: bool = False) -> list[dict]:
    """Pre-check each plot (reusing precheck.csv unless force) -> rows in the order given."""
    rows = saved()
    out = []
    for ref in refs:
        ref = ref[:14]
        if ref in rows and not force:
            r = rows[ref]
        else:
            r = check(ref)
            rows[ref] = r
            save(rows)
        print(f"{ref}  {r['result']:4s}  footprint {r['footprint_m2']} m2, usable {r['usable_m2']} m2 "
              f"({r['usable_per_footprint']}), {r['panels']} panels, {r['kwp']} kWp, {r['seconds']} s"
              f"{'  - ' + r['reason'] if r['reason'] else ''}", flush=True)
        out.append(r)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("refcats", nargs="+")
    ap.add_argument("--force", action="store_true", help="run again even if the plot is in precheck.csv")
    a = ap.parse_args(argv)
    return precheck(a.refcats, a.force)


if __name__ == "__main__":
    main()
