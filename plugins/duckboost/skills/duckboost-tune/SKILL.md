---
name: duckboost-tune
description: Tune duckboost regression or classification in DuckDB SQL. Compare a user-defined grid of tree counts, depths and learning rates by validation error, actual trees and scoring SQL bytes before the final fit.
---

# Choose how much to tune

Ask what one row represents, when the prediction is needed and what improvement
would matter in the user's units. Confirm the DuckDB 2.0.1 session, installed
duckboost extension, authorized data and available time. Work locally. If
you cannot run the SQL, give it to the user and label results as unverified.

Ask before running a preview. Offer to keep the initial settings, try a small
comparison or use a custom grid. Explain the cost and agree on the values.
A grid trains one model per combination. For example, three tree counts,
two depths and two rates give 12 fits. These choices are editable.

- `n_estimators` sets the number of boosting rounds. Try more rounds for
  slower learning rates.
- `max_depth` limits the questions along a tree path. Deeper trees can
  learn more detail, overfit and make scoring SQL longer.
- `learning_rate` sets the size of each correction. A rate of 0.01 takes
  smaller steps than 0.1 and may need many more trees.

## Protect the comparison

Keep one local snapshot and the original row order. Check units, missing
markers, invalid numbers and label counts before fitting. Exclude IDs and
information only known later. Reserve the test rows before any comparisons.
Use group or time boundaries for repeated entities or future predictions.
Stop if there are too few validation rows or any required classes are absent.

Keep the split, seed, features, cleaning, evaluation metric and decision
rule fixed across candidates. Learn medians and category levels separately
on each training fold. For a large table, sample training rows once and
reuse the same validation rows for every fit. Keep the validation list
small enough to fit in memory. Native training also buffers rows.
Batch large grids to limit memory. A pilot only estimates full-fit results.

## Compare settings in the DuckDB CLI

For the Palmer penguins, estimate mass in grams from three measurements,
island and sex. Run in a fresh session from the plugin root or standalone
skill folder containing `data/penguins.csv`. The two missing masses are
excluded after numbering the birds. Folds 1–3 train, fold 4 validates and
fold 5 stays untouched.

The full example compares 80 models. For a smaller first run replace the
three lists with `[30, 100]`, `[3]` and `[0.01, 0.1]` for four fits. Use
distinct positive integers for rounds and depth and positive finite rates.
Get approval before broadening the search.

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

CREATE TEMP TABLE fits AS
WITH grid AS (
  SELECT DISTINCT rounds, depth, rate
  FROM unnest([30, 60, 100, 200, 500]) AS t(rounds)
  CROSS JOIN unnest([2, 3, 4, 5]) AS d(depth)
  CROSS JOIN unnest([0.01, 0.03, 0.05, 0.1]) AS r(rate)
)
SELECT rounds, depth, rate, count(*) AS train_rows, median(mass) AS guess,
       duckboost_train_raw(mass, features, MAP {
         'task':'regression', 'numeric_imputation':'median', 'seed':'42',
         'n_estimators':rounds::VARCHAR, 'max_depth':depth::VARCHAR,
         'learning_rate':rate::VARCHAR
       }) AS model
FROM birds CROSS JOIN grid WHERE fold <= 3
GROUP BY rounds, depth, rate;

CREATE TEMP TABLE results AS
WITH validation AS (
  SELECT list(struct_pack(mass := mass, features := features)) AS sample
  FROM birds WHERE fold = 4
)
SELECT rounds, depth, rate, train_rows, len(sample) AS validation_rows,
       list_avg(list_transform(sample, lambda b: abs(b.mass - guess))) AS baseline_mae_g,
       list_avg(list_transform(sample, lambda b:
         abs(b.mass - duckboost_predict_raw(model, b.features)))) AS mae_g,
       json_array_length(model, '$.model.trees') AS trees,
       octet_length(encode(duckboost_to_sql_raw(model, 'incoming',
         MAP {'keep_columns':'id'}))) AS sql_bytes
FROM fits CROSS JOIN validation;

-- Prefer a smaller query within five grams of the lowest validation MAE.
SET VARIABLE margin_g = 5;
CREATE TEMP TABLE chosen AS
SELECT rounds, depth, rate FROM results
WHERE mae_g <= (SELECT min(mae_g) FROM results) + getvariable('margin_g')
ORDER BY sql_bytes, mae_g, rounds, depth, rate LIMIT 1;

SELECT rounds, depth, rate, train_rows, validation_rows, trees, sql_bytes,
       round(baseline_mae_g, 1) AS baseline_mae_g,
       round(mae_g, 1) AS validation_mae_g,
       chosen.rounds IS NOT NULL AS selected
FROM results LEFT JOIN chosen USING (rounds, depth, rate)
ORDER BY mae_g, sql_bytes, rounds, depth, rate;
```

Show a compact comparison. Include the initial fit, lowest error and
chosen fit. MAE is the average miss in grams. Compare with always guessing
the training median. SQL bytes measure the UTF-8 size of the raw scoring
query, excluding any additional cleaning or decision steps. The example
allows five extra grams of error to reduce size. Agree on that margin
before comparing fits or use zero to minimize error. Rank unrounded values.
If differences are small, repeat on development folds and report variation.
Say when the baseline wins.

## Adapt and finish

- **Binary classification.** Use the duckboost-classification split within
  each label, the same predictors and positive class. Change the task to
  `binary`, use the training event rate as the guess and compare Brier
  scores with `avg((y - p)^2)`. Lower is better. Report missed events and
  false alarms at a common cutoff. Choose the final threshold on validation
  rows using mistake costs. Replace the grams margin with an appropriate
  tolerance for the new metric.
- **Multiclass.** Keep a fixed label mapping, stratify by class and check
  log loss and recall per class. Count fitted trees across classes.
- **Regression bias correction.** Decide before the pilot. Reserve fold 3
  for calibration throughout, fit on 1–2, add each fit's median residual
  from fold 3 to its predictions and compare corrected errors on 4.
- **Final test.** Wait for the user's choice. Keep the selected values,
  split assignments, input definition, seed, versions and any threshold
  privately with the validation report. Confirm they still match before
  refitting. Refit on folds 1–4 (excluding any calibration rows), recompute
  the baseline and any calibration offset, then evaluate once on fold 5.
  Use duckboost-export to save the complete scoring query when requested.
  Never choose new settings from the test results.

[Worked SQL example](https://javorraca.github.io/duckboost/vignettes/tuning.html)
