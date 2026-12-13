"""Step 09: refresh only the "match" block of site_data.json (the Research page's "Which neighbours should share?").

    py -m step09_publish_report.refresh_match --name cep9

It reads data/match/<name>_wired and <name>_legal/match_summary.json, the files export_site_data reads with
--match-dir, and leaves every other field of site_data.json as it is. 12 Dec 2026: CEP9's match was rerun on the
East-West run on the real 108 panels (data/host/cep9, 72,398 kWh a year) with the 27 Nov flags (reach 2,000 m,
examples/cep9_members.csv); the step 07 CLI now caps the reach at 100 m, so optimise.run was called directly.
Then run `py -m step09_publish_report.cep9_real_blocks`, which adds the display fields (kind_label, kind_note).
"""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
WEB = HERE.parent / "UI" / "data"


def read_match(match_dir, name):
    """{"wired": match_summary, "legal": match_summary}, as export_site_data builds it (missing modes left out)."""
    match = {}
    for mode in ("wired", "legal"):
        mp = Path(match_dir) / f"{name}_{mode}" / "match_summary.json"
        if mp.exists():
            match[mode] = json.loads(mp.read_text(encoding="utf-8"))
    return match


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--name", default="cep9")
    ap.add_argument("--match-dir", default=str(HERE / "data" / "match"))
    ap.add_argument("--site", default=str(WEB / "site_data.json"))
    args = ap.parse_args(argv)
    site_path = Path(args.site)
    site = json.loads(site_path.read_text(encoding="utf-8"))
    match = read_match(args.match_dir, args.name)
    if not match:
        ap.error(f"no match_summary.json under {args.match_dir}/{args.name}_wired or _legal")
    site["match"] = match
    site_path.write_text(json.dumps(site, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for mode, m in match.items():
        print(f"{mode}: {m['generated_kwh']:,} kWh, best group used {m['best']['used_share']:.1%}, "
              f"owner EUR {m['best']['owner_eur']:,}/yr")


if __name__ == "__main__":
    main()
