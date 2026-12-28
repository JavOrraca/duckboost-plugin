"""Check both plugin layouts and execute the examples in the actual SKILL.md files."""

import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CLI = sys.argv[1] if len(sys.argv) > 1 else "duckdb"


def manifest(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def run(sql):
    result = subprocess.run(
        [CLI, "-no-init", "-bail", "-jsonlines", ":memory:", "-c", sql],
        check=True, stdout=subprocess.PIPE, text=True,
    )
    return [json.loads(line) for line in result.stdout.splitlines() if line]


def examples(name):
    path = ROOT / "plugins/duckboost/skills" / f"duckboost-{name}" / "SKILL.md"
    text = path.read_text(encoding="utf-8")
    assert text.startswith(f"---\nname: {path.parent.name}\ndescription: ")
    return [run(sql) for sql in re.findall(r"^```sql\n(.*?)^```$", text, re.M | re.S)]


codex = manifest(".agents/plugins/marketplace.json")
claude = manifest(".claude-plugin/marketplace.json")
assert codex["name"] == claude["name"] == "duckboost-tools"
assert codex["plugins"][0]["source"]["path"] == claude["plugins"][0]["source"] == "./plugins/duckboost"
plugins = [manifest(f"plugins/duckboost/.{client}-plugin/plugin.json") for client in ("codex", "claude")]
assert all(p["name"] == "duckboost" for p in [*plugins, codex["plugins"][0], claude["plugins"][0]])
assert plugins[0]["version"] == plugins[1]["version"]
assert plugins[0]["skills"] == "./skills/"

status, setup = examples("setup")
assert status[0]["engine"] == "v2.0.1" and setup[-1]["can_predict"]
[regression] = examples("regression")
result = regression[-1]
assert result["test_rows"] == 60 and result["model_mae"] < result["baseline_mae"]
binary, multiclass = examples("classification")
result = binary[-1]
assert result["test_rows"] == 120 and int(result["model_cost"]) < int(result["baseline_cost"])
assert {r["label"] for r in multiclass} == {0, 1, 2}
assert sum(r["n"] for r in multiclass) == 74  # Stratified counts round per class.
[export] = examples("export")
assert export == [{"agrees": True}]
print("Both manifests and all four skills passed.")
