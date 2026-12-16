# Research page: City Wide Model Research (16 Dec 2026)

Branch `research-city-wide-ai-16dec`, from `main` at c7fae5fd.

| What changed | Files |
|---|---|
| Data export: every number in the section, read from committed files only (`py -m surrogate.research_export`, run from `Pipeline/`) | `Pipeline/surrogate/research_export.py`, `UI/data/ai_research.json` |
| Test of the exported values | `Pipeline/tests/test_research_export.py` |
| New section 7 `#ai-city` between Evidence and tests and Sources; rail has 9 items; Sources is now 8 | `UI/research.html` |
| Charts in HTML/SVG, filled from the JSON; "The AI research data is unavailable." if it fails to load | `UI/research-ai-city.js` |
| Styles, at the end of the file | `UI/research-theme.css` |
| "Roof, sharing and investment" card: one sentence linking to the new section | `UI/research.html` |
| "Per-building ranges" table and the two sentences above it updated to `models/quantiles.json` (24-building models) | `Pipeline/surrogate/README.md` |
| New "AI surrogate" table | `Project Notes/references/SOURCES.md` |
| Checks for the section, the toggles, the failed-load message and the phone width | `UI/tests/research_smoke.py` |

`trackSteps()` in `app.js` needed no change: it already follows every `main section[id]`.

## Where the page differs from the brief, because the data does

| Brief | Page | Source |
|---|---|---|
| Quantile ranges 70/37/57/55 raw | 74.0 / 40.8 / 58.3 / 53.4 raw, 80.6 / 79.7 / 79.6 / 79.8 widened (agreed with Breno) | `models/quantiles.json` |
| More variants stopped helping after ~10,000 | The option levels off after ~500; the money estimates still improve slowly (agreed) | `learning_curve.csv` |
| Demand ÷ solar output matters most | True for every number; for the A/B option the neighbours' demand comes first, 0.276 against 0.236 (agreed) | `metrics.json` |
| P180 pipeline NPV B and payback B | "none (no neighbours)" (agreed) | `predict_check.json` |
| Up to 72 runs per roof | Up to 84: 72, plus 12 with south-facing panels on 7 roofs | `real_runs.csv` |
| Roof-size error 53% and 35% | 64% and 33%, checked on the 24 buildings | `models/roof_models.json` |
| The four good roofs improved it | They raised the option accuracy by 2.6 points with no score down more than 3 (NPV A fell 2.6 and NPV B 1.2 on the old 20) | `run_log.md` |
| 1.5 s each, offline | 1.5 s is one new roof with a live look-up; the offline city run took 0.21 s per roof | `run_log.md` |

## CHECK

- `predict_check.json` (the two-building table) was last written just before the final roof-size update on 14 Dec, so its AI system sizes may differ slightly from the current model's.
- `Pipeline/surrogate/README.md` still gives the 53% and 35% roof-size errors and the 20-building training counts in other sections. Only the ranges part was updated.
