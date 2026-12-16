# Website

Live site: https://iaac-maai.github.io/Rooftops_RePowered_OperableFutures2026_Team1/ (published from `UI/` on every push to main) · Blog post: https://blog.iaac.net/rooftops-repowered/

Static HTML, CSS and JavaScript; there is no frontend build step.

- `index.html` — owner view: choose a screened building and inspect roof potential, sharing and investment.
- `research.html` — methods and evidence, including the hourly solar-versus-demand comparison. The last sections are "6 Evidence and tests", "7 City Wide Model Research" and "8 Sources".
- `research-ai-city.js` — Research section 7, "City Wide Model Research". Reads `data/ai_research.json`, made by `py -m surrogate.research_export` (run from `Pipeline/`).
- `ai-beta.html` / `ai-beta.js` / `ai-beta.css` — AI estimate (beta) map. Reads `data/ai_estimates.json` (Poblenou) and `data/ai_estimates_bcn.json` (all Barcelona).
- `latest-host-runs.js` / `latest-host-runs.css` — interactive comparison of the five Dec 3 public-building LiDAR runs, reading the generated owner and case JSON files.
- `ai-models.html` — compatibility redirect to `research.html#ai-models`.
- `data/` — pipeline-generated website inputs. Regenerate through step 09; do not edit generated results by hand. `cep9_sharing.geojson` is copied from `Pipeline/step01_select_host/cases/cep9_map.geojson` and supplies public host and participant footprints; the private homes group has no mapped footprint.
- `design/stitch-export/` — current screenshots of the owner and research views, ready for manual Stitch import.
- `design/export_stitch_previews.py` — regenerates those screenshots from the live pages.

The owner view includes the CEP9 hourly sharing comparison, which overlays the
available modelled weekday profiles; other buildings show it only when their
published case data includes compatible 24-hour profiles. The chart is a view
of stored model outputs, not a new prediction.

The current website has three functional pages: `index.html` (owner view),
`research.html` (research view) and `ai-beta.html` (AI estimate, beta). `ai-models.html` is a small compatibility
redirect into the Evidence and tests section of Research. Older standalone UI prototypes
have been removed so they cannot be mistaken for active website pages.

From the project root, run:

```powershell
python -m http.server 8000 --directory UI
```

Open `http://localhost:8000`. The owner view defaults to the OpenStreetMap 3D building scene, with Barcelona municipal buildings available as a comparison. Roof-height queries and sharing highlights use the Barcelona layer. The Roof potential tab also offers an ICGC orthophoto reference mode with the existing rooftop and panel overlays. Map services need an internet connection; research charts use local JSON data. See [`data/map_source.json`](data/map_source.json) for service roles, attribution, and limitations.

## Browser checks

The checks use Python Playwright (no Node needed). Install the requirements and have Google Chrome available, then run from the project root:

```powershell
.venv\Scripts\python.exe UI/tests/research_smoke.py
.venv\Scripts\python.exe UI/tests/candidates_smoke.py
```

These smoke checks cover desktop and mobile layouts, key building selections, the research chart, model tab, and fallback states. External fonts and maps are not required for the tests.

Known failure (16 Dec 2026, also on main): `candidates_smoke.py` expects 15 studied buildings, but the list has 26.

Run the local URL and anchor check with `python -m pytest UI/tests/test_local_links.py` from the project root.

### Map source experiment (4 Dec 2026)

The owner map now opens on an OpenStreetMap 3D building scene with a control to compare it against Barcelona's municipal 3D buildings. Roof height queries and sharing highlights continue to use the Barcelona layer because the tested OSM scene supports viewing but not SceneLayer feature queries.

The Roof potential tab has an optional **Aerial photo** mode using ICGC's current territorial orthophoto WMS. It turns the camera top-down and draws the same model-generated roof and panel polygons over the image. This is a flat geographic reference, not a Google image draped onto 3D building geometry, and it does not alter model outputs. Google imagery was not added because tile API availability and terms depend on billing region and supported integration.

Map source metadata and limitations: [`data/map_source.json`](data/map_source.json).
