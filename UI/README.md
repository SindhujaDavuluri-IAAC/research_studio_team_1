# Website

Static HTML, CSS and JavaScript; there is no frontend build step.

- `index.html` — owner view: choose a screened building and inspect roof potential, sharing and investment.
- `research.html` — methods and evidence, including the hourly solar-versus-demand comparison and the AI models section before Sources.
- `ai-models.html` — compatibility redirect to `research.html#ai-models`.
- `data/` — pipeline-generated website inputs. Regenerate through step 09; do not edit the data by hand.
- `design/` — Web2 reference, editable template and Stitch screen references.

From the project root, run:

```powershell
python -m http.server 8000 --directory UI
```

Open `http://localhost:8000`. The owner view uses MapLibre/OpenFreeMap, so the basemap needs an internet connection. Research charts work from local JSON data.

## Browser checks

Install the requirements and have Google Chrome available, then run from the project root:

```powershell
.venv\Scripts\python.exe UI/tests/research_smoke.py
.venv\Scripts\python.exe UI/tests/candidates_smoke.py
```

These smoke checks cover desktop and mobile layouts, key building selections, the research chart, model tab, and fallback states. External fonts and maps are not required for the tests.

Run the local URL and anchor check with `python -m pytest UI/tests/test_local_links.py` from the project root.
