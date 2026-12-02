# Roofscapes research dashboard

## Web2: simplified owner interface

Run the local server as described below, then open **http://127.0.0.1:8765/web2**.
This separate interface has an OpenStreetMap-based 3D Barcelona map, a searchable
list of connected examples, and three views for roof potential, sharing and
investment. A160 is currently the only connected office. The rooftop figure is
the additional-PV base scenario, not the existing installation. Sharing,
investment returns and other building analyses remain pending.

The map uses MapLibre GL JS and OpenFreeMap; internet access and WebGL are
required. If the map cannot load, the study can still be explored. The app
does not transmit the typed search to an external geocoder. Map tiles do require
requests to the map provider. Test the owner journey with
`.\.venv-ui\Scripts\python.exe -m ui.tests.web2_smoke`.

## Main workspace

The main URL now opens a single owner-facing workspace with four independent
topics: roof potential, energy use, sharing and investment. The A160 footprint,
hypothetical layouts and scenario values come from the existing read-only API;
the other topics remain pending until their inputs and models are ready. The
address field opens an external map search and does not analyse a new roof.
The original detailed research dashboard remains available at `/research`.

Run the workspace checks with `.\.venv-ui\Scripts\python.exe -m ui.tests.focus_smoke`.

## Decision-support template update

The home view now leads with a six-step owner journey. Research-case details and
the office-demand model remain available in expandable sections. The demand view
offers both a host-only path and a sharing path; neither computes a new scenario.
Solar production is folded into the roof step; community impact and source
documentation are folded into the final decision step. Home plus the six journey
steps are the only primary navigation pages.
The home page includes an interactive day/night illustration and the journey
progress markers are clickable. The illustration is conceptual, not a PV or
electricity-demand prediction; animation respects reduced-motion preferences.
The roof and PVGIS examples continue to refer to A160 and do not describe an
arbitrary address entered by a visitor. Screenshots from the earlier Stitch
upload are historical design references, not an automatic sync of this update.

The interface now includes property search, rooftop layouts, generation/demand
overlap, participant schedules, community sharing, investment alternatives and a
decision summary. `decision.css` and `decision.js` hold the new visual and
interaction layer. Existing A160/PVGIS adapters remain intact. Property search
opens a user-entered address in OpenStreetMap in another tab; it does not yet
select a parcel or run a rooftop assessment. The internal map graphic is
illustrative. CEP9 integration, arbitrary-building analysis, matching,
optimization, investment returns and decision recommendations remain pending.
Schedule and priority controls are temporary local drafts, not stored results.

Desktop and mobile checks: `.\.venv-ui\Scripts\python.exe -m ui.tests.decision_smoke`.
The editable local Stitch references are in `ui/stitch/screens/`; see the Stitch
project link and notes in `ui/design-tools.json`. Browser screenshots are design
references, not independent evidence of model outputs.

Local read-only decision interface built on the approved architectural prototype.
No framework, build step, Node runtime, model loading or new runtime dependency.

## Launch and reload

From the workspace root:

```powershell
.\.venv\Scripts\python.exe -m ui.server
```

Open **http://127.0.0.1:8765**. Use `--port 8766` if necessary. Stop with Ctrl+C.
The service binds to loopback only; it does not publish a website. Data/assets
work offline; external evidence links need internet. Opening `index.html` directly
is unsupported and leaves metrics pending without the API.

Files are read on each request. Refresh to load reviewed repository updates;
no inference, training or rooftop regeneration runs. Export a scenario template
to retain controls and provenance before refreshing.

## Connected evidence and pending results

The UI reads the public candidate inventory, both A160 scenario CSVs/GeoJSONs,
reference coverage/IoU, capture dates and the municipal record's legacy status.
Office metrics, split counts and reference geometry come from model reports.
The hourly evaluation card counts actual validation + test rows, not invented
training hours. Scientific sources remain authoritative for all findings.

