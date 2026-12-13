"""Step 09: mark the worked examples on the website (team decision, Breno, 4 Dec 2026).

    py -m step09_publish_report.showcase

The tool's worked examples are the buildings with "showcase": true in examples/properties.json (CEP9, Escola Pere IV,
Escola Bogatell, P180, A160, CEM Bogatell, CEM Mar Bella, Incubadora 165). Every other building stays on the map, labelled "Screening only, not a worked
example". This adds two NEW fields to each entry of UI/data/buildings.json and UI/data/candidate_offices.json and
changes nothing else (the website is being edited in parallel: no field is renamed or removed):

  showcase       true / false
  example_label  "Worked example", "Actual case study" (CEP9, real_case) or "Screening only, not a worked example"
  south_money    true / false: "south_money": true in properties.json = the website also shows South on the Sharing
                 and Investment tabs (CEM Bogatell, Breno, 13 Dec 2026); false = South is a roof-tab what-if only
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
CONFIG = HERE / "examples" / "properties.json"
WEB = HERE.parent / "UI" / "data"
SHOWCASE_LABEL = "Worked example"
SCREENING_LABEL = "Screening only, not a worked example"
ACTUAL_LABEL = "Actual case study"          # CEP9, "real_case": true (Breno, 6 Dec 2026)


def showcase_ids(config=CONFIG):
    props = json.loads(Path(config).read_text(encoding="utf-8"))["properties"]
    return [p["id"] for p in props if p.get("showcase")]


def real_ids(config=CONFIG):
    props = json.loads(Path(config).read_text(encoding="utf-8"))["properties"]
    return [p["id"] for p in props if p.get("real_case")]


def south_money_ids(config=CONFIG):
    props = json.loads(Path(config).read_text(encoding="utf-8"))["properties"]
    return [p["id"] for p in props if p.get("south_money")]


def mark(entries, ids, real=(), south=()):
    """Add showcase / example_label / south_money to each building entry (in place) -> the entries."""
    for b in entries:
        b["showcase"] = b["id"] in ids
        b["example_label"] = (ACTUAL_LABEL if b["id"] in real else SHOWCASE_LABEL) if b["showcase"] else SCREENING_LABEL
        b["south_money"] = b["id"] in south
    return entries


def main(config=CONFIG, web=WEB):
    ids, real, south = set(showcase_ids(config)), set(real_ids(config)), set(south_money_ids(config))
    for name in ("buildings.json", "candidate_offices.json"):
        path = Path(web) / name
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        mark(data["buildings"], ids, real, south)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Worked examples: {', '.join(sorted(ids))}; every other building: '{SCREENING_LABEL}'; South money: {', '.join(sorted(south)) or 'none'}")


if __name__ == "__main__":
    main()
