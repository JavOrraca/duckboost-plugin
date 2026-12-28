---
name: duckboost-export
description: Export a fitted duckboost model as plain DuckDB SQL, check agreement with native predictions, or choose the correct scoring path for raw columns, intervals and imported vendor trees.
---

# Export a scoring query

Start from the actual model and scoring schema. Check the available functions
in the user's DuckDB 2.0.1 session. Work locally on trusted inputs. Keep model
JSON and exported SQL private unless the user requests sharing. Both can
contain learned values. Check output destinations before writing.

| Artifact | Native score | Generate query text |
| --- | --- | --- |
| Numeric list or imported ensemble | `duckboost_predict` | `duckboost_to_sql(model, 'inputs', ['x1','x2'], MAP {'keep_columns':'id'})` |
| Named raw pipeline | `duckboost_predict_raw` | `duckboost_to_sql_raw(model, 'inputs', MAP {'keep_columns':'id'})` |
| Calibrated interval | `duckboost_predict_interval` | `duckboost_interval_to_sql(model, 'inputs', ['x1','x2'], ['id'])` |

- For positional models reproduce preprocessing and feature order. For raw
  models match field names and exact types. For classification preserve the
  class dictionary and threshold separately. Use `'proba':'true'` to include
  class probabilities in positional or raw exports.
- For an external model, use `duckboost_import` on a supported XGBoost JSON
  dump, LightGBM text model or CatBoost JSON. Check original scores on the
  same inputs, including missing values and split boundaries, before export.
- Use one stable, non-NULL unique ID per row. Inspect the entire generated
  statement. Never pass arbitrary supplied SQL to `query`. CLI tables can
  truncate long strings, so fetch the full scalar via a database client.

## Check a self-contained example

This example generates and executes SQL from a known local fit in a fresh
scratch session. Scoring includes a missing value and shuffled IDs.

```sql
LOAD duckboost;
CREATE TEMP TABLE fit AS
SELECT duckboost_train(i * 2, [i], MAP {'n_estimators':'4'}) AS model
FROM range(30) t(i);
CREATE TEMP TABLE inputs AS
SELECT * FROM (VALUES (3, 11.0::DOUBLE), (1, NULL), (2, 4.0)) t(id, x);

SET VARIABLE scoring_sql = (
  SELECT duckboost_to_sql(model, 'inputs', ['x'], MAP {'keep_columns':'id'})
  FROM fit
);
WITH expected AS (
  SELECT id, duckboost_predict(model, [x]) AS native_score
  FROM inputs CROSS JOIN fit
), actual AS (
  FROM query(getvariable('scoring_sql'))
)
SELECT count(*) = 3 AND count(DISTINCT id) = 3
       AND countif(abs(native_score - prediction) <= 1e-8) = 3 AS agrees
FROM expected FULL JOIN actual USING (id);
```

Fetch `SELECT getvariable('scoring_sql');` to obtain the query. In a fresh
DuckDB client without duckboost, recreate only the input relation and run
the returned text. Compare IDs and unrounded scores again. Check every
probability or interval column if present. For class indices compare exactly.
Report mismatches, missing or duplicate IDs, sample size, maximum error,
versions and which checks actually ran. Agreement verifies implementation.
Predictive quality needs a separate comparison on held-out outcomes.

[Worked two-session example](https://javorraca.github.io/duckboost/vignettes/train-predict-export.html)
