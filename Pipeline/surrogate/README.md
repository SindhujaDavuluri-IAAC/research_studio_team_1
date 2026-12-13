# AI surrogate: an instant estimate for a new building (experiment)

This is an experiment kept apart from the pipeline. It lives in `Pipeline/surrogate/`, writes to `Pipeline/data/surrogate/` and changes no pipeline file.

## What it does

The full pipeline (steps 01 to 09) takes minutes to hours for a new building: LiDAR, panel layout, PV simulation, demand, the neighbour search and the money. This model learns from the pipeline's own results and gives a rough answer in about 1-2 seconds from a 14-character Catastro reference:

- host self-use share, surplus kWh, kWh shared with guests, kWh left to the grid
- NPV and simple payback for option A (own use + grid) and option B (share with neighbours)
- the recommended option (A, B or C)

Each number comes with a ± range. The output always says: **"AI estimate. Run the full pipeline to confirm."**

## What it learned from

| Data | Rows | What it is |
|---|---|---|
| Real runs (`real_runs.csv`) | 702 | Every finished run on disk for 13 buildings: layouts 420/540 max/neat (main roof and South), demand low/base/high, open or closed at weekends, routes legal / legal hourly / wired. CEP9 is left out (its split is fixed by the real community). The 87 `*_legal_fee0` fee-sensitivity runs are left out. |
| Virtual variants (`variants.csv`) | 5,000 | New cases made by changing the real ones and re-running steps 04, 07 and 08 for real (in-process, 0.24 s each). |

How a variant is made (`make_variants.py`):
- **Roof:** a real building's hourly PV, scaled by 0.5-2.0. # ASSUMPTION: linear scaling, so shading does not change with roof size.
- **Host:** office, school or sports, with floor m2 drawn from the real buildings' range for that kind. Demand = a real host's hourly shape on disk × floor m2 × the step 05 kWh/m2 (office 79/97/115, school 19.54/40.69/50.84, sports 40/50/60 for low/base/high), open or closed at weekends.
- **Guests:** 0-5, drawn from all 449 guests in every building's step 07 shortlist pooled. Their hourly use is rebuilt with step 07's own `demand_for`. # ASSUMPTION: a pooled guest keeps the distance it had to its own host.
- **Route:** legal, fixed shares (`host_first`).
- **Battery:** the base building's step 06 result is kept. Step 08 therefore still picks option C in 1,624 of the 5,000 variants (A 2,527, B 849). Real runs never pick C. C is kept as a label, but treat a C from this model with suspicion (see Limits).

## How accurate it is

