"""Run the extra real buildings (surrogate/extra_properties.json) through the full pipeline, one at a time.

    py -m surrogate.run_extra [--only esc_fluvia ...] [--max-minutes 90]

Each building is one `py run_all_properties.py --config surrogate/extra_properties.json --all-layouts --only <id>`
(the same grid as the studied buildings). A building still running after --max-minutes is stopped and logged, and the
next one starts. Minutes and results go to data/surrogate/extra_runs.json; the runner's own record is
data/run_all/status.json and data/run_all/<id>/log.txt.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time

from surrogate.collect_runs import DATA, PIPELINE

CONFIG = PIPELINE / "surrogate" / "extra_properties.json"
OUT = DATA / "surrogate" / "extra_runs.json"
MAX_MINUTES = 90


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", nargs="+")
    ap.add_argument("--max-minutes", type=float, default=MAX_MINUTES)
    a = ap.parse_args(argv)
    ids = [p["id"] for p in json.loads(CONFIG.read_text(encoding="utf-8"))["properties"]]
    if a.only:
        ids = [i for i in ids if i in a.only]
    done = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    for pid in ids:
        if done.get(pid, {}).get("result") == "ok":
            print(f"{pid}: already done", flush=True)
            continue
        t0 = time.time()
        logf = DATA / "surrogate" / f"_extra_{pid}.log"
        with open(logf, "w", encoding="utf-8") as f:
            p = subprocess.Popen([sys.executable, "-u", "run_all_properties.py", "--config", str(CONFIG), "--all-layouts",
                                  "--only", pid], cwd=PIPELINE, stdout=f, stderr=subprocess.STDOUT)
            try:
                code = p.wait(timeout=a.max_minutes * 60)
                result = "ok" if code == 0 else f"runner exit code {code}"
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
                result = f"stopped after {a.max_minutes:g} min"
        status = json.loads((DATA / "run_all" / "status.json").read_text(encoding="utf-8")).get(pid, {})
        if result == "ok" and status.get("status") != "done":
            result = f"pipeline: {status.get('status')} - {status.get('pending') or status.get('error') or ''}"[:300]
        done[pid] = {"minutes": round((time.time() - t0) / 60, 1), "result": result,
                     "pipeline_status": status.get("status"), "pending": status.get("pending"),
                     "kwp": status.get("kwp"), "roof_source": status.get("roof_source")}
        OUT.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"{pid}: {result} in {done[pid]['minutes']} min", flush=True)
    return done


if __name__ == "__main__":
    main()
