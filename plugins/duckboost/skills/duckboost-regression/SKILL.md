---
name: duckboost-regression
description: Predict a number with duckboost in DuckDB, such as cost, demand or minutes. Use to plan a regression, handle mixed columns, compare error on unseen rows, or explain a prediction interval.
---

# Predict a number

Establish the unit, one row's meaning and what is known at prediction time.
For a yes/no event or one of several categories use classification instead.
Use the user's DuckDB 2.0.1 connection. Check setup if duckboost is missing.
Use only authorized local data and temporary objects by default.

1. Inspect the schema with `DESCRIBE SELECT * FROM read_parquet('jobs.parquet');`
   or `DESCRIBE SELECT * FROM read_csv('jobs.csv');`. Count missing or
   nonfinite targets, invalid casts, repeated entities and outliers. Explain
   exclusions. Avoid exposing individual records.
2. Remove identifiers, outcome proxies and information that arrives too late.
   Hold out later dates for future predictions or whole entities for new
   customers. Reserve test rows before fitting preprocessing. Use a seeded
   row split only for independent observations. Check split counts.
3. Decide what a costly miss means. MAE measures average absolute error in
   the original units. RMSE gives larger misses more weight. Compare on the
   same test rows against a training median for MAE or training mean for RMSE.

## Try a small mixed-column example

The synthetic quote below uses equipment type and age at booking. Run in a
fresh session. Adapt the columns and split to the real question.

```sql
LOAD duckboost;
CREATE TEMP TABLE jobs AS
SELECT i AS id, if(i % 3 = 0, 'pump', 'fan') AS device,
       (i % 17)::INTEGER AS age_years,
       (40 + 6 * (i % 17) + 35 * (i % 3 = 0)::INT + i % 11)::DOUBLE AS cost
FROM range(300) t(i);

CREATE TEMP TABLE parts AS
FROM duckboost_initial_split('jobs', prop := 0.8, seed := 7);

CREATE TEMP TABLE fit AS
SELECT median(cost) AS guess, duckboost_train_raw(
  cost, struct_pack(device := device, age_years := age_years),
  MAP {'task':'regression', 'numeric_imputation':'median', 'n_estimators':'30'}
) AS model FROM parts WHERE split = 'train';

WITH scored AS (
  SELECT cost, guess, duckboost_predict_raw(model,
    struct_pack(device := device, age_years := age_years)) AS estimate
  FROM parts CROSS JOIN fit WHERE split = 'test'
)
SELECT count(*) AS test_rows, avg(abs(cost - guess)) AS baseline_mae,
       avg(abs(cost - estimate)) AS model_mae FROM scored;
```

Raw models (duckboost 0.1.0+) store training dictionaries and optional
medians. Match required field names and DuckDB types. Unseen strings take
the missing branch. For numeric features use `duckboost_train(y, [x1, x2])`,
`duckboost_predict(model, [x1, x2])` and
`duckboost_evaluate_agg(model, y, [x1, x2], MAP {'metric':'mae'})`.
Preserve feature order. Use quoted strings for option values.

If tuning, reserve validation rows for settings and early stopping, then
measure on untouched test rows once. Training buffers rows in memory, so
check size before scaling. For a range, use three positional quantile fits,
separate calibration data, `duckboost_calibrate_interval` and
`duckboost_predict_interval`. Report observed coverage and width together.
See the [interval example](https://javorraca.github.io/duckboost/vignettes/prediction-intervals.html).

Give the row counts, baseline and model error in the user's units. Explain
when the baseline wins or the sample is too small. Provide repeatable SQL
and record features, split, seed, engine and extension versions.
