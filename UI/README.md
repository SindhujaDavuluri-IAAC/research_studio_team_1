# Website

Static HTML, CSS and JavaScript; there is no frontend build step.

- `index.html` — owner view: choose a screened building and inspect roof potential, sharing and investment.
- `research.html` — methods and evidence, including the hourly solar-versus-demand comparison and the AI models section before Sources.
- `latest-host-runs.js` / `latest-host-runs.css` — interactive comparison of the five Dec 3 public-building LiDAR runs, reading the generated owner and case JSON files.
- `ai-models.html` — compatibility redirect to `research.html#ai-models`.
- `data/` — pipeline-generated website inputs. Regenerate through step 09; do not edit the data by hand.
- `design/stitch-export/` — current screenshots of the owner and research views, ready for manual Stitch import.
- `design/export_stitch_previews.py` — regenerates those screenshots from the live pages.

The current website has two functional pages: `index.html` (owner view) and
`research.html` (research view). `ai-models.html` is a small compatibility
redirect into the AI models section of Research. Older standalone UI prototypes
have been removed so they cannot be mistaken for active website pages.

From the project root, run:

```powershell
python -m http.server 8000 --directory UI
```

Open `http://localhost:8000`. The owner view uses the Barcelona municipal 3D building scene service in an ArcGIS SceneView, with the rooftop, PV, sharing, and candidate overlays drawn by this app. The map needs an internet connection; the research charts work from local JSON data. See [`data/map_source.json`](data/map_source.json) for the service and attribution.

## Browser checks

Install the requirements and have Google Chrome available, then run from the project root:

```powershell
.venv\Scripts\python.exe UI/tests/research_smoke.py
.venv\Scripts\python.exe UI/tests/candidates_smoke.py
```

These smoke checks cover desktop and mobile layouts, key building selections, the research chart, model tab, and fallback states. External fonts and maps are not required for the tests.

Run the local URL and anchor check with `python -m pytest UI/tests/test_local_links.py` from the project root.
