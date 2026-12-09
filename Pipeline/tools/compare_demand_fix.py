"""Before / after table for the part E demand fix (8 Dec 2026): the website numbers that the partners' demand moves.

    python Pipeline/tools/compare_demand_fix.py                     (from the repository root, after the rerun)
    python Pipeline/tools/compare_demand_fix.py --before 2346539e   (the commit to compare with; this is the default)

For each worked example (UI/data/<property>_case.json), on the website's default view (closed at weekends, main layout),
for the low / base / high scenarios:
  - the top 5 partners of the hourly route: yearly kWh and the solar each adds, before -> after;
  - the default number of partners and the solar used / sent to the grid;
  - each option's NPV (A = panels only, B = with neighbours, C = with a battery) on the hourly route ("legal_hourly")
    and on the fixed-share route ("legal"), and the recommended option.
Writes the same to Pipeline/data/diagnostics/demand_fix_before_after.md, to send to the team.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROPERTIES = ("esc_pereiv", "esc_bogatell", "p180", "a160")
OUT = ROOT / "Pipeline" / "data" / "diagnostics" / "demand_fix_before_after.md"


def load(prop, ref=None):
    path = f"UI/data/{prop}_case.json"
    if ref:
        text = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", check=True).stdout
    else:
        text = (ROOT / path).read_text(encoding="utf-8")
    return json.loads(text)


def num(x):
    return "-" if x is None else f"{round(x):,}"


def arrow(a, b):
    return num(a) if a == b else f"{num(a)} -> {num(b)}"


def route(case, scenario, name):
    r = (case["scenarios"].get(scenario, {}).get("roi") or {}).get(name) or {}
    npv = {k: v.get("npv_eur") for k, v in (r.get("options") or {}).items()}
    return npv, r.get("recommended"), r.get("recommendation")


def compare(prop, before, after, scenario):
    lines = [f"### {prop}, {scenario}"]
    sb, sa = before["scenarios"].get(scenario, {}), after["scenarios"].get(scenario, {})
    cb = (sb.get("agreed_hourly") or {}).get("community") or {}
    ca = (sa.get("agreed_hourly") or {}).get("community") or {}
    lines.append(f"Default partners: {arrow(cb.get('default_n'), ca.get('default_n'))}. "
                 f"Solar used: {arrow((sb.get('agreed_hourly') or {}).get('used_kwh'), (sa.get('agreed_hourly') or {}).get('used_kwh'))} kWh; "
                 f"to the grid: {arrow((sb.get('agreed_hourly') or {}).get('to_grid_kwh'), (sa.get('agreed_hourly') or {}).get('to_grid_kwh'))} kWh.")
    lines.append("")
    lines.append("| rank | before: partner, use, kWh a year, adds | after: partner, use, kWh a year, adds |")
    lines.append("|---|---|---|")
    rb, ra = cb.get("ranking") or [], ca.get("ranking") or []
    for i in range(max(len(rb[:5]), len(ra[:5]))):
        cell = lambda r: (f"{r['building_id']}, {r.get('use_type')}, {num(r.get('demand_kwh'))}, "
                          f"{num(r.get('added_kwh'))}") if r else "-"
        lines.append(f"| {i + 1} | {cell(rb[i] if i < len(rb) else None)} | {cell(ra[i] if i < len(ra) else None)} |")
    lines.append("")
    for name in ("legal_hourly", "legal"):
        nb, recb, textb = route(before, scenario, name)
        na, reca, texta = route(after, scenario, name)
        opts = ", ".join(f"{k} {arrow(nb.get(k), na.get(k))}" for k in sorted(set(nb) | set(na)))
        lines.append(f"- {name}: NPV EUR {opts}; recommended {recb} -> {reca}" if recb != reca else
                     f"- {name}: NPV EUR {opts}; recommended {reca} (same)")
        if textb != texta:
            lines.append(f"  - before: {textb}")
            lines.append(f"  - after: {texta}")
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--before", default="2346539e", help="git commit with the old case files (default: main before part E)")
    ap.add_argument("--properties", nargs="+", default=list(PROPERTIES))
    ap.add_argument("--scenarios", nargs="+", default=["base", "low", "high"])
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    lines = [f"# Part E demand fix: website numbers before ({a.before}) and after (working tree)", ""]
    for prop in a.properties:
        before, after = load(prop, a.before), load(prop)
        for s in a.scenarios:
            lines += compare(prop, before, after, s) + [""]
    text = "\n".join(lines)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
