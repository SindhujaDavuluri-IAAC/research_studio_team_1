# Roofscapes (Re)Powered

**A decision-support prototype for rooftop solar and local energy sharing in Barcelona.**

![A160 rooftop assessment in the research dashboard](ui/docs/pv-integration/desktop-comparison.png)

*These are provisional rooftop scenarios, not a verified installation design or measured generation.*

[The project](#the-project) · [How it works](#how-it-works) · [Try the dashboard](#try-the-dashboard) · [Repository guide](#repository-guide)

## The project

A large roof can produce electricity at different times from when its owner uses it. Roofscapes helps an owner and energy advisor explore the roof's solar potential, compare generation with building demand, and investigate whether nearby users could benefit from sharing surplus.

**CEP9**, an existing Poblenou energy-community case, is the core sharing-evaluation case. **A160**, an office at Almogàvers 160, is the second rooftop and demand case. CEP9 has not yet been integrated end to end into this dashboard. The team has contacted the community; participant-level hourly monitoring data are not yet available in this workspace.

## How it works

1. **Find a property:** open an address in a Barcelona map or inspect a research case. Automatic parcel selection is pending.
2. **Assess the roof:** separate existing PV from hypothetical retrospective and additional panel layouts.
3. **Explore solar:** review hourly PVGIS sensitivity scenarios with their assumptions and provenance.
4. **Compare demand:** prepare building-use profiles and explore potential overlap with generation.
5. **Explore sharing:** compare host-only and agreed sharing options using independently evaluated demand.
6. **Make a decision:** compare energy, community and investment outcomes when the necessary inputs are available.

## The app in action

The local dashboard combines A160 roof and PVGIS evidence with an editable decision-support interface for property search, demand, sharing, investment and impact. Schedule and priority controls are drafts; pending outcomes do not run a model. Address search sends the entered address to OpenStreetMap in a new tab.

![A160 hypothetical solar sensitivity dashboard](ui/docs/pv-integration/desktop-solar.png)

[UI guide](ui/README.md) · [PVGIS integration](ui/docs/pv-integration/README.md) · [Stitch design project](ui/integrations/README.md)

## Where we are

| Work | Status |
| --- | --- |
| A160 rooftop | Provisional retrospective and additional-PV screening; actual installed capacity remains unknown. |
| PVGIS | Automatic acquisition and visualization of explicitly hypothetical A160 scenarios. |
| Demand | GoiEner-derived synthetic hourly profiles exist for CEP9 and A160; Barcelona postcode data supplies separate local context. Site-specific demand and time alignment are pending. |
| Energy sharing | Code foundations exist; a reviewed CEP9 case and independent scenario evaluation are pending. |
| Economics and impact | Interface templates and code foundations; no validated case-study savings or impact results. |
| UI | Local decision-support template; address-to-roof analysis and model integration remain future work. |

See the [A160 rooftop report](reports/roof_capacity/A160/README.md), [Barcelona demand review](reports/BARCELONA_DEMAND_REVIEW_2026-11-20.md), and [progress notes](reports/NEXT_STEPS.md).

The [three-component development plan](docs/planning/THREE_COMPONENT_DEVELOPMENT_PLAN.md) sets out the next PV, demand/matching and investment work packages and their validation gates.

The [model selection review](docs/MODEL_SELECTION.md) identifies the current routes and explains where the two pipelines cannot yet be compared fairly.

See also the [latest Breno pipeline and CEP9 review](reports/BRENO_PIPELINE_CEP9_2026-12.md), including updated community correspondence and the limits of the Bilbao/Basque Country demand reference.

## The AI model

The retained XGBoost model is a **surrogate for an EnergyPlus reference-office simulation**. On held-out simulated operating configurations its reported hourly MAE was approximately **0.648 kWh**, versus **1.465 kWh** for a linear baseline. This supports simulator approximation within the tested domain; it does not demonstrate accuracy for A160, CEP9 or real building meters. It is not the selected source for new synthetic schedules: those now use GoiEner-derived hourly shapes. Earlier measured-data BDG2 experiments did not beat the primary baseline. See the [simulation model card](reports/simulation_surrogate/MODEL_CARD.md) and [measured-data model card](reports/demand_model/MODEL_CARD.md).

The planned AI-assisted sharing workflow must respect participant agreements and be tested on independent demand data. It does not operate the grid or change agreements.

## Try the dashboard

From the project root on Windows, using the existing environment:

```powershell
.\.venv\Scripts\python.exe -m ui.server
```

Open **http://127.0.0.1:8765**. The server is local and read-only; stop it with Ctrl+C. For setup on another machine and optional browser testing, see the [UI guide](ui/README.md).

```powershell
.\.venv\Scripts\python.exe -m pipeline status
.\.venv\Scripts\python.exe -m pipeline --help
```

See [pipeline stages](pipeline/README.md) and the [command reference](docs/COMMANDS_REFERENCE.md) before running downloads, simulations or training.

## Repository guide

| Folder | Start here for |
| --- | --- |
| [models/](models/README.md) | Three model areas: solar, demand and sharing/investment. |
| [datasets/](datasets/README.md) | Original sources under `raw/`, and generated profiles under `synthetic/`. |
| [tests/](tests/README.md) | Model tests grouped by component, shared and UI checks. |
| [ui/](ui/README.md) | Dashboard, local server, design templates and Stitch references. |
| [pipeline/](pipeline/README.md) | Command entry point, shared code, source audit and compatibility imports. |
| [pipeline/models/](pipeline/models/README.md) | Trained artifacts and manifests; large binaries may remain local. |
| [reports/](reports/NEXT_STEPS.md) | Progress, rooftop findings, model cards, data audits and reviews. |
| [docs/](docs/PROJECT_STRUCTURE.md) | Methods, data contracts, project structure and command reference. |
| [config/](config/) | Project, scenario and model settings. |
| [external/](external/README.md) | Provenance for Breno's separate reference checkout. |
| [docs/a160_geometry/](docs/a160_geometry/Rhino_8_A160_Setup_Roadmap.md) | Rhino/Honeybee geometry roadmap and starter templates. |
| [docs/sources/](docs/sources/Research_Source_Register_UPDATED.md) | Research source register. |
| [datasets/synthetic/literature_reference/](datasets/synthetic/literature_reference/) | Literature-based synthetic input package and assumptions workbook. |
| [reports/research_master/](reports/research_master/) | Research presentation manifest and contact sheet. |
| [docs/archive/](docs/archive/) | Original handovers retained for provenance and the source downloader. |

The supplied [UI design package](ui/design/Roofscapes_UI_Template_Editable_Package/README.md) remains a design reference; the running dashboard is in `ui/`.

## Evidence and limitations

- A160's observed PV is confirmed visually, but actual installed kWp, orientation and generation remain unknown. The 2015 municipal record is a historical modeled benchmark.
- Solar sensitivity scenarios and synthetic sector profiles are not measured building data and cannot be promoted to verified sharing inputs.
- Barcelona postcode/sector consumption is aggregated in time bands; it cannot establish hourly demand for an individual building.
- PV and demand need a documented common weather and time basis. Agreements, network eligibility, tariffs and impact factors require independent verification.
- This is a planning prototype, not an engineering design, operational controller, legal determination or guarantee of savings.

See [method](docs/METHOD.md) and [data contracts](docs/DATA_CONTRACTS.md).
