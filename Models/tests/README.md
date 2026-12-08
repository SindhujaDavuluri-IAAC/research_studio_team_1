# Model-specific tests

The active pipeline regression suite is kept in `Pipeline/tests/` because its modules and fixtures run from the `Pipeline/` working directory. Daria's focused demand-baseline tests are under `model_02_demand/daria_baseline/`.

From the project root, run the active suite with `Set-Location Pipeline; python -m pytest tests`. Daria's reference tests add the separate baseline package to Python's import path using their local conftest.

Run those separately from the project root with `python -m pytest Models/tests/model_02_demand/daria_baseline`.

