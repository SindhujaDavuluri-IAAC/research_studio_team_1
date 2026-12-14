"""Re-estimate the Poblenou roofs with the current models, offline (no Catastro request).

    py -m surrogate.refresh_estimates          rewrites data/surrogate/_poblenou_estimates.jsonl (the old one is kept
                                               as _poblenou_estimates_prev.jsonl), then run: py -m surrogate.poblenou write

Each roof is estimated from the same data it had before: the same neighbour search (live replies from the cache, or
the local bulk copy) and the host floor area from the cached Consulta_DNPRC reply when there is one (host_area auto).
The roofs whose neighbours were estimated, not searched, are estimated the same way again. Only the models change.
The Barcelona file is refreshed by moving _bcn_estimates.jsonl aside and running: py -m surrogate.bcn estimate
"""
import json
import os
import time
import traceback

from surrogate import catastro_cache
from surrogate.bcn import no_network
from surrogate.poblenou import ESTIMATES, KIND_FROM_INSPIRE, PIPELINE

PREV = ESTIMATES.with_name("_poblenou_estimates_prev.jsonl")
FLOOR_SOURCE = ("covered floor = Catastro building parts' footprint x floors above ground, from the Part B building "
                "search (no new request); kind from the INSPIRE use (ASSUMPTION)")   # as in poblenou.estimate_without_search


def _latest() -> list[dict]:
    done = {}
    for line in ESTIMATES.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["ok"] or r["refcat"] not in done:
            done[r["refcat"]] = r
    return list(done.values())


def refresh() -> dict:
    from run_all_properties import covered_floor
    from surrogate import predict as pr
    os.chdir(PIPELINE)
    catastro_cache.install()
    catastro_cache.OFFLINE = True
    recs = _latest()
    os.replace(ESTIMATES, PREV)
    t_all, n_ok, failed = time.time(), 0, []
    with no_network(), open(ESTIMATES, "w", encoding="utf-8") as f:
        for r in recs:
            if not r["ok"]:
                f.write(json.dumps(r, ensure_ascii=False, default=float) + "\n")
                continue
            t0 = time.time()
            new = dict(r)
            missed = catastro_cache.stats.get("missed", 0)
            try:
                if r.get("guests_estimated"):
                    c = r["candidate"]
                    res = pr.predict(c["refcat"], kind=KIND_FROM_INSPIRE[c["catastro_use"]], find=False, save=False,
                                     known={"footprint_m2": c["footprint_m2"], "floor_m2": covered_floor([c["refcat"]]),
                                            "uses": {}, "floor_source": FLOOR_SOURCE})
                    res["assumptions"]["guests"] = r["result"]["assumptions"].get("guests")
                else:
                    res = pr.predict(r["refcat"], find=True, save=False, catastro=r.get("catastro", "live"),
                                     host_area="auto")
                if catastro_cache.stats.get("missed", 0) > missed:
                    raise catastro_cache.CacheMiss("a Catastro reply is not in the cache")
                new["result"] = res
                n_ok += 1
            except Exception as e:  # noqa: BLE001 - keep the old estimate, log why
                new["refresh_error"] = f"{type(e).__name__}: {str(e)[:200]}"
                new["trace"] = traceback.format_exc()[-600:]
                failed.append((r["refcat"], new["refresh_error"]))
            new["seconds"] = round(time.time() - t0, 2)
            f.write(json.dumps(new, ensure_ascii=False, default=float) + "\n")
    out = {"refreshed": n_ok, "failed": failed, "seconds": round(time.time() - t_all, 1), "cache": dict(catastro_cache.stats)}
    print(json.dumps(out, default=str))
    return out


if __name__ == "__main__":
    refresh()
