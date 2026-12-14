"""Step 1 of the surrogate: one row per finished pipeline run already on disk.

Reads data/roi/*/roi_summary.json plus the host, sharing, pv and run_all files each
run points to, and writes data/surrogate/real_runs.csv.

    py -m surrogate.collect_runs
"""
from __future__ import annotations

import argparse
import collections
import csv
import glob
import json
import os
import re
from pathlib import Path

PIPELINE = Path(__file__).resolve().parents[1]
DATA = PIPELINE / "data"
OUT_DIR = DATA / "surrogate"

# Folder names look like: a160__420_max_south__closed_base_legal_hourly
NAME_RE = re.compile(
    r"^(?P<building>[a-z0-9_]+?)"
    r"(?:__(?P<layout>\d{3}_(?:max|neat))(?P<south>_south)?)?"
    r"(?P<closed>__closed)?"
    r"_(?P<demand>low|base|high)"
    r"_(?P<route>legal_hourly|legal_fee0|legal|wired)$"
)

# CEP9's split is fixed by the real community, so it says nothing about the rules.
SKIP_BUILDINGS = {"cep9"}
# Only the three routes the task names; *_legal_fee0 is a fee sensitivity run.
ROUTES = {"legal", "legal_hourly", "wired"}

# Guest use types seen in step 07 (a "home" entry groups several dwellings via "count").
GUEST_KINDS = ["office", "shop", "school", "home", "other"]

FIELDS = [
    # identity
    "run", "building_id", "base_building", "source",
    # features
    "kind", "layout", "panel_wp", "roof_part", "usable_m2", "panels", "kwp",
    "yearly_kwh", "kwh_per_kwp", "roof_source", "azimuth_deg", "layout_kind",
    "floor_m2", "host_demand_kwh", "demand_ratio", "weekend", "demand_case",
    "route", "n_guests", "guest_members",
    *[f"guests_{k}" for k in GUEST_KINDS],
    "guest_demand_kwh",
    # targets
    "self_use_share", "surplus_kwh", "shared_kwh", "grid_kwh", "recommended",
    "npv_a", "npv_b", "payback_a", "payback_b",
]


