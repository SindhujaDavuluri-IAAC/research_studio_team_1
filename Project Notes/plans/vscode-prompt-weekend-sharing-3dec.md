# VS Code prompt: closed-day schedules and weekend sharing (3 Dec 2026)

Paste everything below the line into Claude in VS Code. It can go before or after the "sharing fixes + 500 m" prompt. If both are pending, do this one first.

---

Our core idea is that big owners closed at weekends (and in August, and on holidays) give their solar to neighbours on those days. The tool doesn't show this yet. All offices come out at about 100% self-use because:

1. **The synthetic office shape barely closes at weekends.** In `profiles_per_1kwh_year.csv` the office column's weekend midday use is 64% of weekday midday. Education is 41%. Those are averages of GoiEner meters, many of which are small Basque offices and shops that never fully close.
2. **Legal sharing uses one fixed share every hour**, so the tool can't give guests more on the days the host is closed.

Fix both, so the tool shows weekend and holiday sharing clearly. Commit after each step, don't push, and use the usual house rules (sources or ASSUMPTION, PowerShell without placeholders, ALL CAPS time warning over 30 min).

## 1. Owner schedule input (step 05)

- Add an opening schedule to each building's case: open days (default Mon–Fri), closed August yes/no, Barcelona public holidays (already in step 05), and **closed-day use as % of a normal open day** (base load: servers, fridges, standby).
- Apply it on top of the hourly shape. Keep the yearly kWh the same, so moving use from closed days to open days doesn't change the sourced total. Show it as a scenario switch: "typical (synthetic shape as is)" vs "closed at weekends".
- **Closed-day base load:** find a sourced figure for an office's weekend/night base load as % of weekday use (for example IDAE, ICAEN, CIBSE or a paper on office base load). Add it to `SOURCES.md`. If none is found, use 25% and mark it ASSUMPTION.
- Defaults:
  - offices: closed Sat, Sun and holidays, open in August;
  - schools: closed Sat, Sun, holidays and **July–August** (with the school calendar already in step 05);
  - sports centres: open 7 days, as now;
  - CEP9: unchanged, because it's the real case.

## 2. Hourly sharing coefficients on the legal route (step 07)

- Spanish rules allow sharing coefficients that change by hour, set in advance (MITECO self-consumption FAQ; Orden TED/1247/2021). They must add up to 1 in each hour and can be changed at most every 4 months. CEP9 says it wants hourly coefficients "when we have enough data". Check these sources in `SOURCES.md` and add the exact references.
- Add a legal option `--rule host_first_hourly` to `fixed_shares.py`, or as a sibling, with three day types:
  - on **open days**, the host keeps what it needs, based on the hourly profile for that day type, and guests get the rest;
  - on **closed days** (weekends, holidays, August where closed), guests get almost everything beyond the base load;
  - coefficients are set in advance from the plan year, frozen per day type and hour, and must add to 1 in every hour.
- Keep the guests' unused share separate (not credited to the owner), as now.
- The ROI legal-route check must accept this allocation as a sourced fixed-coefficient type, labelled "hourly coefficients set in advance (ASSUMPTION: our rule, not an agreement)".

## 2b. Make it the default (Breno's decision, 3 Dec 2026)

- For every building except CEP9, the website opens on **"closed at weekends" schedule + "legal, hourly coefficients"**. Owners then see the benefit if their use follows a typical office or school schedule.
- Keep "typical (synthetic shape as is)" and "legal, fixed" one click away.
- Label the default "Assumes a typical office/school schedule and hourly sharing coefficients (allowed by MITECO rules; our rule, not a signed agreement)".
- CEP9 keeps its real fixed split as the default, with hourly available as a "what if" switch.
- Update `SOURCES.md` with this team decision.

## 3. Show it on the website

- **Sharing tab:** a chart of solar vs the host's use for three typical days: an open weekday, a closed weekend day, and an August day. Shade the surplus. Under it, state the kWh a year shared on open days vs closed days.
- A switch for the schedule ("typical" / "closed at weekends") that updates Sharing and Investment.
- On the Investment tab, add "legal, hourly coefficients" next to "legal, fixed" so the owner sees the difference in B.

## 4. Rerun and report

- Rerun every building (offices, A160, the 5 hosts, and CEP9 as the "what if") with "closed at weekends" and the hourly legal route, neat 540, low/base/high. Run the other layouts only if the time estimate is under 30 minutes.
- Report per building:
  - surplus kWh a year on open days and on closed days;
  - guests within 100 m (and 500 m if that search has already run);
  - kWh shared;
  - best option on each route (legal fixed, legal hourly, wired), with NPV and payback.
- Tell me clearly whether any office now becomes a sharing host at weekends.
- Update `ALL_PROPERTIES_RESULTS_3DEC.md`, rerun all tests and both smoke checks, and commit.
