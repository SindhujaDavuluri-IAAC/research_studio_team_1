"""13 Dec 2026: step names ("step 05", "steps 04-08") belong on the Research page only, not in the owner view.

Checks the owner view's page (index.html), its scripts' code outside comments, and the text values of every
UI/data/*_case.json and *_owner.json (keys src, file and log are left out: the Research page reads them).
research.html, app.js, research-experiment.js and site_data.json are the Research page's and are not checked.
"""
import json
import re
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parents[1]
STEP = re.compile(r"\bsteps? ?0?\d\b", re.I)
SCRIPTS = ("owner.js", "hourly-charts.js", "option-labels.js", "sharing-radar.js")
SKIP_KEYS = {"src", "file", "log"}


def code_without_comments(js):
    """the script without /* */ blocks and // comments (a // after ':' is a URL and stays)."""
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    return "\n".join(re.sub(r"(^|[\s;,{}()])//.*$", r"\1", line) for line in js.split("\n"))


def strings(obj):
    if isinstance(obj, dict):
        return [s for k, v in obj.items() if k not in SKIP_KEYS for s in strings(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in strings(v)]
    return [obj] if isinstance(obj, str) else []


def test_index_html_has_no_step_numbers():
    text = re.sub(r"<!--.*?-->", "", (UI / "index.html").read_text(encoding="utf-8"), flags=re.S)
    assert not STEP.findall(text)


@pytest.mark.parametrize("name", SCRIPTS)
def test_owner_scripts_show_no_step_numbers(name):
    code = code_without_comments((UI / name).read_text(encoding="utf-8"))
    hits = [line.strip()[:120] for line in code.split("\n") if STEP.search(line)]
    assert not hits, hits


@pytest.mark.parametrize("path", sorted(list((UI / "data").glob("*_case.json")) + list((UI / "data").glob("*_owner.json"))),
                         ids=lambda p: p.name)
def test_owner_data_text_has_no_step_numbers(path):
    hits = sorted({s[:120] for s in strings(json.loads(path.read_text(encoding="utf-8"))) if STEP.search(s)})
    assert not hits, hits
