"""Fit a local CSV and export one DuckDB query. See ../SKILL.md for examples."""

import argparse
import json
import math
from pathlib import Path
import subprocess


def arguments():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("csv", type=Path, help="One local CSV with a header, in stable row order")
    p.add_argument("--target", required=True)
    p.add_argument("--numeric", nargs="+", default=[], metavar="COLUMN")
    p.add_argument("--categorical", nargs="+", default=[], metavar="COLUMN")
    p.add_argument("--positive", help="Binary event label. Omit for numeric regression.")
    p.add_argument("--threshold", type=float, help="Binary decision cutoff (default 0.5)")
    p.add_argument("--calibrate", action="store_true", help="Reserve fold 3 for a regression bias correction")
    p.add_argument("--id", default="id", help="Unique, non-null ID column on incoming rows")
    p.add_argument("--n-estimators", type=int, default=30)
    p.add_argument("--max-depth", type=int, default=3)
    p.add_argument("--learning-rate", type=float, default=0.1)
    p.add_argument("--seed", type=int, default=42, help="Model seed. The split always uses 42.")
    p.add_argument("--duckdb", default="duckdb", help="DuckDB 2.0.1 CLI with duckboost installed")
    p.add_argument("--verify-duckdb", help="Optional stock 2.0.1 CLI to check the exported query")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true", help="Measure validation only, without writing")
    mode.add_argument("--output", type=Path, help="Evaluate test rows once and create a new SQL file")
    a = p.parse_args()
    a.csv = a.csv.resolve()
    if not a.csv.is_file() or any(c in str(a.csv) for c in "*?[]"):
        p.error("Choose a single local CSV path without wildcard characters.")
    if a.output and a.output.exists():
        p.error("Output already exists. Choose a new file.")
    if a.output and not a.output.parent.is_dir():
        p.error("The output directory must exist.")
    names = [a.id, a.target, *a.numeric, *a.categorical]
    if len(names) < 3 or any(not c.strip() for c in names) or len(set(map(str.casefold, names))) != len(names):
        p.error("Supply at least one predictor and distinct names for ID, target and features.")
    if any(not s.isprintable() for s in [*names, str(a.csv), a.positive or ""]):
        p.error("Names, paths and labels must not contain control characters.")
    if a.positive is not None and (a.positive != a.positive.strip() or a.positive in ("", "NA")):
        p.error("Choose a nonmissing positive label without surrounding spaces.")
    if a.threshold is not None and (not a.positive or not 0 <= a.threshold <= 1):
        p.error("--threshold needs --positive and a value between 0 and 1.")
    if a.calibrate and a.positive:
        p.error("--calibrate fits a median residual for numeric regression only.")
    if a.threshold is None:
        a.threshold = 0.5
    if min(a.n_estimators, a.max_depth) < 1 or not 0 < a.learning_rate < math.inf or a.seed < 0:
        p.error("Use positive model settings and a nonnegative seed.")
    return a


def ident(name):
    return '"' + name.replace('"', '""') + '"'


def literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def clean(column, numeric):
    whitespace = "' ' || chr(9) || chr(10) || chr(13) || chr(160)"
    text = f"nullif(nullif(trim(CAST({column} AS VARCHAR), {whitespace}), ''), 'NA')"
    return f"try_cast({text} AS DOUBLE)" if numeric else text


def execute(cli, sql):
    # Stdin carries long model expressions without shell interpolation or argv limits.
    result = subprocess.run([cli, "-no-init", "-no-agent", "-bail", "-jsonlines", ":memory:"],
                            input=sql, capture_output=True, encoding="utf-8")
    if result.returncode:
        raise SystemExit(result.stderr.strip() or "DuckDB query failed.")
    return [json.loads(line) for line in result.stdout.splitlines() if line]


