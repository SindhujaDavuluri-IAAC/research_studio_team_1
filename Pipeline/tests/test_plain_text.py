"""13 Dec 2026: no step numbers in the owner view's text (step09_publish_report/plain_text.py)."""
import json

from step09_publish_report.plain_text import no_step_refs, refresh


def test_bracketed_step_references_go_and_the_sentence_stays():
    assert no_step_refs("supplies over 15 kW really pay the 3.0TD tariff (step 06).") == \
        "supplies over 15 kW really pay the 3.0TD tariff."
    assert no_step_refs("no usable roof found (step 02): the LiDAR") == "no usable roof found: the LiDAR"
    assert no_step_refs("same net gain (step 08 subsets).") == "same net gain."
    assert no_step_refs("reused (steps 04-08) here") == "reused here"
    assert no_step_refs("5 partners (ASSUMPTION)") == "5 partners (ASSUMPTION)"
    assert no_step_refs(7) == 7


def test_refresh_changes_only_those_strings_and_keeps_src(tmp_path):
    case = {"scenarios": {"base": {"roi": {"legal": {"warnings": ["pay the 3.0TD tariff (step 06)."]}}}},
            "facts": {"x": {"src": "step 05", "note": "kept"}}}
    raw = json.dumps(case, indent=1)
    (tmp_path / "x_case.json").write_text(raw, encoding="utf-8")
    (tmp_path / "buildings.json").write_text('{"buildings": [{"id": "a", "pending": "no roof (step 02)"}]}',
                                            encoding="utf-8")
    (tmp_path / "candidate_offices.json").write_text('{"buildings": []}', encoding="utf-8")
    (tmp_path / "site_data.json").write_text('{"roi": {"legal": {"warnings": ["ok"]}}}', encoding="utf-8")
    assert refresh(tmp_path) == {"x_case.json": 1, "buildings.json": 1}
    assert (tmp_path / "x_case.json").read_text(encoding="utf-8") == raw.replace(" (step 06)", "")
    assert '"src": "step 05"' in (tmp_path / "x_case.json").read_text(encoding="utf-8")
    assert json.loads((tmp_path / "buildings.json").read_text(encoding="utf-8"))["buildings"][0]["pending"] == "no roof"
