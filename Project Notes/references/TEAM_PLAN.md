# Team plan and work update (2 Dec 2026)

**Tentative plan (Google Doc, team drive; generated with Codex):**
https://docs.google.com/document/d/1NuF__tfc-JCplBe91tzCI3PzIlmbBrE_/edit?usp=drive_link&ouid=111962586964042662057&rtpof=true&sd=true

The document is on the team's Google Drive, so opening it needs a team account. Its content is not copied here. Use it to agree on what we can realistically achieve, and stick to it.

**Integrated repository (UI, models):** https://github.com/SindhujaDavuluri-IAAC/rooftops_repowered_v2. In this clone it is the fetch-only git remote `sindhuja`:

```
git fetch sindhuja main
```

## Work update (as shared in the team, pasted by Breno on 2 Dec 2026)

1. Integrated all models into one repo. Updated the UI to the new requirements, but the design still needs to change. Ran out of tokens, so the screens will be designed by hand and the UI code updated later.
2. Set up everything to make the synthetic schedules, but not confident how well they will work. The same issue every week: the idea gets updated, but there is no solid method to test and prove it.
3. Ran the solar prediction model from Breno's pipeline locally. It still shows an error, but it is taking good shape.

**The models we need:**

| # | Model | Status (2 Dec 2026) |
|---|---|---|
| 1 | PV potential of a roof (PVGIS and Breno's pipeline) | Working well. Can improve, but not the priority now. |
| 2 | Energy-sharing guests, from synthetic hourly consumption datasets of different building types: an XGBoost model to compare the datasets and predict the best sharing partners | Datasets not generated; model not trained or tested. **The major gap: priority now.** |
| 3 | Decision model: the best investment plan for the user, with the benefits or losses of wires, batteries and other scenarios | No development yet. After model 2. |
| 4 | Finish the UI with the updated predictions, and apply the models to different buildings on the map | After models 2 and 3. |

All of this was decided the week before, but not developed yet.

**Demand dataset format (for model 2):** [DEMAND_DATA_CONTRACT.md](DEMAND_DATA_CONTRACT.md). Check a file with `python -m step05_forecast_demand.demand_dataset check <file>` before sharing it.

## How the Breno pipeline relates (for the plan)

- **Model 1:** steps 01-03 (`Pipeline/step01_select_host` to `step03_simulate_generation`), block-first layouts calibrated on CEP9 and tested on A160 (step 03 README).
- **Model 2:** step 05 trains a demand-profile model (`step05_forecast_demand/train_profile_model.py`), and step 07 matches guests (`step07_share_energy`). Both are rule-based or simple models today, not the XGBoost partner model planned above.
- **Model 3:** step 08 compares A grid / B neighbours / C battery / B+C over 25 years (`step08_compare_investment/roi.py`). It is a calculation, not a trained decision model.
- **UI:** `UI/index.html` is the owner view, with the organisation and design of the integrated repo's `UI/design/web2-reference`. `UI/research.html` keeps every step in detail.


