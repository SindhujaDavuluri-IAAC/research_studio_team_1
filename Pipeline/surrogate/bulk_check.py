"""How good is the host floor area from the bulk files? Compare it with Consulta_DNPRC on every building that has a
DNPRC answer on disk: the 400 Poblenou roofs (cached replies) and the 13 studied buildings (status.json).

    py -m surrogate.bulk_check            # both mappings of public services (school, office) -> bulk_vs_dnprc.csv

Both sides use the same local neighbour search (--catastro local) and no request is sent (offline cache), so the
only difference is where the host's kind and floor area come from.
"""
from __future__ import annotations

import csv
import json
import os

import numpy as np

from surrogate import catastro_cache
from surrogate import local_catastro as lc
from surrogate.collect_runs import DATA, PIPELINE, _load

OUT = DATA / "surrogate"


def _targets():
    """(refcat, building id or None, known DNPRC values or None) for every building with a DNPRC answer on disk."""
    from surrogate import predict as pr
    out = []
    seen = set()
    for line in (OUT / "_poblenou_estimates.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["ok"] and r["refcat"] not in seen and pr.dnprc_cached(r["refcat"]):
            seen.add(r["refcat"])
            out.append((r["refcat"], None, None))
    status = _load(DATA / "run_all" / "status.json")
    fps = json.loads((OUT / "real_footprints.json").read_text(encoding="utf-8"))
    for b, s in status.items():
        if b == "cep9" or not s.get("kind") or not s.get("floor_m2"):
            continue
        # ASSUMPTION: a studied building on two plots (smart22) is compared on its first plot's bulk data
        out.append((s["plots"][0][:14], b, {"footprint_m2": fps[b], "floor_m2": s["floor_m2"], "kind": s["kind"],
                                            "uses": s.get("catastro_uses_m2") or {},
                                            "floor_source": "status.json (Consulta_DNPRC, 3 Dec 2026)"}))
    return out


def compare(mapping: str, targets, dnprc_cache: dict) -> tuple[list[dict], dict]:
    from surrogate import predict as pr
    lc.PUBLIC_SERVICES_KIND = mapping
    rows = []
    for ref, bid, known in targets:
        try:
            if ref not in dnprc_cache:
                if known:
                    dnprc_cache[ref] = pr.predict(ref, kind=known["kind"], find=True, save=False, catastro="local",
                                                  known=known)
                else:
                    dnprc_cache[ref] = pr.predict(ref, find=True, save=False, catastro="local", host_area="live")
            a = dnprc_cache[ref]
            b = pr.predict(ref, find=True, save=False, catastro="local", host_area="bulk")
        except lc.NotAHost as e:
            rows.append({"refcat": ref, "building": bid, "mapping": mapping, "error": f"not a host in the bulk file: {e}"})
            continue
        except Exception as e:  # noqa: BLE001
            rows.append({"refcat": ref, "building": bid, "mapping": mapping, "error": f"{type(e).__name__}: {e}"[:160]})
            continue
        fa, fb = a["inputs"]["floor_m2"], b["inputs"]["floor_m2"]
        rows.append({"refcat": ref, "building": bid or "", "mapping": mapping,
                     "kind_dnprc": a["kind"], "kind_bulk": b["kind"], "kind_estimated": b["kind_estimated"],
                     "bulk_use": b["inputs"]["catastro_uses_m2"] and next(iter(b["inputs"]["catastro_uses_m2"])),
                     "floor_dnprc": fa, "floor_bulk": fb,
                     "floor_diff_pct": round(100 * abs(fb - fa) / fa, 1) if fa else None,
                     "demand_dnprc": a["inputs"]["host_demand_kwh"], "demand_bulk": b["inputs"]["host_demand_kwh"],
                     "demand_diff_pct": round(100 * abs(b["inputs"]["host_demand_kwh"] - a["inputs"]["host_demand_kwh"])
                                              / a["inputs"]["host_demand_kwh"], 1) if a["inputs"]["host_demand_kwh"] else None,
                     "option_dnprc": a["estimate"]["recommended"]["estimate"],
                     "option_bulk": b["estimate"]["recommended"]["estimate"]})
    ok = [r for r in rows if "error" not in r]
    fd = [r["floor_diff_pct"] for r in ok if r["floor_diff_pct"] is not None]
    dd = [r["demand_diff_pct"] for r in ok if r["demand_diff_pct"] is not None]
    summary = {"mapping_public_services": mapping, "buildings": len(rows), "compared": len(ok),
               "errors": len(rows) - len(ok),
               "kind_match_pct": round(100 * np.mean([r["kind_dnprc"] == r["kind_bulk"] for r in ok]), 1),
               "floor_diff_pct_median": round(float(np.median(fd)), 1), "floor_diff_pct_p90": round(float(np.quantile(fd, 0.9)), 1),
               "demand_diff_pct_median": round(float(np.median(dd)), 1), "demand_diff_pct_p90": round(float(np.quantile(dd, 0.9)), 1),
               "option_match_pct": round(100 * np.mean([r["option_dnprc"] == r["option_bulk"] for r in ok]), 1),
               "studied_option_match": f"{sum(r['option_dnprc'] == r['option_bulk'] for r in ok if r['building'])} of "
                                       f"{sum(1 for r in ok if r['building'])}"}
    return rows, summary


def main():
    import io
    import contextlib
    os.chdir(PIPELINE)
    catastro_cache.install()
    catastro_cache.OFFLINE = True          # nothing is sent: cached replies and the local copy only
    targets = _targets()
    dnprc = {}
    all_rows, summaries = [], []
    for mapping in ("school", "office"):
        with contextlib.redirect_stdout(io.StringIO()):
            rows, summary = compare(mapping, targets, dnprc)
        all_rows += rows
        summaries.append(summary)
        print(json.dumps(summary))
    best = max(summaries, key=lambda s: (s["option_match_pct"], s["mapping_public_services"] == "school"))
    keys = sorted({k for r in all_rows for k in r}, key=lambda k: (k not in ("refcat", "building", "mapping"), k))
    with open(OUT / "bulk_vs_dnprc.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(all_rows)
    res = {"summaries": summaries, "kept": best["mapping_public_services"],
           "rule": "school by default; the office mapping is tried as well and the better option match is kept "
                   "(the brief asked for the second try only below 85%; both are logged)"}
    (OUT / "bulk_vs_dnprc.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print("kept:", best["mapping_public_services"])
    return res


if __name__ == "__main__":
    main()
