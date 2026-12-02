# Tests

Run all tests from the project root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

Tests are grouped by `model_01_solar`, `model_02_demand`,
`model_03_sharing_and_investment`, `common`, and `ui`. Browser smoke checks
and their setup are separately documented in [ui/README.md](../ui/README.md).
