"""Run both tasks through the actual CLI. No tuning mode should evaluate a test set."""

from pathlib import Path
import json
import subprocess
import sys

PLUGIN = Path(__file__).resolve().parents[1] / "plugins/duckboost"
CLI = sys.argv[1] if len(sys.argv) > 1 else "duckdb"


def run(plan, binary=False, calibrate=False, key=None):
    command = [
        sys.executable, "skills/duckboost-tune/scripts/tune.py", "data/penguins.csv", "--duckdb", CLI,
        "--plan", plan, "--numeric", "bill_length_mm", "bill_depth_mm", "flipper_length_mm",
    ]
    if binary:
        command += ["--target", "species", "--positive", "Gentoo", "--threshold", "0.4"]
    else:
        command += ["--target", "body_mass_g", "--categorical", "island", "sex"]
    if calibrate:
        command.append('--calibrate')
    if key:
        command += ["--id", key]
    rows = json.loads(subprocess.check_output(command, cwd=PLUGIN))
    key = "brier" if binary else "mae"
    assert all(r["stage"] == "validation" and r["trees"] == r["n_estimators"] and r["sql_bytes"] > 0 for r in rows)
    assert len({(r["train_rows"], r["eval_rows"], r["baseline_" + key]) for r in rows}) == 1
    assert all(0 < r["model_" + key] < r["baseline_" + key] for r in rows)
    assert len({(r["n_estimators"], r["max_depth"], r["learning_rate"]) for r in rows}) == len(rows)
    return rows


quick = run("quick")
preview = run("preview")
assert [r["plan"] for r in preview] == ["Initial", "Balanced", "Thorough"]
assert quick == preview[:1] and quick[0]["eval_rows"] == 68 and quick[0]["train_rows"] == 206
key = 'tag "ID"'
custom = run("quick", key=key)[0]
assert custom["contract"]["id"] == key
assert custom["model_mae"] == quick[0]["model_mae"] and custom["sql_bytes"] > quick[0]["sql_bytes"]
calibrated = run("quick", calibrate=True)[0]
assert calibrated["train_rows"] == 138 and calibrated["calibration_rows"] == calibrated["eval_rows"] == 68
assert len(run("balanced")) == 6
binary = run("thorough", binary=True)
assert len(binary) == 18 and all(r["threshold"] == 0.4 and r["eval_rows"] == 69 for r in binary)
print("All four tuning modes passed. Both tasks report only validation results.")
