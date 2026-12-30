# Optional automation for source checkouts

Use these utilities if you need a JSON validation report or a script that
checks an export against a saved report. The installed skills work directly
in DuckDB SQL. For tuning in the DuckDB CLI, see the
[SQL walkthrough](https://javorraca.github.io/duckboost/vignettes/tuning.html).

These tools moved out of the plugin in 0.2.2.1. Run them from the repository
root with Python 3.10+ and the DuckDB 2.0.1 CLI with duckboost installed.
The examples below use the training CSV from the plugin. Replace the path
and columns with your own authorized inputs as needed.

## Compare settings

Start with a small set. These eight fits use two tree counts, two depths
and two rates. Choose a new private filename for the report. The shell
redirection would overwrite an existing file.

```sh
python3 tools/tune.py plugins/duckboost/data/penguins.csv \
  --target body_mass_g --numeric bill_length_mm bill_depth_mm flipper_length_mm \
  --categorical island sex --n-estimators 30 200 --max-depth 2 4 \
  --learning-rate 0.01 0.1 > pilot.json
```

Each list accepts distinct positive values. Repetitions are ignored. If
you supply only some lists, the remaining axes default to 30 trees, depth
3 and rate 0.1. Without any lists, choose a preset with `--plan`.

| Plan | Candidates |
| --- | --- |
| `preview` (default) | Three illustrative fits, one per plan |
| `quick` | 30 trees, depth 3 and rate 0.1 |
| `balanced` | 30, 60 or 100 trees at depth 2 or 3 with rate 0.1 |
| `thorough` | 80 fits with 30, 60, 100, 200 or 500 trees, depth 2–5 and rates 0.01, 0.03, 0.05 or 0.1 |

Each candidate reads the same CSV and uses the same development rows.
Use one stable file of independent observations, in the same row order.
The utilities read physical CSV fields with Hive partitioning disabled.
They assign five deterministic folds, stratified by the label for binary
tasks. The pilot fits on up to 2,000 rows from folds 1–3 and evaluates on
up to 1,000 rows from fold 4. It leaves fold 5 untouched. Use your own SQL
split for repeated entities or time-dependent data.

Compare validation errors and the size of the complete scoring SQL. Keep
reports private because they include field names and any positive label.
For one validation fit, `tools/workflow.py --pilot` accepts a single value
for each setting and returns a report you can use the same way.

## Export after choosing settings

Use the exact same inputs and your selected setting values. This example
assumes you chose 30 trees, depth 2 and rate 0.1. The `--pilot-report`
check compares the CSV fingerprint, headers, cleaning, versions, split
counts, threshold and selected settings before the final fit. The tool
refits on folds 1–4, evaluates once on fold 5 and compares the predictions
by ID in a fresh DuckDB process. Choose a new output file.

```sh
python3 tools/workflow.py plugins/duckboost/data/penguins.csv \
  --target body_mass_g --numeric bill_length_mm bill_depth_mm flipper_length_mm \
  --categorical island sex --n-estimators 30 --max-depth 2 --learning-rate 0.1 \
  --pilot-report pilot.json --output mass.sql
```

The saved query expects a table or view named `incoming` with the selected
columns and a unique, non-null `id`. To change the key, supply the same
`--id` on both commands. To verify with a stock DuckDB installation, use
`--verify-duckdb /path/to/duckdb` at export and check that `verifier.loaded`
is false.

For binary classification use `--target species --positive Gentoo` and
omit the categorical inputs. Use the same decision threshold for all
fits, such as `--threshold 0.5`. For regression bias correction, decide
before tuning and apply `--calibrate` on every call including final export.
This reserves fold 3 for estimating the median residual. Check for an
improvement on fold 4 before committing to that choice.
