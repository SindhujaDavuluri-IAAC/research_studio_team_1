"""Fetch and cache the Catastro replies Part B (surrogate.poblenou estimate) still needs, without estimating anything.

    py -m surrogate.prefetch_catastro --half b [--max-hours 3] [--zip]

Reads data/surrogate/prefetch_todo.csv (the Poblenou buildings Part B had not estimated yet, in Part B's order, split
into halves a and b). For each row of the chosen half it runs Part B's own per-building function (poblenou._one:
predict --find-guests and the address lookup), so it makes exactly the requests Part B makes, through the same file
cache (surrogate.catastro_cache: data/surrogate/catastro_cache/<sha1>.txt). Replies already cached are not asked again.

On Catastro's hourly limit it waits 5 minutes and tries the same building again, and gives up after --max-hours.
--zip writes data/surrogate/catastro_cache_<half>.zip with only the files this run fetched; unzip it into
data/surrogate/catastro_cache/ on the machine that runs Part B.

Do not run it on the same machine as a running Part B: both write data/surrogate/catastro_cache.json.
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import time
import zipfile

from surrogate import catastro_cache
from surrogate.collect_runs import PIPELINE

OUT = PIPELINE / "data" / "surrogate"
TODO = OUT / "prefetch_todo.csv"
WAIT_S = 300


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--half", required=True, choices=["a", "b"])
    ap.add_argument("--max-hours", type=float, default=3.0)
    ap.add_argument("--zip", action="store_true", help="write catastro_cache_<half>.zip with only the fetched files")
    a = ap.parse_args(argv)
    os.chdir(PIPELINE)
    sys.stdout.reconfigure(line_buffering=True)
    from surrogate import poblenou
    from surrogate import predict as pr
    catastro_cache.install()
    rows = [r for r in csv.DictReader(open(TODO, encoding="utf-8")) if r["half"] == a.half]
    t0 = time.time()
    deadline = t0 + a.max_hours * 3600
    done = failed = 0
    stopped = False
    for i, r in enumerate(rows, 1):
        while True:
            rec = poblenou._one(pr, {"refcat": r["refcat"]})
            if rec["ok"] or not rec["error"].startswith("LimitReached"):
                break
            if time.time() + WAIT_S > deadline:
                stopped = True
                break
            print(f"Catastro hourly limit at {r['refcat']}: waiting 5 min "
                  f"({(deadline - time.time()) / 60:.0f} min left)")
            time.sleep(WAIT_S)
        if stopped:
            print(f"--max-hours reached at row {i} of {len(rows)}: stopping")
            break
        done += rec["ok"]
        if not rec["ok"]:
            failed += 1
            print(f"  {r['refcat']}: {rec['error']} (not a Catastro limit; Part B will log it too)")
        if i % 10 == 0 or i == len(rows):
            print(f"{i}/{len(rows)} buildings, {catastro_cache.stats['fetched']} fetched, "
                  f"{catastro_cache.stats['hits']} already cached, {time.time() - t0:.0f} s")
    print(f"half {a.half}: {done} buildings complete, {failed} failed for another reason, "
          f"{len(catastro_cache.written)} files fetched")
    if a.zip:
        z = OUT / f"catastro_cache_{a.half}.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
            for p in catastro_cache.written:
                f.write(p, p.name)
        print(f"-> {z} ({len(catastro_cache.written)} files; unzip into {catastro_cache.CACHE})")


if __name__ == "__main__":
    main()
