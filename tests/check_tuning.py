"""Run both tasks through the actual CLI. No tuning mode should evaluate a test set."""

from itertools import product
import json
from pathlib import Path
from runpy import run_path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/duckboost"
TUNE = ROOT / "tools/tune.py"
CLI = sys.argv[1] if len(sys.argv) > 1 else "duckdb"
if Path(CLI).is_file():
    CLI = str(Path(CLI).resolve())


def run(plan=None, binary=False, calibrate=False, key=None, settings=(), fail=None):
    command = [
        sys.executable, TUNE, "data/penguins.csv", "--duckdb", CLI,
        "--numeric", "bill_length_mm", "bill_depth_mm", "flipper_length_mm",
    ]
    if plan:
        command += ["--plan", plan]
    command.extend(settings)
    if binary:
        command += ["--target", "species", "--positive", "Gentoo", "--threshold", "0.4"]
    else:
        command += ["--target", "body_mass_g", "--categorical", "island", "sex"]
    if calibrate:
        command.append('--calibrate')
    if key:
        command += ["--id", key]
    if fail:
        proc = subprocess.run(command, cwd=PLUGIN, capture_output=True, text=True)
        assert proc.returncode and fail in proc.stderr and not proc.stdout, proc
        return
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

# Check the full preset without starting 80 subprocesses in every CI job.
candidates = run_path(str(TUNE))["candidates"]
assert candidates(None) == candidates("preview")
expected = list(product([30, 60, 100, 200, 500], [2, 3, 4, 5], [0.01, 0.03, 0.05, 0.1]))
assert candidates("thorough") == [("Thorough", settings) for settings in expected]

# Run all three user-selected axes through the CSV, CLI and scoring pipeline.
binary = run(binary=True, settings=["--n-estimators", "31", "41", "--max-depth", "2", "4",
                                   "--learning-rate", "0.01", "0.08", "0.08"])
assert all(r["plan"] == "Custom" and r["threshold"] == 0.4 and r["eval_rows"] == 69 for r in binary)
assert [(r["n_estimators"], r["max_depth"], r["learning_rate"]) for r in binary] == list(
    product([31, 41], [2, 4], [0.01, 0.08])
)
[single] = run(settings=["--learning-rate", "0.01"])
assert (single["n_estimators"], single["max_depth"], single["learning_rate"]) == (30, 3, 0.01)
for flag, bad in (("--max-depth", "0"), ("--n-estimators", "-1"),
                  ("--learning-rate", "inf"), ("--learning-rate", "nan")):
    run(settings=[flag, bad], fail="positive, finite")
run(settings=["--n-estimators", "2.5"], fail="invalid int")
run("balanced", settings=["--max-depth", "4"], fail="your own grid")
print("Validated presets and custom grids. Both tasks report only validation results.")
