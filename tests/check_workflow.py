"""Fit and verify real scoring files. Optional arguments: training CLI, stock CLI."""

import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

PLUGIN = Path(__file__).resolve().parents[1] / "plugins/duckboost"
CLI = sys.argv[1] if len(sys.argv) > 1 else "duckdb"
STOCK = sys.argv[2] if len(sys.argv) > 2 else CLI
PENGUINS = [PLUGIN / "data/penguins.csv", "--numeric", "bill_length_mm", "bill_depth_mm", "flipper_length_mm"]
MASS = [*PENGUINS, "--target", "body_mass_g", "--categorical", "island", "sex"]
BINARY = [*PENGUINS, "--target", "species", "--positive", "Gentoo", "--threshold", "0.4", "--id", 'tag "ID"']


def run(*args, fail=None):
    proc = subprocess.run(args, capture_output=True, text=True)
    if fail:
        assert proc.returncode and fail in proc.stderr, proc.stderr
    else:
        assert not proc.returncode, proc.stderr
        return json.loads(proc.stdout)


def fit(*args, fail=None):
    return run(sys.executable, PLUGIN / "skills/duckboost-export/scripts/workflow.py",
               "--duckdb", CLI, "--verify-duckdb", STOCK, *args, fail=fail)


def score(sql, batch, fail=None):
    proc = subprocess.run(
        [STOCK, "-no-init", "-bail", "-jsonlines", ":memory:"], capture_output=True, text=True,
        input="SET enable_external_access=false; SET autoload_known_extensions=false;\n"
              f"CREATE TEMP TABLE incoming AS {batch};\n{sql}",
    )
    if fail:
        assert proc.returncode and fail in proc.stderr, proc.stderr
    else:
        assert not proc.returncode, proc.stderr
        return {r["id"]: r for r in map(json.loads, proc.stdout.splitlines())}


def export(path, task, rows):
    report = fit(*task, "--output", path)
    assert report["stage"] == "test" and report["train_rows"] == rows
    assert report["eval_rows"] == 68 and report["checked_rows"] == 70
    assert report["max_abs_error"] <= 1e-8 and report["verifier"]["engine"] == "v2.0.1"
    if CLI == "duckdb" or len(sys.argv) > 2:
        assert not report["verifier"]["loaded"]  # A locally compiled trainer can have duckboost built in.
    assert report["trees"] == 30 and report["sql_bytes"] == path.stat().st_size
    sql = path.read_text()
    assert not re.search(r"\b(LOAD|INSTALL|read_csv|duckboost_\w+)\b", sql, re.I)
    return report, sql


with TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    result, mass = export(tmp / "mass.sql", MASS, 274)
    assert not result["pilot_checked"] and result["excluded_targets"] == 2
    assert 0 < result["model_mae"] < result["baseline_mae"]
    fit(*MASS, "--output", tmp / "mass.sql", fail="already exists")
    assert (tmp / "mass.sql").read_text() == mass

    # The same physical headers and bytes must give the same results under Hive-style paths.
    birds = PENGUINS[0].read_bytes()
    hive = tmp / "body_mass_g=3000" / "sex=none" / "birds.csv"
    hive.parent.mkdir(parents=True)
    hive.write_bytes(birds)
    trial = fit(*MASS, "--pilot")
    contract = trial["contract"]
    assert contract["csv_sha256"] == sha256(birds).hexdigest()
    assert contract["headers"] == birds.decode().splitlines()[0].split(",")
    assert contract["cleaning"]["missing"] == ["", "NA"]
    assert contract["split"]["validation"] == 4 and contract["split"]["test"] == 5
    assert contract["csv_sha256"] not in mass and str(PENGUINS[0]) not in json.dumps(trial)
    report = tmp / "pilot.json"
    report.write_text(json.dumps(trial))
    validated = [hive, *MASS[1:], "--pilot-report", report]
    moved, _ = export(tmp / "moved.sql", validated, 274)
    assert moved["pilot_checked"] and moved["excluded_targets"] == result["excluded_targets"]
    assert math.isclose(moved["model_mae"], result["model_mae"])
    # An unselected field changes without affecting row counts, selected values or file size.
    hive.write_bytes(birds.replace(b"2007", b"2008", 1))
    reject = tmp / "rejected.sql"
    fit(*validated, "--output", reject, fail="No matching validation fit")
    hive.write_bytes(birds)
    fit(*validated, "--id", "bird_id", "--output", reject, fail="No matching validation fit")
    fit(*validated, "--max-depth", "4", "--output", reject, fail="No matching validation fit")
    report.write_text(json.dumps(dict(trial, train_rows=0)))
    fit(*validated, "--output", reject, fail="No matching validation fit")
    report.write_text(json.dumps(result))
    fit(*validated, "--output", reject, fail="No matching validation fit")
    assert not reject.exists()

    # DuckDB's virtual filename must be invisible, but a physical header remains valid.
    filename = [hive, *MASS[1:-2], "filename", "sex"]
    fit(*filename, "--output", reject, fail="filename")
    assert not reject.exists()
    hive.write_bytes(birds.replace(b"island,", b"filename,", 1))
    real, physical_sql = export(tmp / "physical.sql", filename, 274)
    assert math.isclose(real["model_mae"], result["model_mae"]) and str(hive) not in physical_sql

    # Score successive batches in fresh sessions with no access to the target or the fit.
    clean = score(mass, """SELECT 1 AS id, 'male' AS sex, 'Dream' AS island,
                          45 AS bill_length_mm, 17 AS bill_depth_mm, 200 AS flipper_length_mm""")
    batch = r"""SELECT * FROM (VALUES
        (9, NULL, NULL, NULL, NULL, NULL),
        (4, ' 45 ', '17', '200', ' Dream ', E'\tmale\n'),
        (2, 'bad', 'NaN', 'inf', 'Unseen island', ' NA ')
    ) AS t(id, bill_length_mm, bill_depth_mm, flipper_length_mm, island, sex)"""
    later = score(mass, batch)
    assert set(later) == {2, 4, 9} and set(clean[1]) == {"id", "prediction"}
    assert later[4]["prediction"] == clean[1]["prediction"]
    assert later[2]["prediction"] == later[9]["prediction"]
    score(mass, batch.replace("(4,", "(9,"), fail="unique and non-null")
    score(mass, batch.replace("(4,", "(NULL,"), fail="unique and non-null")

    pilot = fit(*MASS, "--calibrate", "--pilot")
    assert (pilot["train_rows"], pilot["calibration_rows"], pilot["eval_rows"]) == (138, 68, 68)
    report.write_text(json.dumps(pilot))
    fit(*MASS, "--pilot-report", report, "--output", reject, fail="No matching validation fit")
    calibrated, sql = export(tmp / "calibrated.sql", [*MASS, "--calibrate", "--pilot-report", report], 206)
    assert calibrated["calibration_rows"] == 68 and math.isfinite(calibrated["offset"])
    assert str(calibrated["offset"]) in sql and calibrated["offset"] != pilot["offset"]

    # A tune.py array can be used directly. Match the chosen candidate and threshold.
    search = run(sys.executable, PLUGIN / "skills/duckboost-tune/scripts/tune.py", *BINARY,
                 "--duckdb", CLI, "--plan", "balanced")
    report.write_text(json.dumps(search))
    checked = [*BINARY, "--pilot-report", report]
    fit(*checked, "--threshold", "0.5", "--output", reject, fail="No matching validation fit")
    assert not reject.exists()
    binary, sql = export(tmp / "event.sql", checked, 276)
    assert binary["pilot_checked"] and binary["contract"]["id"] == 'tag "ID"'
    assert binary["actual_positive"] == 24 and 0 < binary["model_brier"] < binary["baseline_brier"]
    assert binary["threshold"] == 0.4
    fresh = score(sql, '''SELECT * FROM (VALUES ('a', 36, 18, 180), ('b', 50, 15, 220))
                    AS t("tag ""ID""", bill_length_mm, bill_depth_mm, flipper_length_mm)''')
    assert set(fresh) == {"a", "b"}
    for item in fresh.values():
        assert set(item) == {"id", "probability", "predicted_positive"}
        assert 0 <= item["probability"] <= 1 and item["predicted_positive"] == (item["probability"] >= 0.4)
    fit(*BINARY, "--calibrate", "--pilot", fail="regression only")
    fit(*MASS, "--id", "ISLAND", "--pilot", fail="distinct names")

    # A large imbalanced dataset exercises the two stratified pilot caps and SQL quoting.
    data = tmp / "Bird's nest.csv"
    with data.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["event", 'raw "size"', "group"])
        for n in range(5500):
            writer.writerow(["it's here" if n % 10 == 0 else "other", n % 13, "O'Brien"])
        writer.writerows([[" NA ", 10, "a"], ["  ", 10, "b"]])
    case = [data, "--target", "event", "--positive", "it's here", "--numeric", 'raw "size"',
            "--categorical", "group", "--pilot", "--n-estimators", "5"]
    sample = fit(*case)
    assert sample["train_rows"] == 2000 and sample["eval_rows"] == 1000
    assert sample["actual_positive"] == 100 and sample["excluded_targets"] == 2
    assert sample["stage"] == "validation" and sample["trees"] == 5
    assert math.isclose(sample["model_brier"], fit(*case)["model_brier"])

print("Scoring SQL passed regression, optional calibration, binary decisions and new-batch checks.")
