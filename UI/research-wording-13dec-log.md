# Research wording, A160 test case, Research back to a top-right link (13 Dec 2026)

Branch `research-wording-13dec`, from main after PR #28.

| # | Task | Files changed |
|---|---|---|
| 1 | "Roof, sharing and investment" card: chip "simulation + rules · AI trained on synthetic data"; last sentence of the note "These modules do not use a trained model to pick the best investment."; "Where AI is used" paragraph (steps 5 and 6 trained and tested on synthetic and proxy data, next step real meter data), both links kept; pipeline strip note ends "They were trained on synthetic data; real meter data is the next step." | `UI/research.html` |
| 2 | A160 project box: chip "test case"; text says it already has panels and is modelled as an empty roof on purpose, with no metered data to compare against. No other A160 text said it has no panels or called it a validation case (searched `UI/*.html`, `UI/*.js`, `UI/data/*.json`, `Pipeline/step09_publish_report`). No numbers changed. | `UI/research.html` |
| 3 | Research tab removed; header link "Project research ↗" back (same markup as before 8 Dec, `.top-right a` CSS was still in `owner.css`). Evidence links (6) say "in Project research ↗" and open research.html#&lt;section&gt; as a normal page. `?tab=research&at=<x>` redirects to `research.html#<x>`. | `UI/index.html`, `UI/owner.js`, `UI/owner.css`, `UI/ai-models.html`, `UI/app.js`, `UI/tests/research_smoke.py`, `UI/tests/candidates_smoke.py`, `UI/tests/test_local_links.py`, this log |

## Task 3 details

- `index.html`: removed the `#tab-research` button, the `#view-research` panel (evidence card, coverage bar, limits list, `#research-stage-slot`) and the `#research-left` iframe container; `data-research` attributes removed.
- `owner.js`: removed `PHONE_RESEARCH`, `researchPanel()`, `showResearch()`, `openResearchAt()`, the click handler that caught `a[href^="research.html"]`, `renderResearch()` and its 7 calls. No reference to a removed element is left.
- `owner.css`: removed `.research-case-card`, `.research-evidence-grid`, `.research-coverage*`, `.research-limits`, `.research-left`, `body.research-view` and `#research-stage-slot` rules (none used by research.html).
- `ai-models.html` (not in the brief): its redirect pointed at `./?tab=research&at=ai-models`; it now goes straight to `research.html#ai-models`.
- `research.html`: opened without `?embed` it still shows its own top bar with "Owner view ↗" back to `./` (index.html), the same as before 8 Dec, so no link was added. The `?embed=1` code is left as it is.
- Tests: `test_local_links.py` checks the header link exists and that no Research tab, panel or iframe is left. `candidates_smoke.py`: `research_close_checks` replaced by `project_research_link_checks` (header link loads research.html; no Research tab; the Investment evidence link opens research.html#roi; `index.html?tab=research&at=roi` lands on research.html#roi; ai-models.html lands on research.html#ai-models). The checks that read the removed evidence card were dropped, including A160's 792,296 kWh/year demand line, which was only shown there.

## Test results

- `py -m pytest UI/tests -q`: 4 passed.
- `UI/tests/research_smoke.py`: passed (its check for the old "There is no neural network" sentence now looks for the task 1 wording).
- `UI/tests/candidates_smoke.py`: every check passed up to and including the new `project_research_link_checks`; the last one, `radar_checks` (the Sharing radar's map click), failed once on the full run. Run alone twice it passed once and failed once on a different wait ("done"), so it is the headless software-rendering timing flake seen on 13 Dec, not this change (the radar code is untouched).
- Found while checking: research.html#roi landed about 2,000 px above the section, because the building comparisons load after the jump and push it down. `app.js` now puts the asked-for section back in view while the page grows (up to 6 s, until the reader scrolls). Checked: #roi ends 100 px from the top.
