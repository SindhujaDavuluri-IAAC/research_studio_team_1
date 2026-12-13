"""Step 2 of the surrogate: virtual buildings made by varying the real runs.

Each variant re-runs only the fast steps, in this process (no subprocess):
  step 04 host_table.run       host table from a scaled real PV profile and a new host demand
  step 07 fixed_shares.main    fixed shares on the legal route (host_first) with 0-8 sampled guests
  step 08 roi.main             options A / B (and C from the base building's step 06 result)

    py -m surrogate.make_variants [--max-variants 2000] [--max-hours 4] [--seed 0]

Writes data/surrogate/variants.csv (saved every 100 variants; a restart skips saved ones).
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import os
import random
import shutil
import sys
import time
from pathlib import Path

import numpy as np

from step04_read_host_demand import host_table
from step05_forecast_demand.office_demand import KWH_PER_M2 as OFFICE_KWH_PER_M2
from step05_forecast_demand.use_demand import USES
from step07_share_energy import fixed_shares
from step08_compare_investment import roi as roi_step

from surrogate.collect_runs import DATA, FIELDS, GUEST_KINDS, PIPELINE, _guest_counts, _load, _sharing_totals

OUT_DIR = DATA / "surrogate"
WORK = OUT_DIR / "_work"
CLOCK_START = "2024-12-31T23:30"        # the 2025 replay clock every real host table shares

KWH_PER_M2 = {"office": dict(OFFICE_KWH_PER_M2),
              "school": dict(USES["school"]["kwh_m2"]),
              "sports": dict(USES["sports"]["kwh_m2"])}

SCALE_RANGE = (0.5, 2.0)    # ASSUMPTION: PV scaled linearly, so a bigger roof keeps the same shading
MAX_GUESTS = 8              # ASSUMPTION: 0-8 guests per variant (task brief)

VARIANT_FIELDS = FIELDS + ["variant", "pv_scale", "base_run", "shape_from", "seconds"]


def _read_csv_col(path: Path, col: str) -> np.ndarray:
    with open(path, newline="", encoding="utf-8") as f:
        return np.array([float(r[col]) for r in csv.DictReader(f)])


def _first_time(path: Path) -> str:
    """First timestamp_utc of a step 04 CSV (YYYY-MM-DDTHH:MM)."""
    with open(path, newline="", encoding="utf-8") as f:
        return next(csv.DictReader(f))["timestamp_utc"][:16]


class Pool:
    """Everything the variants draw from, read once."""

    def __init__(self):
        self.status = _load(DATA / "run_all" / "status.json")
        rows = list(csv.DictReader(open(OUT_DIR / "real_runs.csv", encoding="utf-8")))
        # base runs: legal route, base demand, open weekends (one per layout / roof part)
        self.base_runs = [r for r in rows if r["route"] == "legal" and r["demand_case"] == "base" and r["weekend"] == "open"]
        self.buildings = sorted({r["building_id"] for r in self.base_runs})
        self.floor_range = {}
        for b, s in self.status.items():
            if s.get("kind") and s.get("floor_m2"):
                lo, hi = self.floor_range.get(s["kind"], (s["floor_m2"], s["floor_m2"]))
                self.floor_range[s["kind"]] = (min(lo, s["floor_m2"]), max(hi, s["floor_m2"]))
        # hourly demand shapes on disk: <building>_base and <building>__closed_base host tables, per kind
        self.shapes = {}
        for b in self.buildings:
            kind = self.status[b]["kind"]
            for sched, tag in (("open", f"{b}_base"), ("closed", f"{b}__closed_base")):
                p = DATA / "host" / tag / "demand_hourly.csv"
                if p.exists() and _first_time(p) == CLOCK_START:
                    d = _read_csv_col(p, "consumed_kwh")
                    self.shapes.setdefault((kind, sched), []).append((tag, d / d.sum()))
        if not self.shapes:
            raise SystemExit("no hourly demand shapes found under data/host/*_base")
        self._roi_cache = {}

    def roi_inputs(self, run: str) -> dict:
        if run not in self._roi_cache:
            self._roi_cache[run] = _load(DATA / "roi" / run / "roi_summary.json")["inputs"]
        return self._roi_cache[run]


def draw(pool: Pool, rng: random.Random, vid: int) -> dict:
    """The random choices for one variant (no files touched)."""
    b = rng.choice(pool.buildings)
    base = rng.choice([r for r in pool.base_runs if r["building_id"] == b])
    kind, sched = rng.choice(sorted(k for k in pool.shapes if k[0] in pool.floor_range))
    lo, hi = pool.floor_range[kind]
    shape_tag, _ = rng.choice(pool.shapes[(kind, sched)])
    return {"variant": vid, "building": b, "base": base, "scale": round(rng.uniform(*SCALE_RANGE), 3),
            "kind": kind, "weekend": sched, "floor_m2": round(rng.uniform(lo, hi)),
            "demand_case": rng.choice(["low", "base", "high"]), "shape_tag": shape_tag,
            "n_guests": rng.randint(0, MAX_GUESTS), "guest_seed": rng.randrange(1 << 30)}


def _call_main(module, argv):
    """Run a step's main() in this process with its own argv, output swallowed."""
    old = sys.argv
    sys.argv = [module.__name__] + [str(a) for a in argv]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            module.main()
    finally:
        sys.argv = old


