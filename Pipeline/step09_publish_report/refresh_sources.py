"""Step 09: refresh only the "sources" block of site_data.json from Project Notes/references/SOURCES.md.

    py -m step09_publish_report.refresh_sources

The same reader the full export uses (export_site_data.read_sources); every other field stays as it is. Then run
`py -m step09_publish_report.cep9_real_blocks`, which rewrites the CEP9 rows it owns (12 Dec 2026).
"""
import argparse
import json
from pathlib import Path

from .export_site_data import read_sources

HERE = Path(__file__).resolve().parents[1]
SOURCES = HERE.parent / "Project Notes" / "references" / "SOURCES.md"
SITE = HERE.parent / "UI" / "data" / "site_data.json"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sources", default=str(SOURCES))
    ap.add_argument("--site", default=str(SITE))
    args = ap.parse_args(argv)
    site_path = Path(args.site)
    site = json.loads(site_path.read_text(encoding="utf-8"))
    old = sum(len(s["rows"]) for s in site.get("sources", []))
    site["sources"] = read_sources(args.sources)
    new = sum(len(s["rows"]) for s in site["sources"])
    site_path.write_text(json.dumps(site, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"sources: {len(site['sources'])} sections, {old} -> {new} rows")


if __name__ == "__main__":
    main()
