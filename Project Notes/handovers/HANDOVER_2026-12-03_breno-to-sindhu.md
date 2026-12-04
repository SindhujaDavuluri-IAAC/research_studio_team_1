# Handover: Breno to Sindhuja, 3 Dec 2026 (evening)

Breno wrote this with Claude's help, at the end of 3 Dec. Everything below was true at 18:50 on 3 Dec. "ASSUMPTION" marks numbers without a source.

## 1. Where the work is

- **Code:** branch `dec3-all-properties` on Breno's fork, https://github.com/brenosouzasader-arch/rooftops_repowered_v2/tree/dec3-all-properties. It's the reorganised repo (`Datasets/`, `Pipeline/`, `Models/`, `UI/`, `Project Notes/`, `Sites/`) with all of today's commits. Not merged into anyone's main yet.
- **Results files** (in `Project Notes/references/`):
  - `ALL_PROPERTIES_RESULTS_3DEC.md`: all office properties, CEP9 and A160.
  - `POBLENOU_SURPLUS_HOSTS_3DEC.md`: the 25 schools and sports centres screened, and the 5 run in full. Section 5 has the per-layout tables.
- **LiDAR tiles** (not in git; download from the ICGC Territorial LiDAR viewer, 2021–2023, 1 km sheets, into `Pipeline\data\lidar\`): `432583`, `433584`, `433583`, `434583`, `433582`, `432582`.
- **Run everything:** from `Pipeline\`, `py run_all_properties.py --only <ids>` (see `examples\properties.json`). View the site from the repo root with `python -m http.server 8000 --directory UI`, then open http://localhost:8000.
- **Checks at handover:** 278 pipeline tests, both UI smoke tests and the 3 local-link tests pass.

## 2. What was done on 3 Dec

1. **Repo cleanup.** Old paths were fixed after the reorganisation. Missing notes were added under `Project Notes/`: CEP9 sharing reply, panel specs, panel count images, the decision-tool plan, the A160 email and the Google Solar script.
2. **Every property on the map has Roof, Sharing and Investment tabs.** That's CEP9, A160, 6 offices and 5 surplus hosts. A100 and Incubadora 165 are "pending" with a reason (see section 5).
3. **Team rules agreed by Breno today:**
   - Every roof except CEP9's is **treated as empty** (existing panels ignored, ASSUMPTION). CEP9 is the only real-panel compare case.
   - Use the **main roof only**, plus lift and plant-room tops. Lower roofs count as terraces (not used).
   - **4 layout choices** for the owner: neat or fill, 540 W or 420 W. Each has its own sharing and investment results. We don't pick the panel count; the owner does. The site opens on neat 540.
   - Battery (C) is always worked out. It says "not useful" when there is no surplus.
   - Neighbours are searched within **100 m first**, measured **edge to edge**. The legal route has **no 5-guest cap** and adds guests until less than 5% of the solar is left (ASSUMPTION).
   - Public buildings (schools, sports) open on **"legal, no fee"**, because CEP9 pays no manager fee (CEP9 email, 27 Nov 2026). Offices use €25 per member (ASSUMPTION).
   - When no LiDAR tile covers a building, the tool falls back to **PVGIS only**, with an asterisk note. On our two checked roofs this gave 49% and 90% more kWh, so treat it as rough.
4. **Office demand** = Catastro office m² × 79 / 97 / 115 kWh/m² (EMAS statement, R13 p75, low/base/high) × the office hourly shape from our Barcelona pseudo-demand dataset.
5. **Surplus hosts.**
   - 25 public schools and sports centres in and around Poblenou were screened (list: `Pipeline/examples/poblenou_host_candidates.csv`; source: Ajuntament's Sant Martí facilities guide, Dec 2020).
   - 15 were located. The best 5 without a pool were run in full on LiDAR.

## 3. Main findings

- **Multi-storey offices use all their own solar** (P180's roof covers about 14% of its use). Their best option is always A, and they have nothing to share under today's model. See open item 1 for why this may be too pessimistic.
- **Schools can be real sharing hosts** (base scenario, neat 540, legal, no fee):
  - **Escola Bogatell:** B €69k NPV, 19 guests.
  - **Escola Pere IV:** B €46k, 28 guests.
  - **CEM Bogatell:** B €14k.
  - With the "fill" layouts, the two schools reach €98.6k and €53k.
- **Large sports centres with no neighbours lose money.** CEM La Mar Bella sits by the beach and park: −€148k. Their surplus is sold at the low grid price.
- **Fixed shares waste energy.** With one fixed share every hour, the host can't use more of its own solar in sunny hours, and guests get shares they can't use. Their unused share is credited on their own bills, not the owner's (Escola Bogatell analysis, commit 7c45b84).
- **CEP9 (real case):** B (community) is best at €27,444 NPV with no manager fee. That matches what CEP9 actually does.

## 4. Open items. Sindhu, please say which you'd like to take

| # | Item | Status | Prompt / notes |
|---|---|---|---|
| 1 | **Weekend/holiday schedule + hourly sharing coefficients (proposed default for all buildings except CEP9)** | ON HOLD, waiting for Sindhu's view. About 2–3 h in VS Code | See below |
| 2 | Stop committing big rebuildable files (`Pipeline/data/neighbours/*_legal/demand_hourly.csv`, 60–77 MB) | Agreed, may not be done yet | `.gitignore` + `git rm --cached` |
| 3 | €25 fee member count should match the 40% join rate (now counts 100% of flats: Escola Bogatell 1,078 members, €26,950 a year) | Recommended, may not be done yet | Team decision |
| 4 | 500 m legal search for the surplus hosts | Not run. About 40–60 min | Run after item 1 if it goes ahead, because it changes who has surplus |
| 5 | Sports kWh/m² (40/50/60) is an ASSUMPTION, maybe total energy rather than electricity | Open | Find the 2017 Catalan sports-facilities study and check |
| 6 | A100 (newer than the LiDAR scan) and Incubadora 165 (no office m² in Catastro) | Pending on the site | Use PVGIS-only plus the owner website's m², labelled ASSUMPTION |
| 7 | Smart 22@ and One Parc: existing arrays read as roof obstacles, so too few panels | Check if fixed | Clear the panel cells when the roof is treated as empty |
| 8 | A160 demand uses an older method (your R13–R18 cases), not m² × EMAS like the other offices | Check if aligned | |
| 9 | CEP9: real panel count settled at 108 (block A not in use, ASSUMPTION; 4 Dec 2026); monitoring data | Panel count closed; no more follow-up with CEP9 planned | - |
| 10 | Merge `dec3-all-properties` into the team's main repo | Not done | Pull request from Breno's fork |

### Item 1 in detail (why Breno proposes it)

- **Why the shares were fixed:**
  - CEP9 uses a fixed split set by the City Council.
  - Sindhu's `roi.py` check rightly refuses the battery agent's live hour-by-hour sharing as "legal". Fixed shares were the safe way through that check.
- **Why they should vary for offices and schools:**
  - Our idea is owners closed at weekends giving their solar to neighbours. Fixed shares can't do that.
  - Also, the synthetic office shape barely closes at weekends: weekend midday use is 64% of a weekday (education 41%), from GoiEner meters.
  - Spanish rules allow hourly coefficients set in advance that add to 1 each hour and change at most every 4 months (MITECO FAQ, Orden TED/1247/2021). CEP9 plans to move to them.
  - Coefficients fixed in advance per day type (open day, closed day, August) still respect the legal check.
- **What the prompt adds:**
  - an owner schedule (closed-day base load from a source, or 25% ASSUMPTION);
  - a `host_first_hourly` legal rule;
  - a three-typical-days chart on the Sharing tab;
  - "legal, hourly" next to "legal, fixed" on the Investment tab.
- **Suggested split:**
  1. Build and test on P180 and Escola Pere IV (about 1.5 h).
  2. Rerun all buildings (under 1 h).
- **Prompt:** `Project Notes/plans/vscode-prompt-weekend-sharing-3dec.md` (in this repo).

## 5. Key numbers and sources to know

- Panels: CEP9's real 540 W panel (2279 × 1134 mm, tender 21000033); 420 W residential size (ASSUMPTION).
- Battery: €590/kWh installed (pvb.com 2026, vendor blog). The battery is never the best option at that price.
- Money: 25 years, 5% discount rate (ASSUMPTION). Guest price = PVPC −10%.
- Solar for screening: 77.7 kWh a year per m² of footprint, the median of our LiDAR runs.
- School use: ICAEN 19.54 / 40.69 / 50.84 kWh/m².
- Every source is in `Project Notes/references/SOURCES.md`.