def build(pool: Pool, v: dict, timings: dict | None = None) -> dict:
    """Run steps 04, 07 and 08 for one variant and return its row."""
    t0 = time.perf_counter()
    lap = [t0]

    def tick(name):
        now = time.perf_counter()
        if timings is not None:
            timings[name] = timings.get(name, 0.0) + now - lap[0]
        lap[0] = now

    base = v["base"]
    inp = pool.roi_inputs(base["run"])
    work = WORK / f"v{v['variant']:05d}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)

    # PV: the base run's hourly generation x scale
    base_host = PIPELINE / inp["host_dir"]
    with open(base_host / "pv_hourly.csv", newline="", encoding="utf-8") as f:
        pv = [(r["timestamp_utc"][:16], float(r["generation_kwh"]) * v["scale"]) for r in csv.DictReader(f)]
    solar = work / "solar_hourly.csv"
    with open(solar, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["time_utc", "kwh"])
        w.writerows((t, f"{k:.6f}") for t, k in pv)

    # demand: on-disk hourly shape x floor m2 x step 05 kWh/m2
    shape = dict(pool.shapes[(v["kind"], v["weekend"])])[v["shape_tag"]]
    yearly = v["floor_m2"] * KWH_PER_M2[v["kind"]][v["demand_case"]]
    meter = work / "demand_meter.csv"
    with open(meter, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["time_utc", "kwh"])
        w.writerows((t, f"{s * yearly:.6f}") for (t, _), s in zip(pv, shape))
    tick("write_inputs")

    host_dir = work / "host"
    hs = host_table.run(solar, host_dir, metered=meter, host_kind=v["kind"] if v["kind"] in ("office", "school") else "office",
                        building_id=f"variant_{v['variant']}")
    tick("step04_host_table")

    # guests: a sample of the base building's step 07 candidates
    nb_src = PIPELINE / inp["match_dir"]
    if not (nb_src / "demand_hourly.csv").exists():
        nb_src = nb_src.with_name(nb_src.name.removesuffix("_legal"))
    nb_dir = work / "neighbours"
    nb_dir.mkdir()
    with open(nb_src / "shortlist.csv", newline="", encoding="utf-8") as f:
        sl = list(csv.DictReader(f))
        sl_fields = list(sl[0].keys()) if sl else []
    grng = random.Random(v["guest_seed"])
    picked = grng.sample(sl, min(v["n_guests"], len(sl)))
    ids = {r["building_id"] for r in picked}
    with open(nb_dir / "shortlist.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=sl_fields or ["building_id"])
        w.writeheader()
        w.writerows(picked)
    with open(nb_src / "demand_hourly.csv", newline="", encoding="utf-8") as fi, \
            open(nb_dir / "demand_hourly.csv", "w", newline="", encoding="utf-8") as fo:
        head = fi.readline()
        fo.write(head)
        for line in fi:
            if line.split(",", 1)[0] in ids:
                fo.write(line)
    geo = nb_src / "candidate_buildings.geojson"
    if geo.exists():
        g = _load(geo)
        g["features"] = [ft for ft in g["features"] if ft["properties"].get("building_id") in ids]
        (nb_dir / "candidate_buildings.geojson").write_text(json.dumps(g), encoding="utf-8")
    tick("guests")

    sharing_dir = work / "sharing"
    _call_main(fixed_shares, ["--host-dir", host_dir, "--neighbours-dir", nb_dir, "--prices-dir", PIPELINE / inp["prices_dir"],
                              "--rule", "host_first", "--out", sharing_dir])
    tick("step07_fixed_shares")

    kwp = round(float(base["kwp"]) * v["scale"], 2)
    roi_dir = work / "roi"
    argv = ["--host-dir", host_dir, "--prices-dir", PIPELINE / inp["prices_dir"], "--kwp", kwp,
            "--match-dir", nb_dir, "--sharing-dir", sharing_dir, "--connection", "legal", "--out", roi_dir]
    if inp.get("battery_dir") and (PIPELINE / inp["battery_dir"] / "battery_sizing.json").exists():
        argv += ["--battery-dir", PIPELINE / inp["battery_dir"]]
    _call_main(roi_step, argv)
    tick("step08_roi")

    r = _load(roi_dir / "roi_summary.json")
    used, host_used, guest_demand = _sharing_totals(sharing_dir, "legal")
    gen = float(hs["generation_kwh"])
    opts = r.get("options") or {}
    a, bb = opts.get("A") or {}, opts.get("B") or {}
    guests = r.get("guests") or []
    row = {
        "run": f"variant_{v['variant']:05d}", "building_id": f"variant_{v['variant']:05d}",
        "base_building": v["building"], "source": "variant", "kind": v["kind"],
        "layout": base["layout"], "panel_wp": base["panel_wp"], "roof_part": base["roof_part"],
        "usable_m2": round(float(base["usable_m2"]) * v["scale"], 1),   # ASSUMPTION: roof area scales with the PV
        "panels": round(float(base["panels"]) * v["scale"]), "kwp": kwp, "yearly_kwh": round(gen),
        "kwh_per_kwp": round(gen / kwp, 1) if kwp else None, "roof_source": base["roof_source"],
        "azimuth_deg": base["azimuth_deg"], "layout_kind": base["layout_kind"], "floor_m2": v["floor_m2"],
        "host_demand_kwh": hs["host_demand_kwh"], "demand_ratio": round(hs["host_demand_kwh"] / gen, 4) if gen else None,
        "weekend": v["weekend"], "demand_case": v["demand_case"], "route": "legal",
        "n_guests": len(guests), **_guest_counts(guests), "guest_demand_kwh": round(guest_demand),
        "self_use_share": round(hs["self_consumed_kwh"] / gen, 4) if gen else None,
        "surplus_kwh": hs["surplus_kwh"], "shared_kwh": round(used - host_used), "grid_kwh": round(gen - used),
        "recommended": r.get("recommended"),
        "npv_a": a.get("npv_eur"), "npv_b": bb.get("npv_eur"),
        "payback_a": a.get("simple_payback_y"), "payback_b": bb.get("simple_payback_y"),
        "variant": v["variant"], "pv_scale": v["scale"], "base_run": base["run"], "shape_from": v["shape_tag"],
        "seconds": round(time.perf_counter() - t0, 3),
    }
    shutil.rmtree(work, ignore_errors=True)
    tick("cleanup")
    return row


def _saved(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return list(csv.DictReader(open(path, encoding="utf-8")))


def _save(rows, path: Path):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=VARIANT_FIELDS)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--max-variants", type=int, default=2000)
    ap.add_argument("--max-hours", type=float, default=4.0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=str(OUT_DIR / "variants.csv"))
    ap.add_argument("--timing", action="store_true", help="print the seconds spent per step")
    args = ap.parse_args(argv)

    os.chdir(PIPELINE)      # the steps resolve data/ paths from the Pipeline folder
    out = Path(args.out)
    pool = Pool()
    rng = random.Random(args.seed)
    plan = [draw(pool, rng, i) for i in range(args.max_variants)]   # same seed -> same plan, so restarts line up
    rows = _saved(out)
    done = {int(r["variant"]) for r in rows}
    deadline = time.time() + args.max_hours * 3600
    timings, failed, made = {}, [], 0
    for v in plan:
        if v["variant"] in done:
            continue
        if time.time() > deadline:
            print("max hours reached: stopping")
            break
        try:
            rows.append(build(pool, v, timings))
            made += 1
            print(f"variant {v['variant']}: {rows[-1]['seconds']:.2f} s ({v['building']} x{v['scale']}, "
                  f"{v['kind']} {v['floor_m2']} m2, {v['n_guests']} guests)")
        except Exception as e:  # noqa: BLE001 - log and carry on
            failed.append((v["variant"], f"{type(e).__name__}: {e}"))
            print(f"variant {v['variant']} failed: {failed[-1][1]}")
        if made and made % 100 == 0:
            _save(rows, out)
    _save(rows, out)
    print(f"{made} new variants, {len(rows)} saved -> {out}; {len(failed)} failed")
    if args.timing and made:
        for k, s in timings.items():
            print(f"  {k:22s} {s / made:.3f} s per variant")
    return rows, failed, timings, made


if __name__ == "__main__":
    main()
