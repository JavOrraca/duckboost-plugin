---
name: duckboost-tune
description: Offer a quick fit or an optional hyperparameter search for duckboost regression and classification. Compare validation error, actual trees and scoring SQL size on a small sample of the user's own data before the final fit.
---

# Is a bigger model worth it?

Ask what a useful improvement would be in the user's units. Explain that more trees or deeper trees can fit more detail and produce longer SQL. A lower learning rate makes each tree change the answer less. Show these choices in everyday language before spending the user's time.

- **Quick** keeps the initial settings (30 trees, depth 3, learning rate 0.1). Skip the search if requested.
- **Balanced** compares six combinations of 30, 60 or 100 trees and depth 2 or 3 at 0.1.
- **Thorough** compares eighteen combinations, adding depth 4 and the slower rate 0.05. Suggest it only if a plausible improvement is worth the extra fits.

Offer “Would you like a preview on a sample of your data before you decide?” Show the three representative fits as a preview, never as winners of those searches. Get a choice before a larger run. Stop if there's no meaningful validation sample.

## Measure on their data

Follow duckboost-prepare. Verify DuckDB 2.0.1 and duckboost with duckboost-setup. Keep a fixed local snapshot and the same split, features, metric, threshold, preprocessing and model seed for every candidate. Never send rows to an external service. If you cannot run the pilot, give runnable instructions and label all numbers as examples.

For independent rows in a clean CSV, run from the plugin root with Python 3.10+ and the DuckDB CLI. In a standalone skill upload use `scripts/tune.py` from its folder. Substitute the authorized file and approved fields. Read duckboost-export for the input contract. The helper scans the CSV and checks a local file fingerprint for each candidate. It fits on a seeded sample of up to 2,000 training and 1,000 validation rows per fit. Keep the same snapshot for tuning and final export. For a smaller development-only sample, use custom SQL that preserves the original test assignment.

```sh
python3 skills/duckboost-tune/scripts/tune.py data/penguins.csv \
  --target body_mass_g --numeric bill_length_mm bill_depth_mm flipper_length_mm \
  --categorical island sex --plan preview
```

For binary classification use `--target species --positive Gentoo` with the same three numeric inputs and omit `--categorical island sex`. Replace `preview` with the agreed `quick`, `balanced` or `thorough` plan. The helper returns JSON and never writes a model or reports test scores. Keep the original file order. Like the export helper, it uses the first three of five shuffled folds for fitting, the fourth for validation and reserves the fifth for testing.

For optional regression bias correction, decide **before** previewing and use `--calibrate` on every call including the final export. Fold 3 then stays separate for estimating a median residual adjustment. Compare candidates on fold 4 as usual.

For a custom incoming key, pass the same `--id bird_tag` to both helpers so the measured SQL includes that key. With permission, redirect the agreed plan's JSON to a new private file with `> pilot.json`. Pass `--pilot-report pilot.json` to `workflow.py` at export. It checks that the CSV fingerprint, headers, cleaning, split counts, versions, threshold and chosen settings match a validation run before the final fit. Keep reports local because they include field names and the positive label.

**Show a compact table.** Include settings, actual trees, UTF-8 bytes of the complete scoring SQL, training and validation counts, baseline and validation error. Explain mean absolute error (MAE) as the average miss in grams, or Brier score as the average squared gap between a probability and the 0/1 outcome. Lower is better for both. For binary predictions include misses and false alarms at the same threshold. Ask how much each mistake costs before adjusting that threshold on validation data.

For new customers or future dates, use group or time boundaries instead of these random folds. For multiclass use a stratified split, training-only label mapping, log loss and per-class recall. Count actual fitted trees across classes. Use SQL for these cases. For small or noisy improvements repeat on multiple development folds, relearning preprocessing in each fold. Report variation. Prefer the simplest fit within a meaningful margin of the best score and say when the baseline wins.

## SQL-only preview

This example uses all 206 eligible training birds and the same 68 validation birds in each comparison. It measures the raw model's SQL only. The Python helper also includes cleaning and output rules, so its byte counts differ. Run from the plugin directory with the bundled CSV. Change the input and split only after checking what a row means.

```sql
LOAD duckboost;
SET preserve_insertion_order = true;
CREATE TEMP TABLE development AS
WITH source AS (
  SELECT row_number() OVER () AS id, body_mass_g::DOUBLE AS mass,
         struct_pack(bill_length_mm := bill_length_mm::DOUBLE,
                     bill_depth_mm := bill_depth_mm::DOUBLE,
                     flipper_length_mm := flipper_length_mm::DOUBLE,
                     island := island, sex := sex) AS features
  FROM read_csv('data/penguins.csv', nullstr = 'NA', hive_partitioning=false)
), folds AS (
  SELECT *, ntile(5) OVER (ORDER BY hash(id, 42::BIGINT), id) AS fold
  FROM source WHERE isfinite(mass)
)
SELECT * FROM folds WHERE fold < 5;

CREATE TEMP TABLE candidates AS
SELECT plan, rounds, depth, rate, median(mass) AS guess,
       duckboost_train_raw(mass, features, MAP {
         'task':'regression', 'numeric_imputation':'median', 'seed':'42',
         'n_estimators':rounds, 'max_depth':depth, 'learning_rate':rate
       }) AS model
FROM development CROSS JOIN (VALUES
  ('Initial', '30', '3', '0.1'),
  ('Balanced', '60', '3', '0.1'),
  ('Thorough', '100', '4', '0.05')
) AS plans(plan, rounds, depth, rate)
WHERE fold <= 3 GROUP BY plan, rounds, depth, rate;

WITH metrics AS (
  SELECT plan, count(*) AS validation_rows,
         avg(abs(mass - guess)) AS baseline,
         avg(abs(mass - duckboost_predict_raw(model, features))) AS error_g
  FROM candidates CROSS JOIN development WHERE fold = 4 GROUP BY plan
)
SELECT plan, depth, rate, json_array_length(model, '$.model.trees')::INT AS trees,
       octet_length(encode(duckboost_to_sql_raw(model, 'incoming',
         MAP {'keep_columns':'id'}))) AS sql_bytes,
       validation_rows, round(baseline, 1) AS baseline_mae_g,
       round(error_g, 1) AS validation_mae_g
FROM candidates JOIN metrics USING (plan) ORDER BY trees;
```

## Finish once

Record the selected settings and rationale. Sampled scores estimate the tradeoff. A full refit can change both accuracy and file size. Refit on the original training and validation rows, compare with the baseline on untouched test rows **once**, and report actual final bytes. Use duckboost-export for this step. Pass the chosen values as `--n-estimators`, `--max-depth` and `--learning-rate`. Never use test results to pick another configuration.
