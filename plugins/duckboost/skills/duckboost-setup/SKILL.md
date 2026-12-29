---
name: duckboost-setup
description: Check, install or troubleshoot duckboost in the user's DuckDB session. Use for first-time setup, missing functions, compatibility issues and a local Palmer penguins smoke test.
---

# Check whether duckboost is ready

Start in the app, notebook or terminal the person will actually use. Installing
a skill gives the agent instructions. Running SQL still needs a DuckDB client
and permission to use it. For a status request, inspect first. Only install or
update software when requested.

## Inspect the connection

```sql
SELECT version() AS engine;
PRAGMA platform;
SELECT installed, loaded, extension_version, installed_from, install_mode
FROM duckdb_extensions() WHERE extension_name = 'duckboost';
```

- Target **DuckDB 2.0.1 LTS**. A 1.x process cannot load this build. If asked
  to install DuckDB, use the project's environment manager. In a fresh Python
  environment, use `python -m pip install "duckdb==2.0.1"` for Python or
  `python -m pip install "duckdb-cli==2.0.1"` for the CLI. Check the engine
  in the actual session again.
- No row may mean absent. For an authorized install on a
  [supported platform](https://duckdb.org/community_extensions/extensions/duckboost),
  run `INSTALL duckboost FROM community;` once. This downloads native
  third-party code. Keep signature checks enabled and respect local policies.
- If installed from a trusted source, load it in each new session. Check
  unexpected sources before loading. Static builds need no download.
  For a requested community update use `UPDATE EXTENSIONS (duckboost);` and
  restart the client. Repeating INSTALL can reuse cached binaries.

## Try a prediction

Locate `data/penguins.csv` in the plugin root (two levels above this skill
folder) or inside the standalone skill folder. Run from that root or use
the file's absolute path. The bundled data needs no download. This checks
whether a model can produce a number. It does not measure accuracy.

```sql
LOAD duckboost;
SELECT version() AS engine, extension_version, loaded
FROM duckdb_extensions() WHERE extension_name = 'duckboost';
SELECT backend, training_supported FROM duckboost_backends();
SELECT DISTINCT function_name FROM duckdb_functions()
WHERE starts_with(function_name, 'duckboost_') ORDER BY 1;

WITH birds AS (
  FROM read_csv('data/penguins.csv', nullstr='NA', hive_partitioning=false)
), fit AS (
  SELECT duckboost_train(body_mass_g, [flipper_length_mm],
    MAP {'task':'regression', 'backend':'native', 'n_estimators':'5'}) AS model
  FROM birds WHERE body_mass_g IS NOT NULL AND flipper_length_mm IS NOT NULL
)
SELECT isfinite(duckboost_predict(model, [200])) AS can_predict FROM fit;
```

Report the versions, platform, source and whether prediction succeeded.
The native trainer appears as `reference`. XGBoost and LightGBM training
require custom builds. CatBoost is import only. Source builds may show a hash.

If listed, `SELECT duckboost_agent_guide();` gives the offline guide in
duckboost 0.2.0 and later. CLI agent mode clips long cells. For the full text run
`duckdb -bail -list -noheader -c 'LOAD duckboost; SELECT duckboost_agent_guide();'`.
In DuckDB Python 2.0.1 use `con.sql("SELECT duckboost_agent_guide()").fetchall()[0][0]`.
Consume `con.execute(...)` results before another query. With 0.1.1, use the
[hosted guide](https://javorraca.github.io/duckboost/AGENTS.md) or local skills.

For failures, check the extension build, platform, network, permissions and
session. Redact credentials in errors. If the environment cannot load
extensions, give a runnable script for a compatible local client and say
which checks remain unverified.
