---
name: duckboost-regression
description: Predict a number with duckboost, such as mass, cost or demand. Use for a first regression, mixed columns, comparison against a simple guess, error in the user's units or prediction intervals.
---

# Predict a number

Ask what one row represents, when the prediction is needed and how big a
miss matters. Explain the aim in the person's units. For a yes/no event
or one of several labels, use classification. Confirm access to the
DuckDB 2.0.1 session and data. Keep training local.

- Count missing or nonfinite targets and explain exclusions. Remove IDs,
  outcome proxies and information that arrives after the decision. Check
  duplicates, units and implausible ranges.
- Reserve test rows before fitting anything. Use later dates for future
  predictions and whole entities for new customers. Use a seeded random
  split only for independent rows. Keep the assignments fixed. Learn
  imputations and category levels inside each training fold.
- Compare average absolute error (MAE) with always guessing the training
  median. Both errors are in the target units. If large misses cost much
  more, consider RMSE and compare with the training mean instead.
- If the user wants to correct a systematic bias, reserve calibration
  rows **before fitting**. With the export helper, use `--calibrate` for
  both `--pilot` and `--output`. Keep group 3 out of model training and
  compute the median of measured minus predicted values on it. Apply that
  offset to new estimates. Judge the effect on group 4. The unadjusted
  example below uses group 3 for training, so its split differs.

## How close can we get to a penguin's weight without a scale?

Assume we know the bill and flipper measurements, island and sex. Use the
bundled `data/penguins.csv` from the plugin root or standalone skill folder,
or substitute its absolute path. Run in a fresh session. Number birds in
file order before filtering the two missing masses. Groups 1–3 train the
model, group 4 measures validation error and group 5 stays untouched.

```sql
LOAD duckboost;
SET preserve_insertion_order=true;
CREATE TEMP TABLE parts AS
WITH birds AS (
  SELECT row_number() OVER () AS id, body_mass_g::DOUBLE AS mass,
         struct_pack(bill_length_mm := bill_length_mm::DOUBLE,
                     bill_depth_mm := bill_depth_mm::DOUBLE,
                     flipper_length_mm := flipper_length_mm::DOUBLE,
                     island := island, sex := sex) AS features
  FROM read_csv('data/penguins.csv', nullstr='NA', hive_partitioning=false)
)
SELECT *, ntile(5) OVER (ORDER BY hash(id, 42::BIGINT), id) AS fold
FROM birds WHERE isfinite(mass);

SELECT fold, count(*) AS birds FROM parts GROUP BY fold ORDER BY fold;

WITH fit AS (
  SELECT median(mass) AS guess,
         duckboost_train_raw(mass, features, MAP {
           'task':'regression', 'numeric_imputation':'median',
           'n_estimators':'30', 'max_depth':'3', 'learning_rate':'0.1', 'seed':'42'
         }) AS model
  FROM parts WHERE fold <= 3
), scored AS (
  SELECT mass, guess, duckboost_predict_raw(model, features) AS estimate
  FROM parts CROSS JOIN fit WHERE fold = 4
)
SELECT count(*) AS validation_rows,
       round(avg(abs(mass - guess)), 1) AS baseline_mae_g,
       round(avg(abs(mass - estimate)), 1) AS model_mae_g FROM scored;
```

Explain the average miss in grams for both approaches and the number of
birds used. These are validation results. A named-column model stores
training medians and category dictionaries. Match field names and types
at scoring time. Unseen strings take the missing branch.

## Let the person choose the next step

Ask whether they want a small preview of tuning time and model size.
Only run a preview with consent, on a subset of training rows. Use
`duckboost-tune` when available. Before any final test, offer **Quick**
(keep the current settings), **Balanced** (compare six combinations) or
**Thorough** (compare 18 with extra validation when feasible). Explain
the costs and wait for a choice. For a walkthrough, stop here.

Choose on validation, then freeze the settings and refit on groups 1–4
(exclude group 3 if reserved for calibration). Recompute the simple guess
on those same training rows. Score both on group 5 once.
Report errors, exclusions, limitations and the SQL, split and seed. Say
when the baseline wins. If a range matters, use separate calibration rows,
three quantile fits and `duckboost_calibrate_interval`. Report test
coverage and width together. See the [interval example](https://javorraca.github.io/duckboost/vignettes/prediction-intervals.html).