Existing installed kWp and actual generation remain null. Official hypothetical
PVGIS sensitivity is now available separately: see [the PV integration](docs/pv-integration/README.md).
Site/mixed-use demands, evaluated sharing and impacts remain pending.
The normalized rhythm explorer is `ILLUSTRATIVE_NOT_SIMULATED`, never hourly kWh.
Strategy controls define comparisons and execute no accounting computations.
The conceptual neighborhood artwork is separate from the real north-up roof
polygons (WGS84 source with a local metric display projection).

The JSON export is an unexecuted `UI_SCENARIO_TEMPLATE`, retaining assessment,
scenario, controls, source hashes/dates and model/commit metadata. Actual installed
kWp and unfinished energy/impact fields stay null. It is not a valid pipeline
execution config. Retrospective, incremental and existing generation roles stay
separate. Source modification UTC timestamps are not capture dates; UI timestamps
render in `Europe/Madrid`. Educational hour controls are civil-hour labels only.

## Files and API

- `data.py`: stdlib projection of fixed public CSV/JSON sources; no arbitrary paths.
- `server.py`: GET/HEAD API and static allowlist, loopback only; rejects writes.
- `index.html`, `styles.css`, `assets/neighbourhood.jpg`: approved shell, styles,
  extracted artwork. The supplied original HTML remains unchanged.
- `integration.css`, `app.js`: data states, controls, real roof map, source drawer,
  responsive navigation, focus/contrast improvements and export.
- `profiles.js`: educational arrays segregated from repository findings.
- `tests/`: optional baseline capture and offline browser acceptance.
- `integrations/`, `design-tools.json`: [persistent Stitch setup](integrations/README.md).
  Account metadata and credential helpers are not served by the dashboard.

See [API contract](API.md), [baseline](../docs/ui_integration_baseline.md),
[implementation report](docs/IMPLEMENTATION_REPORT.md), [review summary](docs/REVIEW.md)
and [browser results](docs/browser_results.json). The evidence drawer closes with
Escape and restores focus. Missing or corrupt sources remain pending.

## Verify

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Optional browser QA is isolated from modeling dependencies:

```powershell
.\.venv\Scripts\python.exe -m venv .venv-ui
.\.venv-ui\Scripts\python.exe -m pip install -r requirements-ui-test.txt
.\.venv-ui\Scripts\python.exe ui/tests/browser_smoke.py
```

Installed Google Chrome is required (`channel='chrome'`). Routine QA does not
download browsers or use an external account/API. The script starts an ephemeral
loopback server and stops it on exit. [Screenshots](docs/screenshots/) cover all
seven desktop/mobile views. `ui/docs/preservation.json` freezes model/report/
retrospective/template hashes; regression tests verify them without rewriting data.
Run `ui/tests/baseline.py` only to deliberately recapture the supplied original.

## Next gated work

1. Review the integrated existing-PV comparison and hypothetical PVGIS explorer.
   Stitch is authenticated and the approved HTML is linked to the private Research
   Studio project; graphic redesign remains separate from scientific development.
2. Obtain actual A160 PV specifications/installation records and roof-access
   details. Image area/row blocks are not verified installed kWp.
3. Refine explicit hypothetical PVGIS assumptions as needed, or establish a separate
   verified existing-system generation input after installation evidence arrives.
4. Prepare an A160-appropriate office simulation domain and separate school,
   residential and hotel archetypes before AI/domain expansion or demand display.
5. Freeze share plans, evaluate on independent aligned demands, preserve energy
   conservation/no-gain cases, then apply dated sourced impact assumptions.

Demand/sharing/impact packages remain prepared rather than executed. Existing
PVGIS/inference/accounting guards remain; the case-study boundary now additionally
rejects explicitly hypothetical/ineligible supply CSVs. No model was retrained.

Automatic acquisition: `python -m pipeline pvgis-acquire`. The UI reads cached
results; it never calls JRC from browser JavaScript. See
[acquisition/manual-fallback instructions](../models/model_01_solar/step_03_pvgis/README.md).
