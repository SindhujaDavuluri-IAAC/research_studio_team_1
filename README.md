# Rooftops RePowered

Decision support for rooftop solar investments and potential energy sharing in Barcelona. The current case study is A160 in Poblenou; the pipeline is being prepared to screen other office buildings and later transfer to other Barcelona sites.

**Links: Rooftops (Re)Powered**

- **Website (live tool):** https://iaac-maai.github.io/Rooftops_RePowered_OperableFutures2026_Team1/
  - [Owner view](https://iaac-maai.github.io/Rooftops_RePowered_OperableFutures2026_Team1/index.html) · [Project research](https://iaac-maai.github.io/Rooftops_RePowered_OperableFutures2026_Team1/research.html) · [AI estimate (beta)](https://iaac-maai.github.io/Rooftops_RePowered_OperableFutures2026_Team1/ai-beta.html)
- **Blog post (IAAC):** https://blog.iaac.net/rooftops-repowered/

The tool combines rooftop geometry and PV production, hourly demand scenarios, sharing options, and investment comparisons. It labels measured inputs, modelled outputs, and assumptions separately. Synthetic or modelled demand is for research only: it is not measured building consumption, proof of site eligibility, or permission to share energy.

## Project layout

| Folder | Contents |
| --- | --- |
| [`Datasets`](Datasets/README.md) | Raw public inputs, processed reference profiles, and synthetic research datasets. |
| [`Pipeline`](Pipeline/README.md) | Executable project steps, supporting scripts, tests, examples, and generated working data. |
| [`Models`](Models/README.md) | Model references, model-specific tests, and retained evaluation results. |
| [`UI`](UI/README.md) | Owner-facing website, research views, and UI design reference. |
| [`Project Notes`](Project%20Notes/README.md) | Sources, methods, handovers, project decisions, and exported research graphics. |
| [`Sites`](Sites/README.md) | Site configurations used by pipeline commands. |
| [`Old Preview`](Old%20Preview/README.md) | The first version (V1, Eixample co-investment communities, Oct–Nov 2026), kept for reference. Not used by the pipeline or the website. |

## Quick start

Use Python 3.11 or newer. From the project root:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Set-Location Pipeline
python -m pytest tests
Set-Location ..
python -m pytest Models/tests
```

With Google Chrome installed, run the desktop/mobile website smoke checks with `.venv\Scripts\python.exe UI/tests/research_smoke.py` and `.venv\Scripts\python.exe UI/tests/candidates_smoke.py`.

Run the static website from the project root with:

```powershell
python -m http.server 8000 --directory UI
```

Open `http://localhost:8000`. See the pipeline README for individual model steps and data requirements.

## Data and model status

- Daria's aggregate GoiEner hourly shape tables and Barcelona comparison materials are retained under `Models/model_02_demand/daria_reference/`. Her raw per-meter readings are intentionally not included.
- The historical gradient-boosted daily-demand experiment is saved in `Models/model_02_demand/daily_demand_gradient_boosted/`; it is not the active A160 estimator. The price forecaster is experimental, while sharing and investment remain transparent calculations.
- The A160 Daria-shape output under `Datasets/synthetic/` redistributes existing hypothetical daily demand across hours. Its annual totals remain assumptions; the result is not independent validation.
- Roof PV, sharing, and finance calculations are model outputs with stated assumptions. They do not establish installed PV specifications, legal eligibility, participant consent, or a recommendation.
- Some raw source files exceed GitHub's 100 MB file limit and are ignored by Git. See [`Datasets/metadata/README.md`](Datasets/metadata/README.md) for what is present locally and how to obtain restricted or omitted sources.

## Project references

Start with [`Project Notes/references/SOURCES.md`](Project%20Notes/references/SOURCES.md), [`Project Notes/references/DARIA_INTEGRATION.md`](Project%20Notes/references/DARIA_INTEGRATION.md), and the latest handover in [`Project Notes/handovers`](Project%20Notes/handovers/).