def workflow(a):
    names = a.numeric + a.categorical
    columns = [f"v{i}" for i in range(len(names))]
    pairs = list(zip(columns, map(ident, names)))
    label = clean("r." + ident(a.target), not a.positive)
    if a.positive:
        label = f"({label} = {literal(a.positive)})::DOUBLE"
    partition = "PARTITION BY y" if a.positive else ""
    fold = 4 if a.pilot else 5

    def subset(condition, limit):
        sql = f"SELECT * FROM parts WHERE fold {condition}"
        if a.pilot:
            # Interleave strata by fractional rank to retain both classes in a capped pilot.
            sql += f""" ORDER BY (row_number() OVER ({partition} ORDER BY hash(id, 7), id) - 1)
                       / count(*) OVER ({partition}), id LIMIT {limit}"""
        return sql

    # Assign IDs before filtering. Fold 5 never participates in a pilot.
    train = f"< {fold}" + (" AND fold <> 3" if a.calibrate else "")
    inputs = f"""
SET preserve_insertion_order = true;
CREATE TEMP TABLE observations AS
SELECT row_number() OVER () AS id, {label} AS y,
       {', '.join(f'r.{name} AS {col}' for col, name in pairs)}
FROM read_csv({literal(a.csv)}, header=true, all_varchar=true, nullstr='NA') AS r;
CREATE TEMP TABLE parts AS
SELECT *, ntile(5) OVER ({partition} ORDER BY hash(id, 42::BIGINT), id) AS fold
FROM observations WHERE isfinite(y);
CREATE TEMP TABLE training AS {subset(train, 2000)};
CREATE TEMP TABLE assessment AS {subset(f'= {fold}', 1000)};
"""
    if not a.pilot:
        # A category longer than all training values is guaranteed to be unseen.
        unseen = ["'invalid'" for _ in a.numeric] + [
            f"repeat('?', 1 + coalesce(max(length({col})), 0))" for col in columns[len(a.numeric):]
        ]
        inputs += f"""
INSERT INTO assessment BY NAME SELECT 0 AS id;
INSERT INTO assessment SELECT -1, NULL, {', '.join(unseen)}, NULL FROM training LIMIT 1;
"""

    def features(raw):
        return [clean(f"r.{name}" if raw else col, i < len(a.numeric))
                for i, (col, name) in enumerate(pairs)]

    row = "struct_pack(" + ", ".join(f"f{i} := {expr}" for i, expr in enumerate(features(False))) + ")"
    correction = "SELECT 0 AS calibration_rows, 0::DOUBLE AS adjustment"
    if a.calibrate:
        correction = f"""SELECT count(*) AS calibration_rows,
            median(y - duckboost_predict_raw(model, {row})) AS adjustment
            FROM ({subset('= 3', 1000)}) CROSS JOIN fit"""
    opts = dict(backend="native", task="binary" if a.positive else "regression",
                numeric_imputation="median", n_estimators=a.n_estimators, max_depth=a.max_depth,
                learning_rate=a.learning_rate, seed=a.seed)
    options = ", ".join(f"{literal(k)}:{literal(v)}" for k, v in opts.items())
    metrics = f"""
    avg((y - baseline)^2) AS baseline_brier, avg((y - p)^2) AS model_brier,
    countif(y = 1)::BIGINT AS actual_positive, countif(y = 1 AND p < {a.threshold})::BIGINT AS missed,
    countif(y = 0 AND p >= {a.threshold})::BIGINT AS false_alarms""" if a.positive else """
    avg(abs(y - baseline)) AS baseline_mae, avg(abs(y - p)) AS model_mae"""
    sql = f"""
LOAD duckboost;
{inputs}
SELECT version() AS engine, extension_version AS duckboost
FROM duckdb_extensions() WHERE extension_name='duckboost' AND loaded;
SELECT CASE WHEN count(*) <> {2 if a.positive else 1} OR min(n) < 5
       THEN error('Need five usable targets per class or five for regression.')
       ELSE sum(n)::BIGINT END AS usable
FROM (SELECT count(*) AS n FROM parts GROUP BY {'y' if a.positive else 'ALL'});
CREATE TEMP TABLE fit AS
SELECT {'avg' if a.positive else 'median'}(y) AS baseline,
       duckboost_train_raw(y, {row}, MAP {{{options}}}) AS model FROM training;
CREATE TEMP TABLE correction AS {correction};
CREATE TEMP TABLE scores AS
SELECT id, y, baseline, duckboost_predict_raw(model, {row}) + adjustment AS p
FROM assessment CROSS JOIN fit CROSS JOIN correction;
SELECT (SELECT count(*) FROM observations WHERE NOT coalesce(isfinite(y), false)) AS excluded_targets,
       (SELECT count(*) FROM training) AS train_rows, count(*) AS eval_rows, {metrics}
FROM scores WHERE id > 0;
SELECT duckboost_to_sql_raw(model, 'prepared', MAP {{'keep_columns':'id'}}) AS sql,
       json_array_length(model, '$.model.trees')::INT AS trees, calibration_rows, adjustment
FROM fit CROSS JOIN correction;
"""
    if not a.pilot:
        sql += "SELECT id, p FROM scores ORDER BY id DESC;"
    versions, _, metrics_row, fitted, *expected = execute(a.duckdb, sql)
    key = "r." + ident(a.id)
    projection = ",\n         ".join(f"{expr} AS f{i}" for i, expr in enumerate(features(True)))
    output = (f"prediction AS probability, prediction >= {a.threshold} AS predicted_positive"
              if a.positive else "prediction")
    contract = dict(target=a.target, positive=a.positive, **versions, **opts)
    if a.calibrate:
        offset = fitted["adjustment"]
        if not math.isfinite(offset):
            raise SystemExit("Calibration did not produce a finite adjustment.")
        metrics_row.update(calibration_rows=fitted["calibration_rows"], offset=offset)
        contract.update(calibration="median residual", offset=offset)
        output = f"prediction + ({offset})::DOUBLE AS prediction"
    artifact = f"""-- {json.dumps(contract)}
WITH prepared AS (
  SELECT CASE WHEN {key} IS NULL OR count(*) OVER (PARTITION BY {key}) > 1
              THEN error('Each incoming ID must be unique and non-null') ELSE {key} END AS id,
         {projection}
  FROM incoming AS r
), scored AS (
  {fitted['sql']}
)
SELECT id, {output} FROM scored;
"""
    report = dict(**versions, **metrics_row, stage="validation" if a.pilot else "test",
                  trees=fitted["trees"], sql_bytes=len(artifact.encode()))
    if a.positive:
        report["threshold"] = a.threshold
    if a.pilot:
        return report

    # Recreate only the raw scoring interface in a second process. Never LOAD here.
    check = f"""
{inputs}
CREATE TEMP TABLE incoming AS
SELECT id AS {ident(a.id)}, {', '.join(f'{col} AS {name}' for col, name in pairs)}
FROM assessment ORDER BY id;
DROP TABLE assessment; DROP TABLE training; DROP TABLE parts; DROP TABLE observations;
SET enable_external_access=false;
SET autoload_known_extensions=false;
SELECT version() AS engine, count(*) > 0 AS loaded
FROM duckdb_functions() WHERE function_name='duckboost_train_raw';
{artifact}
"""
    verifier, *actual = execute(a.verify_duckdb or a.duckdb, check)
    native = {r["id"]: r["p"] for r in expected}
    if (len(native) != metrics_row["eval_rows"] + 2 or len(actual) != len(native)
            or set(native) != {r["id"] for r in actual}):
        raise SystemExit("Export changed row IDs or counts.")
    error = 0.0
    for result in actual:
        prediction = result["probability" if a.positive else "prediction"]
        reference = native[result["id"]]
        if not math.isfinite(prediction) or not math.isclose(prediction, reference, rel_tol=0, abs_tol=1e-8):
            raise SystemExit("Exported score differs from native prediction.")
        if a.positive and result["predicted_positive"] != (reference >= a.threshold):
            raise SystemExit("Exported decision differs from native prediction.")
        error = max(error, abs(prediction - reference))
    with a.output.open("xb") as file:
        file.write(artifact.encode())
    report.update(checked_rows=len(actual), max_abs_error=error, verifier=verifier)
    return report


if __name__ == "__main__":
    try:
        print(json.dumps(workflow(arguments()), allow_nan=False))
    except OSError as exc:
        raise SystemExit(str(exc))