The numbers come from `metrics.json` and are scored on the real runs only. "Within 10%" means the estimate is within 10% of the pipeline value. Near zero there is a floor instead (# ASSUMPTION: 1% of the yearly PV kWh, EUR 1,000, 0.5 years, 0.01 share).

There are two checks:
- **GroupKFold:** 5 folds by building, so no building (nor its variants) is in both training and testing.
- **Leave one building out:** for each real building, train on every other building (real runs and variants), then test on its real runs.

| Target | GroupKFold MAE | within 10% | Leave-one-out MAE | within 10% |
|---|---|---|---|---|
| Self-use share | 0.01 | 100% | 0.01 | 100% |
| Surplus kWh | 1,371 | 87% | 1,601 | 87% |
| Shared kWh | 4,950 | 57% | 4,500 | 66% |
| kWh to the grid | 5,640 | 45% | 5,430 | 43% |
| NPV A (EUR) | 5,821 | 58% | 5,391 | 65% |
| NPV B (EUR) | 16,323 | 46% | 15,614 | 51% |
| Payback A (years) | 0.36 | 97% | 0.32 | 98% |
| Payback B (years) | 1.31 | 71% | 1.34 | 69% |
| Recommended option | 72% right | | 76% right | |

For comparison, always guessing B would be right 52% of the time on the real runs.

How to read this:
- **Reliable:** self-use share, surplus kWh, payback A, and NPV A for offices.
- **Rough:** shared kWh, kWh to the grid, NPV B and payback B. These depend on the guests, and the model only sees the guests' count by kind and their total demand, not their hourly shapes.
- **Worst on buildings unlike the rest.** The schools and the small sports centre are the clearest case: with Escola del Bogatell left out, its NPV B is underestimated, and CEM Bogatell's option is right only 44% of the time. See `pred_vs_pipeline.png`.

The ± range in `predict` is the 80th percentile of the GroupKFold error on each model's own scale (share of the yearly kWh, EUR per kWp, or years). It covers about 4 in 5 cases overall and is too narrow for unusual buildings.

What drives the answers (`feature_importance.png`, permutation importance):
- the demand/production ratio drives self-use, surplus, NPV A and payback A;
- the guests' total demand and the route drive NPV B and payback B;
- kWp, the demand ratio and kWh/kWp drive the recommended option.

Payback is capped at 25 years, the panel life in step 08. The pipeline's simple payback reaches thousands of years when an option barely earns, so 25 means "does not pay back within the life".

## Checked on two real buildings

`predict --check` (Catastro inputs only, median guests; the pipeline column is the real run on the main layout, base demand, open weekends, legal route):

| | P180 estimate | P180 pipeline | Pere IV estimate | Pere IV pipeline |
|---|---|---|---|---|
| kWp | 110.1 | 97.2 | 99.0 | 108.0 |
| Self-use share | 1.00 | 1.00 | 0.47 | 0.43 |
| Surplus kWh | 514 | 137 | 66,567 | 78,475 |
| NPV A (EUR) | 92,128 | 95,616 | 22,760 | 20,505 |
| NPV B (EUR) | 90,956 | no guests | 59,573 | 60,917 |
| Payback A / B (years) | 6.7 / 6.8 | 6.2 / – | 10.1 / 7.8 | 10.5 / 7.9 |
| Option | A | A | C | B |

With `--find-guests`, Pere IV gets its real 100 m neighbours from step 07's Catastro search and the option becomes B (97.5%), matching the pipeline. The run time is 1.2-1.7 s, or about 9 s with `--find-guests`.

## Limits

- **It copies the pipeline, so it cannot be more accurate than the pipeline.** Every assumption in steps 02-08 (synthetic demand, PVPC prices, costs.csv, the host-first share rule) is inside it.
- **Option C is not to be trusted.** Real runs never pick C. In the variants C only appears because a building's battery result is reused for a different host. Read a C as "A or B, look at the battery in the full run".
- **Linear PV scaling.** A roof twice as big gets exactly twice the hourly PV, with the same shading. Orientation and shade of a new roof are not seen. `predict` uses median kWh/kWp (1,265) for every new roof.
- **Roof size from the footprint.** usable m2 = footprint × 0.721 and kWp = usable m2 × 0.0966 (# ASSUMPTION: medians of the 13 real buildings). Heritage, roof plant and odd shapes are not seen.
- **Only 13 real buildings**, all in Poblenou, and only 3 kinds (office, school, sports). Anything else is extrapolation.
- **Variants use the legal route only**, so estimates for `--route wired` or `legal_hourly` rest on the real runs alone.
- **Guests in the variants follow a typical week** (no closed-at-weekends guest schedule), and pooled guests keep their old distance.

## Commands

Run from `Pipeline/`. Set `PYTHONUTF8=1` on Windows, because `status.json` holds accented names.

```
py -m surrogate.collect_runs                       # step 1: real runs -> data/surrogate/real_runs.csv
py -m surrogate.make_variants --max-variants 5000  # step 2: variants -> variants.csv (about 20 min; --max-hours, --seed; restarts skip saved rows)
py -m surrogate.train                              # step 3: models, metrics.json, charts (about 3 min)
py -m surrogate.predict --catastro 3241427DF3834A --kind school
py -m surrogate.predict --catastro 2936566DF3823F --closed-weekends --guests 3 --guest-demand-kwh 400000
py -m surrogate.predict --catastro 3241427DF3834A --find-guests   # step 07's 100 m search instead of the median guests
py -m surrogate.predict --check                    # P180 and Escola Pere IV next to their pipeline results
py -m pytest tests/test_surrogate.py               # offline test: 20 variants, train, predict
```

`predict` needs internet for Catastro and writes `data/surrogate/predict_<ref>.json`. `--find-guests` keeps its own copy of step 07's Catastro cache in `data/surrogate/catastro_cache.json`.
