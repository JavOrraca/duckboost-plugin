"""Check both plugin layouts and run the SQL examples from the six skills."""

from itertools import product
import json
from pathlib import Path
from runpy import run_path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/duckboost"
CLI = sys.argv[1] if len(sys.argv) > 1 else "duckdb"
if Path(CLI).is_file():
    CLI = str(Path(CLI).resolve())  # The examples run from the installed plugin root.


def manifest(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def run(sql, cwd=PLUGIN, cli=CLI):
    result = subprocess.run(
        [cli, "-no-init", "-no-agent", "-bail", "-jsonlines", ":memory:"],
        input=sql + "\n", cwd=cwd, check=True, stdout=subprocess.PIPE, text=True,
    )
    return [json.loads(line) for line in result.stdout.splitlines() if line]


def blocks_for(name, language="sql"):
    path = PLUGIN / "skills" / f"duckboost-{name}" / "SKILL.md"
    text = path.read_text(encoding="utf-8")
    assert text.startswith(f"---\nname: {path.parent.name}\ndescription: "), path
    assert "python" not in text.lower() and ".py" not in text and "--pilot-report" not in text, path
    return re.findall(rf"^```{language}\n(.*?)^```$", text, re.M | re.S)


def examples(name, source=None):
    blocks = blocks_for(name)
    assert any("data/penguins.csv" in sql for sql in blocks), name
    if source:
        blocks = [re.sub(r"read_csv\('data/penguins.csv'[^)]*\)", source, sql) for sql in blocks]
    return [run(sql) for sql in blocks]


valid_version = run_path(str(ROOT / "scripts/package.py"))["valid_version"]
for value in ("0.2.2", "0.2.2.1", "1.10.0.12"):
    assert valid_version(value), value
for value in (None, "0.2", "0.2.02", "0.2.2.0", "0.2.2.01", "0.2.2.1.1", "0.2.2.rc1", "v0.2.2.1"):
    assert not valid_version(value), value

codex = manifest(".agents/plugins/marketplace.json")
claude = manifest(".claude-plugin/marketplace.json")
assert codex["name"] == claude["name"] == "duckboost-tools"
assert codex["plugins"][0]["source"]["path"] == claude["plugins"][0]["source"] == "./plugins/duckboost"
plugins = [manifest(f"plugins/duckboost/.{client}-plugin/plugin.json") for client in ("codex", "claude")]
entries = [*plugins, codex["plugins"][0], claude["plugins"][0]]
assert all(p["name"] == "duckboost" for p in entries)
assert len({p["version"] for p in entries}) == 1
assert plugins[0]["skills"] == "./skills/"

status, setup = examples("setup")
assert status[0]["engine"] == "v2.0.1" and setup[-1]["can_predict"]

[profile] = examples("prepare")
assert profile[0]["birds"] == 344 and profile[0]["missing_mass"] == 2
assert profile[0]["missing_sex"] == 11
assert int(profile[0]["invalid_mass"]) == int(profile[0]["changed_labels"]) == 0
assert int(profile[0]["nonfinite_mass"]) == 0
assert {r["measurement"] for r in profile[1:]} == {"bill_length_mm", "bill_depth_mm", "flipper_length_mm"}
assert all(r["records"] == 344 and r["missing"] == 2 and r["invalid"] == 0 for r in profile[1:])

# Reuse the documented cleanup and aggregation on dirty values.
[dirty] = examples("prepare", """(SELECT 'Adelie' AS species, 'male' AS sex, x AS body_mass_g,
    x AS bill_length_mm, x AS bill_depth_mm, x AS flipper_length_mm
    FROM (VALUES (' NA '), ('NaN'), ('inf'), ('-inf'), ('oops'), (' 32 '), ('33')) AS t(x))""")
assert dirty[0]["missing_mass"] == 1
assert int(dirty[0]["invalid_mass"]) == 1 and int(dirty[0]["nonfinite_mass"]) == 3
for row in dirty[1:]:
    assert (row["missing"], row["invalid"], int(row["nonfinite"])) == (1, 1, 3)
    assert (row["smallest_mm"], row["largest_mm"]) == (32, 33)

[regression] = examples("regression")
assert [r["birds"] for r in regression[:-1]] == [69, 69, 68, 68, 68]
result = regression[-1]
assert result["validation_rows"] == 68 and 0 < result["model_mae_g"] < result["baseline_mae_g"]

binary, multiclass = examples("classification")
assert [r["birds"] for r in binary[:5]] == [69, 69, 69, 69, 68]
assert {float(r["cutoff"]) for r in binary[5:]} == {0.25, 0.5}
for row in binary[5:]:
    assert row["validation_rows"] == 69
    assert int(row["model_cost"]) == 3 * int(row["missed"]) + int(row["false_alarms"])
    assert int(row["model_cost"]) < int(row["baseline_cost"])
    assert 0 <= row["model_brier"] < row["baseline_brier"]
assert {r["label"] for r in multiclass} == {0, 1, 2}
assert sum(r["n"] for r in multiclass) == 68
correct = sum(r["n"] for r in multiclass if r["label"] == r["predicted"])
assert correct > sum(r["n"] for r in multiclass if r["label"] == r["guess"])


def settings(row):
    return row["rounds"], row["depth"], float(row["rate"])


[grid] = examples("tune")
assert len(grid) == 80
assert set(map(settings, grid)) == set(product(
    (30, 60, 100, 200, 500), (2, 3, 4, 5), (0.01, 0.03, 0.05, 0.1)))
assert all(int(r["trees"]) == r["rounds"] and r["sql_bytes"] > 0 for r in grid)
assert all(r["train_rows"] == 206 and r["validation_rows"] == 68 for r in grid)
assert all(r["baseline_mae_g"] == result["baseline_mae_g"] for r in grid)
assert all(0 < r["validation_mae_g"] for r in grid)
initial = next(row for row in grid if settings(row) == (30, 3, 0.1))
assert initial["validation_mae_g"] == result["model_mae_g"]
[chosen] = [row for row in grid if row["selected"]]
assert chosen["validation_mae_g"] <= grid[0]["validation_mae_g"] + 5
assert chosen["sql_bytes"] <= grid[0]["sql_bytes"]
assert settings(chosen) == (30, 2, 0.1), "Keep the standalone export in step with model selection."

# A custom grid can use values outside the walkthrough and has no hardcoded winner.
[tune] = blocks_for("tune")
custom_sql = (tune.replace("[30, 60, 100, 200, 500]", "[7, 11, 11]")
              .replace("[2, 3, 4, 5]", "[1]").replace("[0.01, 0.03, 0.05, 0.1]", "[0.025, 0.2]")
              .replace("margin_g = 5", "margin_g = 0"))
custom = run(custom_sql)
assert len(custom) == 4 and set(map(settings, custom)) == set(product((7, 11), (1,), (0.025, 0.2)))
assert [r for r in custom if r["selected"]] == [custom[0]]
# Removing the test birds after assignment must leave the validation comparison unchanged.
before_fit = "CREATE TEMP TABLE fits AS"
assert before_fit in custom_sql
assert run(custom_sql.replace(before_fit, "DELETE FROM birds WHERE fold = 5;\n" + before_fit)) == custom

# Exercise the CLI's actual file-writing command and .read in a fresh process.
[fit] = blocks_for("export")
save, replay = blocks_for("export", "text")
with TemporaryDirectory() as folder:
    root = Path(folder)
    (root / "data").mkdir()
    (root / "data/penguins.csv").write_bytes((PLUGIN / "data/penguins.csv").read_bytes())
    probes = """
    SELECT p.id, duckboost_predict_raw(model, p) AS prediction
    FROM (VALUES
      ('P101', 43.1::DOUBLE, 17.2::DOUBLE, 205::DOUBLE, 'Dream', 'male'),
      ('P102', NULL, 16.2, 216, 'New island', NULL),
      ('P103', NULL, NULL, NULL, NULL, 'female')
    ) p(id, bill_length_mm, bill_depth_mm, flipper_length_mm, island, sex)
    CROSS JOIN final_fit;
    """
    report, check, *expected = run(fit + save + probes, root)
    assert report["test_rows"] == 68 and 0 < report["test_mae_g"] < report["baseline_mae_g"]
    assert check["rows_checked"] == check["unique_ids"] == int(check["matches"]) == 68
    assert check["max_error_g"] <= 1e-8
    query = (root / "my-mass.sql").read_text(encoding="utf-8")
    assert not re.search(r"\bduckboost_\w+\s*\(", query, re.I) and query.strip().endswith(";")

    verify = CLI if len(sys.argv) < 3 else str(Path(sys.argv[2]).resolve())
    status, *scores = run(replay, root, verify)
    if len(sys.argv) >= 3:
        assert not status["loaded"], "Pass a stock CLI for the optional verification step."
    assert len(scores) == 2 and {row["id"] for row in scores} == {"P101", "P102"}
    malformed = """
    CREATE TEMP VIEW incoming AS
    SELECT 'P103' AS id, 'oops' AS bill_length_mm, 'NaN' AS bill_depth_mm,
           'inf' AS flipper_length_mm, ' ' AS island, ' female ' AS sex;
    """
    scores += run(malformed + query, root, verify)
    actual = {r["id"]: r["prediction"] for r in scores}
    assert len(scores) == len(expected) == len(actual) == 3
    assert all(abs(actual[r["id"]] - r["prediction"]) <= 1e-8 for r in expected)

print("Both marketplaces, all six SQL skills, editable grids and exported scoring passed.")