def _load(path: Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _yield_variants(building: str) -> list[dict]:
    """Every layout variant in data/pv/<building>*_yield.json, tagged with its file."""
    out = []
    for p in sorted(glob.glob(str(DATA / "pv" / f"{building}_*yield.json"))):
        try:
            y = _load(Path(p))
        except Exception:
            continue
        south = "_south" in os.path.basename(p)
        for v in y.get("variants") or []:
            out.append({**v, "_south": south, "_file": os.path.basename(p)})
    return out


def _match_variant(variants, kwp, panel_wp, south):
    """The yield variant with this kWp (and panel size / roof part when known)."""
    best, best_err = None, None
    for v in variants:
        if panel_wp and int(_num(v.get("panel_wp")) or 0) != panel_wp:
            continue
        if south is not None and v["_south"] != south:
            continue
        err = abs((_num(v.get("kwp")) or 0) - kwp)
        if best_err is None or err < best_err:
            best, best_err = v, err
    if best is not None and best_err <= 0.05 * max(kwp, 1):
        return best
    return None


def _guest_counts(guests: list[dict]) -> dict:
    """Guest buildings per use type, plus members (dwellings in a home block count each)."""
    c = collections.Counter()
    for g in guests or []:
        k = (g.get("use_type") or "other").lower()
        c[k if k in GUEST_KINDS else "other"] += 1
    out = {f"guests_{k}": c.get(k, 0) for k in GUEST_KINDS}
    out["guest_members"] = sum(int(g.get("count") or 1) for g in guests or [])
    return out


def _sharing_totals(sharing_dir: Path, route: str):
    """(used_by_buildings, host_used, guest_demand) from the route's sharing summary."""
    if route == "wired":
        s = _load(sharing_dir / "battery_agent_summary.json")
        w = s["price_years"]["typical"]["without_battery"]
        per = w["per_building"]
        h = per.get("host", {})
        host_used = (_num(h.get("from_roof_kwh")) or 0) + (_num(h.get("from_battery_kwh")) or 0)
    else:
        s = _load(sharing_dir / "fixed_share_summary.json")
        w = s["price_years"]["typical"]["without_battery"]
        per = w["per_building"]
        host_used = _num(per.get("host", {}).get("used_kwh")) or 0
    guest_demand = sum(_num(v.get("use_kwh")) or 0 for k, v in per.items() if k != "host")
    return _num(w["used_by_buildings_kwh"]), host_used, guest_demand


def collect(verbose: bool = True):
    status = _load(DATA / "run_all" / "status.json")
    variants_cache: dict[str, list] = {}
    rows, failed, skipped = [], [], collections.Counter()

    for folder in sorted(os.listdir(DATA / "roi")):
        if folder.split("_")[0] in SKIP_BUILDINGS:
            skipped["cep9 (fixed split)"] += 1
            continue
        m = NAME_RE.match(folder)
        if not m:
            skipped["name not understood"] += 1
            failed.append((folder, "name not understood"))
            continue
        b = m["building"]
        if m["route"] not in ROUTES:
            skipped[f"route {m['route']}"] += 1
            continue
        try:
            roi = _load(DATA / "roi" / folder / "roi_summary.json")
            st = status.get(b) or {}
            inp = roi.get("inputs") or {}
            host = _load(PIPELINE / inp["host_dir"] / "host_summary.json")
            used, host_used, guest_demand = _sharing_totals(PIPELINE / inp["sharing_dir"], m["route"])

            layout = m["layout"] or st.get("main_layout")
            panel_wp = int(layout.split("_")[0]) if layout else None
            kwp = _num(roi.get("kwp"))
            gen = _num(roi["host"]["generation_kwh"])
            if b not in variants_cache:
                variants_cache[b] = _yield_variants(b)
            v = _match_variant(variants_cache[b], kwp, panel_wp, bool(m["south"]))
            panels = int(_num(v["panels"])) if v else round(kwp * 1000 / panel_wp) if panel_wp else None
            demand = _num(host.get("host_demand_kwh"))
            opts = roi.get("options") or {}
            a, bb = opts.get("A") or {}, opts.get("B") or {}
            guests = roi.get("guests") or []

            row = {
                "run": folder,
                "building_id": b,
                "base_building": b,
                "source": "real",
                "kind": st.get("kind"),
                "layout": layout,
                "panel_wp": panel_wp,
                "roof_part": "south" if m["south"] else "main",
                # usable m2 is stored per building, not per roof part (south runs share it).
                "usable_m2": st.get("usable_m2"),
                "panels": panels,
                "kwp": kwp,
                "yearly_kwh": gen,
                "kwh_per_kwp": round(gen / kwp, 1) if kwp else None,
                "roof_source": roi.get("roof_source") or host.get("roof_source") or st.get("roof_source"),
                "azimuth_deg": _num(v.get("azimuth_deg")) if v else None,
                "layout_kind": v.get("layout_kind") if v else None,
                "floor_m2": st.get("floor_m2"),
                "host_demand_kwh": demand,
                "demand_ratio": round(demand / gen, 4) if gen else None,
                "weekend": "closed" if m["closed"] else "open",
                "demand_case": m["demand"],
                "route": m["route"],
                "n_guests": len(guests or []),
                **_guest_counts(guests),
                "guest_demand_kwh": round(guest_demand),
                "self_use_share": round(_num(roi["host"]["self_consumed_kwh"]) / gen, 4) if gen else None,
                "surplus_kwh": _num(roi["host"]["surplus_kwh"]),
                "shared_kwh": round(used - host_used),
                "grid_kwh": round(gen - used),
                "recommended": roi.get("recommended"),
                "npv_a": _num(a.get("npv_eur")),
                "npv_b": _num(bb.get("npv_eur")),
                "payback_a": _num(a.get("simple_payback_y")),
                "payback_b": _num(bb.get("simple_payback_y")),
            }
            rows.append(row)
        except Exception as e:  # noqa: BLE001 - report and carry on
            failed.append((folder, f"{type(e).__name__}: {e}"))

    return rows, failed, skipped


def write(rows, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(OUT_DIR / "real_runs.csv"))
    args = ap.parse_args(argv)

    rows, failed, skipped = collect()
    write(rows, Path(args.out))

    per = collections.Counter(r["building_id"] for r in rows)
    print(f"{len(rows)} rows -> {args.out}")
    for b, n in sorted(per.items()):
        print(f"  {b:16s} {n}")
    print("skipped:", dict(skipped))
    print(f"could not read: {len(failed)}")
    for f, why in failed:
        print(f"  {f}: {why}")
    missing_az = sum(1 for r in rows if r["azimuth_deg"] is None)
    print(f"rows without a matched yield variant (azimuth blank): {missing_az}")
    return rows, failed, skipped


if __name__ == "__main__":
    main()
