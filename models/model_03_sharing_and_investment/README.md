# Model 3: sharing and investment

Existing foundations are the [energy-balance code](../../models/model_03_sharing_and_investment/step_07_energy_balance/)
and [impact screening code](../../models/model_03_sharing_and_investment/step_08_impact_metrics/). They are
research components, not a validated CEP9 decision engine. Sharing readiness,
participant consent, hourly alignment and financial assumptions remain required.
No output changes an agreement automatically.

The energy-balance function can compare an explicitly supplied fixed agreement
with the existing host-only, equal-share and pre-agreed forecast scenarios.
It requires complete matching hourly participant coefficients summing to one;
this capability is not yet a CEP9 end-to-end result or a separate CLI option.

Tests are in [tests/model_03_sharing_and_investment](../../tests/model_03_sharing_and_investment/).
