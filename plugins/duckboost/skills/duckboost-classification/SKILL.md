---
name: duckboost-classification
description: Predict yes/no outcomes or multiple labels in DuckDB with duckboost. Use for class probabilities, imbalance, alert thresholds, missed cases, false alarms and confusion counts.
---

# Predict a category

Ask which decision follows a prediction, when it is made and which mistake
costs more. For two classes, agree on the event called positive. Work
locally on authorized data in DuckDB 2.0.1.

- Inspect label counts, missing labels and repeated entities. Preserve the
  real labels and their integer mapping. Exclude identifiers, answer
  proxies and values only known after the decision.
- Keep customers together for new-customer predictions and use later dates
  for forecasting. For independent observations, split within each class
  to preserve its share. Check every split for rare or absent classes.
  Fit preprocessing on the training rows of each fold only.

## Is this a Gentoo penguin?

Run each example in a fresh session from the plugin root or standalone
skill folder containing `data/penguins.csv`. Otherwise use its absolute
path. The row number identifies file order. Groups 1–3 train the model,
group 4 validates it and group 5 stays untouched.

A positive is a Gentoo. For this exercise, missing one costs three times as
much as a false alarm. Compare two cutoffs with a simple policy that uses
the training event rate for every bird. Under these costs, flagging everyone
is cheaper than flagging nobody when that rate exceeds 25%.

```sql
LOAD duckboost;
SET preserve_insertion_order=true;
CREATE TEMP TABLE parts AS
WITH birds AS (
  SELECT row_number() OVER () AS id, (species = 'Gentoo')::DOUBLE AS y,
         struct_pack(bill_length_mm := bill_length_mm::DOUBLE,
                     bill_depth_mm := bill_depth_mm::DOUBLE,
                     flipper_length_mm := flipper_length_mm::DOUBLE) AS features
  FROM read_csv('data/penguins.csv', nullstr='NA', hive_partitioning=false)
)
SELECT *, ntile(5) OVER (PARTITION BY y ORDER BY hash(id, 42::BIGINT), id) AS fold
FROM birds WHERE y IS NOT NULL;

SELECT fold, count(*) AS birds, sum(y) AS positives
FROM parts GROUP BY fold ORDER BY fold;

WITH fit AS (
  SELECT avg(y) AS rate, duckboost_train_raw(y, features, MAP {
    'task':'binary', 'numeric_imputation':'median', 'n_estimators':'30',
    'max_depth':'3', 'learning_rate':'0.1', 'seed':'42'
  }) AS model FROM parts WHERE fold <= 3
), scored AS (
  SELECT y, rate, duckboost_predict_raw(model, features) AS p
  FROM parts CROSS JOIN fit WHERE fold = 4
)
SELECT cutoff, count(*) AS validation_rows,
       countif(y = 1 AND p < cutoff) AS missed,
       countif(y = 0 AND p >= cutoff) AS false_alarms,
       sum(if(y = 1, 3, 1) * (y <> (rate >= 0.25)::INT)::INT) AS baseline_cost,
       3 * missed + false_alarms AS model_cost,
       round(avg((y-rate)^2),3) AS baseline_brier,
       round(avg((y-p)^2),3) AS model_brier
FROM scored CROSS JOIN (VALUES (0.25), (0.5)) t(cutoff)
GROUP BY cutoff ORDER BY model_cost, cutoff;
```

The score is a probability of class 1. Count errors at the chosen cutoff.
Lower Brier scores mean smaller squared probability errors. Compare with
the baseline and report ties. Even a perfect count on 69 validation birds
cannot guarantee perfect performance on new birds.

## Which of three species?

Encode Adelie, Chinstrap and Gentoo as 0, 1 and 2. Count the mistakes
between species and compare with always guessing the most common training
species. Run this as a separate example.

```sql
LOAD duckboost;
SET preserve_insertion_order=true;
WITH birds AS (
  SELECT row_number() OVER () AS id,
         duckboost_integer(species, ['Adelie','Chinstrap','Gentoo']) - 1 AS label,
         [bill_length_mm, bill_depth_mm, flipper_length_mm] AS features
  FROM read_csv('data/penguins.csv', nullstr='NA', hive_partitioning=false)
), parts AS (
  SELECT *, ntile(5) OVER (PARTITION BY label ORDER BY hash(id, 42::BIGINT), id) AS fold
  FROM birds WHERE label IS NOT NULL
), fit AS (
  SELECT mode(label) AS guess, duckboost_train(label, features,
    MAP {'task':'multiclass', 'n_classes':'3', 'n_estimators':'30', 'seed':'42'}) AS model
  FROM parts WHERE fold <= 3
)
SELECT label, guess, duckboost_predict(model, features) AS predicted, count(*) AS n
FROM parts CROSS JOIN fit WHERE fold = 4 GROUP BY ALL ORDER BY label, predicted;
```

The prediction is the most likely class. For positional models,
`duckboost_predict_proba` gives one probability per class. DuckDB lists
start at 1, so class k uses position k + 1. Describe each class by name
and report how many true members were caught. Overall accuracy can hide
poor results for rare classes.

## Before the final test

Ask whether to keep the current settings, preview a few fits or compare a
custom grid in SQL. Use `duckboost-tune` if available. Keep the stratified
folds, features and labels here. Vary tree count, depth and learning rate
(e.g. 0.01, 0.05, 0.1). Fit only on training rows. Compare the same
validation rows, decision costs, actual tree counts and scoring SQL bytes.
Wait for their choice. For a demo that only needs validation, stop here.

Pick settings and any cutoff using validation costs. Freeze both and
refit the chosen model and baseline on groups 1–4. Evaluate group 5 once.
Report counts, error costs, class mapping, limitations, versions and SQL.
