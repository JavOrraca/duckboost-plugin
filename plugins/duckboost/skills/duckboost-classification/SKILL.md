---
name: duckboost-classification
description: Predict a yes/no event or one of several labels with duckboost in DuckDB. Use for binary and multiclass training, probabilities, class imbalance, thresholds, confusion counts and held-out evaluation.
---

# Predict a category

Define the decision, label and prediction time. Ask which error costs more
if the action is unclear. Use the user's DuckDB 2.0.1 connection and check
setup if duckboost is missing. Inspect only authorized data. Keep raw rows
local and report aggregate counts.

- Check types, missing labels, class frequencies and repeated entities.
  Use observed labels only. Exclude IDs, outcomes and post-decision values
  from features. Preserve the mapping from real labels to integers.
- For independent rows, stratify on the label. Hold out whole customers or
  later dates where appropriate. Fit encoders on training rows only. Check
  each split for missing classes. If examples are too scarce, say so.
- For a binary event, 1 is the positive class. `duckboost_predict` gives
  its probability. `duckboost_predict_proba` returns `[1-p, p]`. Select a
  threshold on validation rows, then freeze it before looking at test outcomes.

## Compare two alert policies

In this simulated example, distance is known at dispatch. Only completed
trips reveal the late flag. The example assumes missing a late trip costs
three times as much as a false alarm. Replace that assumption for real use.

```sql
LOAD duckboost;
CREATE TEMP TABLE routes AS
SELECT i AS id, (i % 37)::DOUBLE AS km,
       (i % 37 + i % 17 > 36)::DOUBLE AS late
FROM range(600) t(i);

CREATE TEMP TABLE parts AS
FROM duckboost_initial_validation_split(
  'routes', prop := [0.6, 0.2], strata := late, seed := 7
);
SELECT split, late, count(*) AS n FROM parts GROUP BY ALL ORDER BY 1, 2;

CREATE TEMP TABLE fit AS
SELECT (3 * countif(late = 1) > countif(late = 0))::INT AS constant_alert,
       duckboost_train(late, [km],
  MAP {'task':'binary', 'n_estimators':'25', 'seed':'7'}) AS model
FROM parts WHERE split = 'train';

CREATE TEMP TABLE scores AS
SELECT split, late, constant_alert, duckboost_predict(model, [km]) AS p
FROM parts CROSS JOIN fit WHERE split IN ('validation', 'test');

CREATE TEMP TABLE policy AS
SELECT cutoff, sum(CASE WHEN late = 1 AND p < cutoff THEN 3
                        WHEN late = 0 AND p >= cutoff THEN 1 ELSE 0 END) AS cost
FROM scores CROSS JOIN (VALUES (0.25), (0.5)) t(cutoff)
WHERE split = 'validation' GROUP BY cutoff ORDER BY cost, cutoff LIMIT 1;

SELECT cutoff, count(*) AS test_rows, countif(late = 1) AS actual_late,
       countif(late = 1 AND p < cutoff) AS missed,
       countif(late = 0 AND p >= cutoff) AS false_alarms,
       sum(if(late = 1, 3, 1) * (late <> constant_alert)::INT) AS baseline_cost,
       sum(if(late = 1, 3, 1) * (late <> (p >= cutoff)::INT)::INT) AS model_cost
FROM scores CROSS JOIN policy WHERE split = 'test' GROUP BY cutoff;
```

Explain the trade-off. The baseline chooses between flagging everyone
and flagging nobody using only training costs. Use `logloss`
or `brier_score` for probabilities, `roc_auc_ovr` for ranking when all
classes occur. The built-in binary `accuracy` uses 0.5, so count outcomes
explicitly for other thresholds. Class weights can change probability quality.

## More than two classes

Encode K labels as 0 through K−1. In a fresh session, this example compares
the predicted category with the actual category, including counts of errors.

```sql
LOAD duckboost;
CREATE TEMP TABLE items AS
SELECT i AS id, (i % 30)::DOUBLE AS size_cm,
       ((i % 30 + i % 7) // 12)::DOUBLE AS label
FROM range(300) t(i);
WITH parts AS (
  FROM duckboost_initial_split('items', strata := label, seed := 7)
), fit AS (
  SELECT duckboost_train(label, [size_cm],
    MAP {'task':'multiclass', 'n_classes':'3'}) AS model
  FROM parts WHERE split = 'train'
)
SELECT label, duckboost_predict(model, [size_cm]) AS predicted, count(*) AS n
FROM parts CROSS JOIN fit WHERE split = 'test'
GROUP BY ALL ORDER BY label, predicted;
```

The prediction is the most likely class index. `duckboost_predict_proba`
returns one probability per class. DuckDB LIST positions start at 1, so use
`[k + 1]` for class k. Report per-class recall and common confusions in the
original labels, split sizes, assumptions, versions and reproducible SQL.
