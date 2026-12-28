---
name: duckboost-setup
description: Check, install, load or troubleshoot the duckboost community extension in DuckDB 2.0.1 LTS. Use for first-time setup, version mismatches, missing functions or checking which trainers are available.
---

# Set up duckboost

Use the DuckDB connection the person will actually work in. An app, a Python
environment and the CLI may use different engines. For a status question,
inspect first and report what is present. Only install or update software
when the request covers that change. The plugin itself grants no access.

## Inspect before changing anything

```sql
SELECT version() AS engine;
PRAGMA platform;
SELECT installed, loaded, extension_version, installed_from, install_mode
FROM duckdb_extensions() WHERE extension_name = 'duckboost';
```

- Target DuckDB **2.0.1 LTS**. A 1.x process cannot load this build.
  If DuckDB is missing and installation is requested, use the project's
  environment manager. For Python, a new isolated environment with
  `python -m pip install "duckdb==2.0.1"` is one option. For the CLI use
  the [2.0.1 release](https://github.com/duckdb/duckdb/releases/tag/v2.0.1)
  or `python -m pip install "duckdb-cli==2.0.1"` in an isolated environment.
  Avoid replacing the user's system client. Verify the running engine again.
- No row can mean absent. On a [supported platform](https://duckdb.org/community_extensions/extensions/duckboost),
  for an authorized install run `INSTALL duckboost FROM community;` once.
  This downloads third-party native code with the process's privileges.
  Keep signature checks enabled. Respect policies on community extensions.
- If already installed, load the existing trusted build in the current session.
  Check unexpected origins with the user. A statically linked build needs no download.
  For an explicitly requested community update use `UPDATE EXTENSIONS (duckboost);`
  and restart the client. Repeating INSTALL can reuse cached binaries.

## Verify in the same client

```sql
LOAD duckboost;
SELECT version() AS engine, extension_version, loaded
FROM duckdb_extensions() WHERE extension_name = 'duckboost';
SELECT backend, training_supported FROM duckboost_backends();
SELECT DISTINCT function_name FROM duckdb_functions()
WHERE starts_with(function_name, 'duckboost_') ORDER BY 1;

WITH fit AS (
  SELECT duckboost_train(i * 2, [i], MAP {'backend':'native'}) AS model
  FROM range(20) t(i)
)
SELECT isfinite(duckboost_predict(model, [7])) AS can_predict FROM fit;
```

Report versions, platform, source, the smoke test and anything still blocked.
The native trainer appears as `reference`. XGBoost and LightGBM training
require custom builds. CatBoost is import only. A source build may show a hash.

duckboost 0.2.0 bundles an offline guide. If `duckboost_agent_guide` is listed,
fetch `SELECT duckboost_agent_guide();` in the loaded session and use it for
the simulated deliveries or a modeling walkthrough. CLI agent mode clips
long cells. For a complete copy use
`duckdb -bail -list -noheader -c 'LOAD duckboost; SELECT duckboost_agent_guide();'`.
In DuckDB Python 2.0.1 use `con.sql("SELECT duckboost_agent_guide()").fetchall()[0][0]`.
With `con.execute(...)`, consume the full result before the next query on the connection.
If the function is absent, as on 0.1.1, use the
[online guide](https://javorraca.github.io/duckboost/AGENTS.md) or the other
local skills. The skills work without an extension upgrade.

For errors, distinguish version or platform mismatch, network restrictions,
missing permissions and stale sessions. Return the relevant error with
credentials redacted. Never work around failures by disabling verification,
force-installing an unknown binary or silently changing unrelated extensions.
