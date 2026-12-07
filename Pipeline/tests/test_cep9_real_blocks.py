"""CEP9 is 108 panels in blocks B, C and D; block A is greyed out, not in use (team decision, 4 Dec 2026)."""
import copy
import json
import re

from step09_publish_report import cep9_real_blocks as crb

SITE = crb.WEB / "site_data.json"
OWNER = crb.WEB / "cep9_owner.json"
REF = crb.HERE / "data" / "roof" / "cep9_real_blocks_reference.geojson"
NOTE = ("Visible on aerial photo; not part of the 108-panel installation reported by CEP9 "
        "(ASSUMPTION: likely a separate or inactive system).")


def _load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def _real(site):
    return next(v for v in site["roof"]["variants"] if v.get("actual"))


def test_block_a_is_not_in_use_and_b_c_d_make_the_108():
    a = _load(crb.ACTUAL)
    off = [b for b in a["blocks"] if not b["in_use"]]
    assert {b["block"] for b in off} == {"A"} and sum(b["panels_estimate"] for b in off) == 22
    assert all(b["note"] == NOTE for b in off)
    used = [b for b in a["blocks"] if b["in_use"]]
    assert sorted(b["block"] for b in used) == ["B", "C", "D"] and sum(b["panels_estimate"] for b in used) == 108 == a["panels"]
    ref = {f["properties"]["block"]: f["properties"] for f in _load(REF)["features"]}
    assert ref["A"]["in_use"] is False and ref["A"]["note"] == NOTE and all(ref[k]["in_use"] for k in "BCD")


def test_cep9_real_results_are_unchanged():
    site = _load(SITE)
    v = _real(site)
    assert (v["panels"], v["kwp"], v["yearly_kwh"], v["blocks"], v["blocks_not_in_use"]) == (108, 58.32, 73750, 3, 1)
    shares = {"host": 0.3, "homes_30": 0.3, "can_felipa": 0.13, "bombers_llevant": 0.14, "maria_espinalt": 0.13}
    assert {k: x["share"] for k, x in site["agreed"]["per_building"].items()} == shares
    assert site["roi"]["legal_fee0"]["options"]["REF"]["shares"] == shares      # the EUR 25 "legal" run is gone (4 Dec)
    o = _load(OWNER)["real"]
    assert (o["panels"], o["kwp"], o["yearly_kwh"]) == (108, 58.32, 73750)
    grey = [f["properties"] for f in o["outline"]["features"] if f["properties"]["in_use"] is False]
    assert len(grey) == 2 and all(p["note"] == NOTE for p in grey)     # block A is drawn as two rectangles


def test_130_is_no_headline_and_nothing_waits_on_cep9():
    for p in (SITE, OWNER):
        s = p.read_text(encoding="utf-8")
        assert not re.search(r"\b130 (panels|in \d)|total 130|CEP9 confirms|108 or 130", s), p.name
    assert "130" in _load(crb.ACTUAL)["blocks"][2]["note_detail"]     # kept only in block A's note


def test_refresh_is_repeatable_and_keeps_every_other_field():
    site, owner = _load(SITE), _load(OWNER)
    again = crb.refresh_site(copy.deepcopy(site), _load(crb.ACTUAL))
    assert again == site
    assert crb.refresh_owner(copy.deepcopy(owner), site) == owner
