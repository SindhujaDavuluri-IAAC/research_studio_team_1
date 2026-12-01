# External project references

`breno_pipeline_snapshot/` is a local copy of `breno_pipeline/` from the team repository's `Breno-Pipeline` branch at `dd50766ab5af028ffa1b4e5e56f0b81ae6f4dc5f`: https://github.com/iaac-maai/Rooftops_RePowered_OperableFutures2026_Team1/tree/Breno-Pipeline/breno_pipeline . It preserves the upstream structure, code, published derived data, CEP9 examples, tests and sources. Upstream `.gitignore` files are omitted so the copied reference data can be reviewed; the trained `model.joblib` is stored instead at `pipeline/models/references/breno_goiener/model.joblib` with SHA-256 `a1cfb067dae1d3e90fe0a422a10577c92b5c18673bc5b43c8a488acfe7ca3c41`. Do not load an untrusted model pickle without reviewing its origin. See [review](../reports/BRENO_PIPELINE_CEP9_2026-12.md).

`breno_pipeline_latest/` is the separate shallow checkout used for the import; its `.git` directory makes it a local reference, not a component committed by the parent repository. Its duplicate `breno_pipeline/` subtree was removed after a byte-level comparison with the retained snapshot; Git inside the checkout consequently shows those files as deleted. Its distinct top-level `pipeline/` and websites remain. The snapshot is not wired into the production data-readiness gates. See the [selection and duplicate review](../docs/MODEL_SELECTION.md).

`breno_research_studio_v2/` is a separate shallow clone of Breno's public repository, downloaded 20 November 2026 from https://github.com/brenosouzasader-arch/research_studio_team_1_V2 at commit `825538f0a622af6aa9bf08af4059b7f3071c8c40`. It is a reference copy, not an integrated dependency or a source of validated A160 results. Its separate `.git` directory means its contents are not automatically included in this project's Git commits; use the URL and commit to reproduce it.

Useful starting points:

- `docs/SOURCES.md`: source register, dataset descriptions and assumptions.
- `pipeline/step05_forecast_demand/`: Barcelona aggregate processing, synthetic profiles and Spanish meter-model experiment.
- `pipeline/examples/demand_model/`: derived daily averages, hourly shapes and reported model evaluation; these are not A160 or CEP9 meter records.
- `pipeline/examples/cep9_actual.json`, `cep9_members.csv`, `cep9_hourly.csv` and `cep9_both/`: earlier CEP9 information and modeled examples. **The two-roof attribution in this older checkout was corrected:** the team’s subsequent CEP9 correspondence places all 108 reported panels on the Institut roof. Use the latest snapshot and [CEP9 review](../reports/BRENO_PIPELINE_CEP9_2026-12.md).
- `pipeline/step04_read_host_demand/`, `step06_prices_and_battery/`, `step07_share_energy/` and `step08_compare_investment/`: candidate host, storage, sharing and economic methods for later review.
- `website/`: public demonstration and its generated data; `pipeline/README.md` describes execution.

The clone contains committed files only. The upstream `.gitignore` excludes raw LiDAR, large downloads and `pipeline/data/`; the original meters and external source datasets are not downloaded by cloning. Check each source's license and provenance before reuse; no repository-wide license file was found at the clone root. Review assumptions, temporal alignment, legal eligibility and conservation before integrating any code or results. Preserve this project's actual-versus-hypothetical PV safeguards and trained artifacts.
