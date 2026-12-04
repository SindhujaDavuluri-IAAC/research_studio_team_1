# Step 07: Match and share (one optimiser)

**Question this tool answers:** of all the buildings within reach of the roof, which group should share its solar, so that the most energy is used and the least is sent back to the grid?

**Roadmap:** input = G[h], all D[i,h], coefficient and contract constraints â†’ output = allocation per hour, allocated kWh, export.

Steps 07 (find neighbours) and 08 (share energy) used to be separate: step 07 took the closest few buildings, step 07 shared the power among them. Now `optimise.py` does both in one go. It takes **every** building within reach and tries **many combinations** of them, hour by hour for the whole year, and keeps the combination that

1. **wastes the least solar** (the most kWh used by the host and the guests together; waste = sent to the grid), then
2. **earns the owner the most money**.

A building only counts if it adds at least 250 kWh a year of used solar on top of the others, and a group has at most 6 guests (both **ASSUMPTIONS**; the first is the stopping rule of the team's matchmaker diagram). No guest ever pays more than the grid: guests pay (1 âˆ’ discount) Ã— the PVPC of every hour.

```
python -m step07_share_energy.optimise --host-dir data\host\cep9 --lat 41.404361 --lon 2.2 --candidates-csv examples\cep9_members.csv --mode wired --max-distance 2000 --join-rate 1 --out data\match\cep9_wired
python -m step07_share_energy.optimise --host-dir data\host\cep9 --lat 41.404361 --lon 2.2 --candidates-csv examples\cep9_members.csv --mode legal --max-distance 2000 --join-rate 1 --out data\match\cep9_legal
```

Leave out `--candidates-csv` to search Catastro for every plot within reach (needs internet, from a laptop).

## Two ways of sharing (`--mode`)

| | `wired` (default) | `legal` (Spain, RD 244/2019) |
|---|---|---|
| Connection | guests wired directly to the host's panels | **no wires**: shared through the grid; each member's share is registered with the distributor |
| Reach | 100 m | 100 m as well (team decision, 4 Dec 2026). Wider ranges are available on request as a service (Spanish rules allow up to 5 km for solar up to 5 MW, RDL 7/2026); not coded here |
| Who gets the solar each hour | whoever needs it: host first, then guests | **a fixed share (beta)** per member for the whole year, set in advance from each one's use in sunny hours |
| Unused share | goes to the next building in need | goes to the grid |
| Works outside Spain | yes | no |
| Battery | yes (`battery_agent.py`) | no: compare with `allocation.py` and `agreed_shares.py`; option B for step 08 from `fixed_shares.py` |

Use `legal` for central Barcelona, where buildings are close but cables across streets are not realistic.

## How the search works

With few buildings, every combination is tried (exhaustive). With many, it starts from the best single building, adds, removes and swaps buildings until nothing improves, and repeats from 300 random starting groups. The output says how many different groups were worked out (`tried`). Each group is scored by the kWh used minus 250 kWh for every building in it (so a building that adds little is not worth including).

## What it writes (in `--out`)

- `match_summary.json`: every candidate with distance and fit; the number of groups tried; the host alone, the best group and the top 10 groups with kWh used, kWh to the grid, owner money and guests' savings; what each building in the best group adds
- the chosen group in step 07's format (`shortlist.csv`, `candidate_buildings.geojson`, `demand_hourly.csv`), so the next tools run on it unchanged

## Result on the CEP9 Institut (modelled; building use is an estimate, not meters)

| | Solar used | To the grid | Owner â‚¬/yr | Guests save â‚¬/yr |
|---|---|---|---|---|
| Host alone | 59% | 28,891 kWh | 6,728 | 0 |
| Best group, wired | 99% | 985 kWh | 8,090 | 276 |
| Best group, legal (fixed shares) | 94% | 4,305 kWh | 7,530 | 658 |

In both modes the best group is all 4 members (fire station, Maria Espinalt, Can Felipa, 30 homes). Only 4 buildings were in the list, so every one of the 16 groups was tried: the search is built for dozens of candidates and has not yet been run on a full Catastro search around a roof. The fire station adds the most (about 6,300 kWh used a year). Note that the legal mode here is *our* simple fixed-share rule; CEP9's real shares are not published.

## Hourly coefficients on the legal route (4 Dec 2026)

`fixed_shares.py --rule host_first_hourly --host-kind office` works out the host-first shares for each day type
(open / closed day of the host's schedule) and hour: 2 x 24 coefficients per member, each hour adding up to 1,
frozen on the base scenario (`--shares-from` repeats the table in low and high). Allowed by RD 244/2019 Anexo I as
amended by Orden TED/1247/2021 (BOE-A-2021-18706, quoted in SOURCES.md); our proposed table, not a signed agreement.
It writes `hourly_coefficients.csv` next to `fixed_share_summary.json`; step 09 copies the base table to
`UI/data/coefficients/`. The distributor's `.txt` (CAU_year.txt: CUPS;hour 1-8760;coefficient) is not written.

    py -m step07_share_energy.fixed_shares --host-dir data\host\p180__closed_base --neighbours-dir data\neighbours\p180__closed_base_legal --prices-dir data\prices\p180__closed_2025 --rule host_first_hourly --host-kind office --communities --out data\sharing\p180__closed_base_hourly

### Partner search on the hourly route (`--communities`, 4 Dec 2026)

1. **Count** every eligible neighbour within the distance limit (100 m; `--max-distance-m` only sets the printed
   number) and keep that total (`community.candidates` and `community.found`).
2. **Rank greedily.** Start from the host alone. Each round, try every neighbour not yet chosen, work out the hourly
   host-first coefficients again for the host + chosen + that neighbour, and add the one that raises the solar used
   (host + guests, kWh a year) the most. Stop when 5 are chosen or the best next one adds under 250 kWh a year. Ties
   (same whole kWh) go to the closer building. Both 5 and 250 kWh are ASSUMPTIONS (SOURCES.md).
3. **Evaluate the subsets** of the chosen partners only: 31 for 5 (2^5 - 1), no local search
   (`community.subsets`: members, shared kWh, host's own use, to the grid, owner's sales and guests' saving at
   typical-year prices).
4. **Default N = 5** (all chosen); fewer if the search stopped early. The investment tab uses it.

It prints `N found within X m, top 5 shown` and the top 5 with distance, kWh used and money. This is a direct
hourly-absorption calculation on synthetic demand, not a prediction model; the shared kWh are modelled, not measured.
The fields the website already reads are kept: `ranking` (now the greedy order, plus `added_kwh`, `used_kwh`,
`owner_sales_eur`, `guest_saving_eur`), `communities` (top 1 ... N), `default_n`, `candidates`.

`run_all_properties.py` runs this for the main layout (540_neat) with the typical and closed-weekends schedules;
`--all-layouts` (or `--layouts all`) runs the full grid of 4 layouts.

## After the group is chosen

1. **`battery_agent.py`**: runs the battery for the host and its guests (wired mode). How it decides is in [step 06's README](../step06_prices_and_battery/README.md#how-the-battery-controller-decides). Every day it plans 48 hours ahead, carries out 24 and plans again. Goals in order: waste no solar, most money for the owner, no guest pays more than the grid.

   ```
   python -m step07_share_energy.battery_agent --host-dir data\host\cep9 --neighbours-dir data\match\cep9_wired --prices-dir data\prices --out data\sharing\cep9
   ```

   It checks the battery size again with the guests, runs the chosen size on the real 2023, 2024 and 2025 prices and the typical year, and tests the price forecast by money. Options: `--type nmc`, `--guest-discount 0.10`, `--no-export`, `--battery-kwh 20`. Outputs: `battery_agent_summary.json` and `decisions_hourly.csv` (every hour: solar, price, battery, export and each building's sources; training data for a future learned controller). **Limitation:** the plan uses each building's *predicted* use and is carried out as planned; a real controller would correct itself every hour with meters.

2. **`allocation.py`**: the Spanish sharing-law options with betas (no battery): `host_only` (host = 1), `fixed` (one beta per participant for the year) and `hourly` (a beta per hour, agreed in advance from predicted use; allowed by RD 244/2019's hourly coefficient file). `--actual` tests betas made from predictions against real meter data. Outputs: `allocation.csv`, `allocation_summary.json`, `betas_hourly.csv`.

3. **`agreed_shares.py`**: CEP9's own terms, fixed shares agreed in advance and free power, for comparison with our tool.

4. **`fixed_shares.py`** (2 Dec 2026): option B on the **legal route** for step 08, with fixed shares every hour. Each member gets share Ã— output, uses what it needs, and the rest goes to the grid. The owner gets the host's own use, what the guests pay (default 90% of the grid price) and grid compensation for the host's unused share only. A guest's unused share is credited on its own bill (ASSUMPTION). No battery: there is no B+C on the legal route (team decision, 2 Dec 2026). Step 08's `roi.py` accepts it on the legal route only with `--shares-source`.

   ```
   python -m step07_share_energy.fixed_shares --host-dir data\host\cep9 --neighbours-dir data\neighbours\cep9 --prices-dir data\prices --shares host=0.30,maria_espinalt=0.13,can_felipa=0.13,bombers_llevant=0.14,homes_30=0.30 --shares-source "CEP9, email from Cesar Ochoa, 27 Nov 2026" --out data\sharing\cep9_fixed
   ```

   CEP9: 88% of the solar used; 5,628 kWh of the host's share and 3,972 kWh of the guests' shares go to the grid, the same kWh as `agreed_shares.py`. Output: `fixed_share_summary.json`, in the battery agent's layout (`price_years`, `without_battery`, `monthly`), plus `allocation_method` and `shares_source`.

   **Where no agreement exists (A160, 2 Dec 2026): `--rule host_first`** (ASSUMPTION, team decision). Host share = Î£ min(host use, solar) / Î£ solar; the guests split the rest in proportion to their use in sunny hours. Labelled `assumed_fixed_coefficients`: the legal route accepts it, and the website calls it "assumed shares (host-first rule)". **`--shares-from <fixed_share_summary.json>`** reuses another run's shares (frozen), e.g. base shares for the low and high demand scenarios; the member list must be the same. Per-dwelling savings are written for homes with dwellings.

   ```
   python -m step07_share_energy.fixed_shares --host-dir data\host\a160_base --neighbours-dir data\neighbours\a160_base --prices-dir data\prices\a160_2025 --rule host_first --out data\sharing\a160_base_fixed
   python -m step07_share_energy.fixed_shares --host-dir data\host\a160_low --neighbours-dir data\neighbours\a160_low --prices-dir data\prices\a160_2025 --shares-from data\sharing\a160_base_fixed\fixed_share_summary.json --out data\sharing\a160_low_fixed
   ```

   A160 base: host 0.9486, NH hotel 0.0375, ITAEB 0.0098, 18 homes 0.0041; 96% of the solar used.

5. **`candidates.py --all-members`** (2 Dec 2026): keeps every candidate within reach, even with no fit, for a fixed member list (A160: host, NH hotel, 18 social homes, ITAEB).

**Checks** (in the code and the tests): beta â‰¥ 0, betas add up to 1 in every hour with output, used + excess = output, nobody gets more than it uses.

Sources for the rules: RD 244/2019, consolidated text (BOE); CEP9 presentation. See [Project Notes/references/SOURCES.md](../../Project Notes/references/SOURCES.md).

