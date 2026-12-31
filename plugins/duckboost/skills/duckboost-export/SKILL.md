---
name: duckboost-export
description: Deliver one reusable DuckDB SQL file that scores new raw rows without duckboost. Use for fitted models, saved preprocessing, optional regression bias correction, a binary decision rule, interval export and checks against native predictions.
---

# Score the next batch with one file

Confirm the prediction, the inputs available at that moment, their names and
units, the decision that follows, and a new local destination. Use authorized
data. Keep the model and SQL private. Both can contain training values.
These instructions use DuckDB 2.0.1 and duckboost for fitting. The saved
query runs in plain DuckDB over a table or view called `incoming`.

## Before the final fit

1. Inspect the physical input columns and preserve a fixed local snapshot.
   Check missing markers, invalid or nonfinite numbers, duplicate keys,
   excluded targets and label counts. Identify future information and IDs
   to exclude from training. Use one row per prediction.
2. Reserve test rows before fitting. Preserve time or group boundaries
   where needed. For independent observations, use the same folds throughout
   validation, tuning and final export. Learn imputation and categories
   inside each fit. Confirm the snapshot, row order, seed, input types,
   cleaning and versions still match the validation run.
3. Offer a tuning preview and wait for the user's choice. Freeze the settings
   and any threshold on validation data. Refit once on training and validation
   rows, excluding calibration rows, and recompute the simple baseline on
   the same rows. Test once. If the final fit already exists, reuse it.

## Fit and verify a penguin example in the CLI

