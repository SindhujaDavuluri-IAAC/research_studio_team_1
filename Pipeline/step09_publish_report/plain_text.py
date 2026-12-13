"""Step 09: no pipeline step numbers in the text the owner view shows (13 Dec 2026).

Step names ("step 06", "steps 04-08") belong on the Research page only. no_step_refs() drops a bracketed step
reference from a sentence and keeps the sentence: "... really pay the 3.0TD tariff (step 06)." becomes "... really
pay the 3.0TD tariff.". export_site_data.roi_block uses it for the ROI warnings it publishes.

    py -m step09_publish_report.plain_text --refresh

rewrites only those strings, in place, in the website files already published (no pipeline rerun): every UI/data/*_case.json
and *_owner.json value, the building lists' "pending" reasons, and site_data.json's roi warnings (the owner view
reads CEP9's money from there). Keys named src, file and log are left alone (the Research page reads them).
"""
import argparse
import json
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "UI" / "data"
SKIP_KEYS = {"src", "file", "log"}
STEP = re.compile(r"\bsteps? ?0?\d\b", re.I)
# "(step 06)", "(steps 04-08)", "(step 08 subsets)": a bracket that is only a step reference, with its leading space
BRACKET = re.compile(r" ?\((?:steps? ?0?\d(?:\s*[-–]\s*0?\d)?(?: [a-z_ ]+)?)\)", re.I)


def no_step_refs(text):
    """text without bracketed step references; other text is returned as it is."""
    return BRACKET.sub("", text) if isinstance(text, str) else text


def left(obj):
    """step references still in obj's strings (outside SKIP_KEYS)."""
    if isinstance(obj, dict):
        return [s for k, v in obj.items() if k not in SKIP_KEYS for s in left(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in left(v)]
    return [obj] if isinstance(obj, str) and STEP.search(obj) else []


def _swaps(obj, out):
    """(old, new) for every string in obj (outside SKIP_KEYS) that no_step_refs changes."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k not in SKIP_KEYS:
                _swaps(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _swaps(v, out)
    elif isinstance(obj, str) and no_step_refs(obj) != obj:
        out[obj] = no_step_refs(obj)
    return out


def _rewrite(path, part):
    """replace, in the file's own text (its layout and line ends kept), each changed string of part(data)."""
    raw = path.read_bytes().decode("utf-8")
    swaps = _swaps(part(json.loads(raw)), {})
    n = 0
    for old, new in swaps.items():
        a, b = json.dumps(old, ensure_ascii=False)[1:-1], json.dumps(new, ensure_ascii=False)[1:-1]
        n += raw.count(a)
        raw = raw.replace(a, b)
    if n:
        path.write_bytes(raw.encode("utf-8"))
    return n


def refresh(web=WEB):
    """{file name: strings changed} for the published owner-view files; only the changed strings are rewritten:
    every *_case.json / *_owner.json value, the building lists' "pending" reasons, site_data.json's roi warnings."""
    jobs = [(p, lambda d: d) for p in sorted(list(web.glob("*_case.json")) + list(web.glob("*_owner.json")))]
    jobs += [(web / n, lambda d: [b.get("pending") for b in d.get("buildings", [])])
             for n in ("buildings.json", "candidate_offices.json")]
    jobs.append((web / "site_data.json",
                 lambda d: [b.get("warnings") for b in (d.get("roi") or {}).values() if isinstance(b, dict)]))
    changed = {}
    for path, part in jobs:
        n = _rewrite(path, part)
        if n:
            changed[path.name] = n
    return changed


def main():
    ap = argparse.ArgumentParser(description="Step 09: drop step numbers from the owner view's published text")
    ap.add_argument("--refresh", action="store_true", help="rewrite the published UI/data files")
    ap.add_argument("--web-data", default=str(WEB))
    a = ap.parse_args()
    if not a.refresh:
        ap.error("nothing to do: pass --refresh")
    for name, n in refresh(Path(a.web_data)).items():
        print(f"{name}: {n} strings without step numbers")


if __name__ == "__main__":
    main()
