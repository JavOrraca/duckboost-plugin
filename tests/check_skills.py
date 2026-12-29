"""Check both plugin layouts and run the SQL examples from the six skills."""

import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/duckboost"
CLI = sys.argv[1] if len(sys.argv) > 1 else "duckdb"
if Path(CLI).is_file():
    CLI = str(Path(CLI).resolve())  # The examples run from the installed plugin root.


def manifest(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def run(sql):
    result = subprocess.run(
        [CLI, "-no-init", "-bail", "-jsonlines", ":memory:", "-c", sql],
        cwd=PLUGIN, check=True, stdout=subprocess.PIPE, text=True,
    )
    return [json.loads(line) for line in result.stdout.splitlines() if line]


def examples(name, source=None):
    path = PLUGIN / "skills" / f"duckboost-{name}" / "SKILL.md"
    text = path.read_text(encoding="utf-8")
    assert text.startswith(f"---\nname: {path.parent.name}\ndescription: "), path
    blocks = re.findall(r"^```sql\n(.*?)^```$", text, re.M | re.S)
    assert any("data/penguins.csv" in sql for sql in blocks), path
    if source:
        blocks = [re.sub(r"read_csv\('data/penguins.csv'[^)]*\)", source, sql) for sql in blocks]
    return [run(sql) for sql in blocks]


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

[preview] = examples("tune")
assert len(preview) == 3 and {r["plan"] for r in preview} == {"Initial", "Balanced", "Thorough"}
assert all(int(r["trees"]) > 0 and int(r["sql_bytes"]) > 0 for r in preview)
assert all(r["validation_rows"] == 68 and r["validation_mae_g"] > 0 for r in preview)
initial = next(row for row in preview if row["plan"] == "Initial")
assert initial["baseline_mae_g"] == result["baseline_mae_g"]
assert initial["validation_mae_g"] == result["model_mae_g"]
[export] = examples("export")
assert export == [{"agrees": True}]
print("Both marketplaces, both manifests and all six skills passed.")