Run from the plugin root or standalone skill folder containing
`data/penguins.csv`. This example starts a fresh DuckDB session after
selection. The [tuning example](https://javorraca.github.io/duckboost/vignettes/tuning.html)
selected 30 rounds, depth 2 and rate 0.1 with a five-gram tolerance.
For another run use its selected values. The file is already clean and
the two missing masses are excluded after numbering the rows. Fold 5
holds the 68 test birds. The training median is the baseline.

If continuing the website example in the same session, start at
`SET VARIABLE mass_sql` with its `birds` and `final_fit` tables.
The generated text includes the cleanup for later batches. Inspect the
text and execute only trusted SQL.

```sql
LOAD duckboost;
SET preserve_insertion_order = true;
CREATE TEMP TABLE birds AS
WITH source AS (
  SELECT row_number() OVER () AS id, body_mass_g::DOUBLE AS mass,
         struct_pack(bill_length_mm := bill_length_mm::DOUBLE,
                     bill_depth_mm := bill_depth_mm::DOUBLE,
                     flipper_length_mm := flipper_length_mm::DOUBLE,
                     island := island, sex := sex) AS features
  FROM read_csv('data/penguins.csv', nullstr='NA', hive_partitioning=false)
)
SELECT *, ntile(5) OVER (ORDER BY hash(id, 42::BIGINT), id) AS fold
FROM source WHERE isfinite(mass);

CREATE TEMP TABLE final_fit AS
SELECT median(mass) AS guess,
       duckboost_train_raw(mass, features, MAP {
         'task':'regression', 'numeric_imputation':'median', 'seed':'42',
         'n_estimators':'30', 'max_depth':'2', 'learning_rate':'0.1'
       }) AS model
FROM birds WHERE fold <= 4;

SELECT count(*) AS test_rows, round(avg(abs(mass - guess)), 1) AS baseline_mae_g,
       round(avg(abs(mass - duckboost_predict_raw(model, features))), 1) AS test_mae_g
FROM birds CROSS JOIN final_fit WHERE fold = 5;

SET VARIABLE mass_sql = (
  SELECT $$WITH clean AS (
  SELECT id,
         try_cast(trim(COLUMNS(['bill_length_mm', 'bill_depth_mm',
                                'flipper_length_mm'])::VARCHAR,
                       E' \t\r\n' || chr(160)) AS DOUBLE),
         nullif(nullif(trim(COLUMNS(['island', 'sex'])::VARCHAR,
                            E' \t\r\n' || chr(160)), ''), 'NA')
  FROM incoming
)
SELECT * FROM ($$ ||
    duckboost_to_sql_raw(model, 'clean', MAP {'keep_columns':'id'}) ||
    ') AS scores;'
  FROM final_fit
);

CREATE TEMP VIEW incoming AS
SELECT id, unnest(features) FROM birds WHERE fold = 5;

WITH expected AS (
  SELECT id, duckboost_predict_raw(model, features) AS native
  FROM birds CROSS JOIN final_fit WHERE fold = 5
), exported AS (
  FROM query(getvariable('mass_sql'))
)
SELECT count(*) AS rows_checked, count(DISTINCT id) AS unique_ids,
       countif(abs(native - prediction) <= 1e-8) AS matches,
       max(abs(native - prediction)) AS max_error_g
FROM expected FULL JOIN exported USING (id);
```

Require 68 checked rows, distinct IDs and matches here. Check the actual
expected count on other data. Report the largest absolute difference.
This checks scoring equivalence. Report predictive quality separately,
including the baseline, model error in grams and any limitations. Say
when the baseline wins.

## Save and replay

Only after approval, check that the destination is new. **COPY can overwrite
files.** In the fitting session save the complete query as one unquoted
field, avoiding display truncation.

```text
COPY (SELECT getvariable('mass_sql')) TO 'my-mass.sql'
  (FORMAT CSV, HEADER false, QUOTE '', ESCAPE '');
```

Start a fresh DuckDB CLI in the destination folder and run the following
commands. Confirm duckboost is absent or unloaded before reporting that
you tested without it. In other clients run the file contents directly.

```text
SELECT count(*) AS loaded FROM duckdb_extensions()
WHERE extension_name = 'duckboost' AND loaded;
CREATE TEMP VIEW incoming AS
SELECT * FROM (VALUES
  ('P101', ' 43.1 ', '17.2', '205', ' Dream ', 'male'),
  ('P102', NULL, '16.2', '216', 'New island', 'NA')
) t(id, bill_length_mm, bill_depth_mm, flipper_length_mm, island, sex);
.read my-mass.sql
```

Match predictions to native scores by unique, non-NULL ID. Check whitespace,
missing values, malformed numbers and unseen categories. Replace `incoming`
for each new batch. This query trims text, treats blanks and `NA` as missing
and uses fitted medians for missing numeric inputs where available. Unknown
categories follow the missing branch. If a workflow joins sheets, converts
units or reshapes columns, repeat those transformations in the query or
document the input view. Report actual saved bytes and keep the training
recipe and data version separately.

## Adapt the SQL

- For binary classification use the same positive label, stratified folds,
  numeric features and cutoff as in duckboost-classification. Drop unused
  columns from the cleaning step. Replace the outer `SELECT *` around the
  generated query with e.g. `SELECT id, prediction AS probability,
  prediction >= 0.5 AS predicted_positive` for a frozen 0.5 threshold.
  Verify decisions exactly. Compare Brier score with the training rate,
  and report misses and false alarms.
- For regression bias correction reserve fold 3 before the pilot. Fit on
  1–2 for validation and 1, 2 and 4 for the final fit. Compute
  `median(mass - duckboost_predict_raw(model, features))` on fold 3 for
  each fit. Add the final finite offset as a numeric literal to the outer
  prediction and verify against adjusted native scores.
- For positional models use `duckboost_to_sql(model, 'incoming', ['x1','x2'],
  MAP {'keep_columns':'id'})` with the training feature order. For calibrated
  intervals use separate calibration rows and
  `duckboost_interval_to_sql(model, 'incoming', ['x1','x2'], ['id'])`.
  Check each probability or bound. Compare imported models against original
  vendor predictions, including missing inputs and split boundaries.

[Worked two-session example](https://javorraca.github.io/duckboost/vignettes/train-predict-export.html)
