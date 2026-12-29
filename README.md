# duckboost for agents

How close can you get to a penguin's weight without a scale? Ask an agent
to use [duckboost](https://github.com/JavOrraca/duckboost) in DuckDB, compare
its estimates with a simple guess and give you a query for the next batch.
The six skills include [344 Palmer penguins](plugins/duckboost/data/README.md),
so you can try this without sharing your files.

**Start with this prompt** after installing the plugin.

```text
Check my DuckDB setup before changing anything. Use the bundled penguins
to estimate body mass. How many grams off are we on average compared
with guessing the middle weight? Show validation results and ask me
before tuning or using the final test birds.
```

For a first look without installing skills, ask your agent to
[read the duckboost guide](https://javorraca.github.io/duckboost/AGENTS.md).
That walkthrough uses fixed settings and a separate split. Compare results
only when the inputs and held-out birds match.

## Install

For **ChatGPT** and **Claude Cowork**, use the
[app instructions and downloads](https://javorraca.github.io/duckboost/plugin.html#install).
ChatGPT takes one skill ZIP at a time where Skills is available. In Cowork,
add `https://github.com/JavOrraca/duckboost-plugin` as a plugin source or use
the dedicated Cowork ZIP if your workspace permits custom plugins.

### Codex CLI

Run in a terminal with a version that supports `codex plugin`.

```sh
codex plugin marketplace add JavOrraca/duckboost-plugin
codex plugin add duckboost@duckboost-tools
codex plugin list --marketplace duckboost-tools
```

### Claude Code

Run each command inside Claude Code. Check the installed plugin with `/plugin`.

```text
/plugin marketplace add JavOrraca/duckboost-plugin
/plugin install duckboost@duckboost-tools
```

Start a new session in your project after installation.

### Local or pinned installation

Download **duckboost-plugin 0.2.2** as a [ZIP](dist/duckboost-plugin-0.2.2.zip)
or [tarball](dist/duckboost-plugin-0.2.2.tar.gz). These are complete
marketplaces for Codex and Claude Code. Extract one, keep hidden directories
and replace `JavOrraca/duckboost-plugin` above with the absolute path to the
extracted `duckboost-plugin-0.2.2` directory. See the
[release notes](releases/0.2.2.md) and
[previous downloads](https://github.com/JavOrraca/duckboost-plugin/releases).

Other agents can read any `SKILL.md` linked below. In a plugin or checkout,
run examples from `plugins/duckboost/`, where `data/penguins.csv` sits beside
`skills/`. In a standalone ChatGPT bundle, use the skill directory containing
`SKILL.md` and `data/`. Substitute the absolute CSV path if needed.

## What to ask

| Skill | Example request |
| --- | --- |
| [Setup](plugins/duckboost/skills/duckboost-setup/SKILL.md) | Can I train a model here? Check my connection and try a prediction. |
| [Prepare](plugins/duckboost/skills/duckboost-prepare/SKILL.md) | Inspect my spreadsheet. Which cells are missing? Can we turn the month columns into rows without losing empty months? |
| [Regression](plugins/duckboost/skills/duckboost-regression/SKILL.md) | Estimate a bird's weight using bill and flipper measurements, island and sex. Explain the error in grams. |
| [Classification](plugins/duckboost/skills/duckboost-classification/SKILL.md) | Is this a Gentoo? Compare missed birds and false alarms at two cutoffs. |
| [Tune](plugins/duckboost/skills/duckboost-tune/SKILL.md) | Show me a small preview. Is the extra accuracy worth a bigger scoring query? Let me choose how much to try. |
| [Export](plugins/duckboost/skills/duckboost-export/SKILL.md) | Give me one SQL query for new birds. Include data preparation and the final decision, then check it in a fresh DuckDB session. |

For your own data, tell the agent what one row means, what is known at
decision time and what mistakes cost. Keep future dates or whole groups
separate when needed. Ask for a simple baseline and an explanation of
excluded rows.

The modeling skills use validation rows to compare options. You can opt
into a small preview of error, tree count and scoring query size before
choosing **Quick** (keep the initial settings), **Balanced** (six settings)
or **Thorough** (18 settings). A larger search can still lose. Keep the
test rows untouched until the choice is fixed. Evaluate the final model
and simple guess on those same test rows once.

For a reusable prediction, ask for **one SQL query** that reads new rows
from `incoming`. It should apply the same cleaning, score the model and
return the row ID with the estimate or decision. Check agreement in a fresh
DuckDB session before sharing it. A scoring query can contain learned values.

## What runs locally

The plugin contains instructions, the sample CSV and optional Python
helpers for tuning and SQL export. It has no install hooks, credentials
or DuckDB binaries. An agent can prepare a script even if it cannot run
DuckDB. Ask which results were measured in your environment.

The optional [tuning](plugins/duckboost/skills/duckboost-tune/scripts/tune.py)
and [export](plugins/duckboost/skills/duckboost-export/scripts/workflow.py)
helpers need Python 3.10+ and the DuckDB CLI. They use fixed random splits
for independent rows. For grouped or time-dependent data, use the SQL
workflow with your own split.

On a single CSV, the helpers ignore directory names such as `region=west`
and use only columns from the file. Pass the same `--id` to tuning and
export if your incoming key has a custom name.

To check a final fit against validation, save the JSON from `tune.py` or
`workflow.py --pilot` in a new private file and add `--pilot-report pilot.json`
to the `--output` command. The helper checks the file fingerprint, headers,
cleaning rules, split counts, versions, threshold and selected settings before
testing. Keep the report local. It includes field names and any positive label.
See the [export walkthrough](plugins/duckboost/skills/duckboost-export/SKILL.md).

For regression, the export helper can adjust predictions that tend to be
too high or low. Decide before the first fit. Use `--calibrate` with both
`--pilot` and the final `--output` run. It reserves group 3 of 5 for
calibration from the start, then adds the median difference between
measured and predicted values to each estimate. Compare on group 4 before
using group 5 for the final test. Calibration can also make estimates worse.

Use **DuckDB 2.0.1 LTS** with duckboost. The SQL examples also run with
duckboost 0.1.1, 0.2.0 and 0.2.1. A [community install](https://duckdb.org/community_extensions/extensions/duckboost)
downloads native code. Check the source and platform first. Install once
and load in each session.

```sql
INSTALL duckboost FROM community;
LOAD duckboost;
SELECT version() AS engine, extension_version FROM duckdb_extensions()
WHERE extension_name = 'duckboost' AND loaded;
```

Starting with duckboost 0.2.0, `SELECT duckboost_agent_guide();` returns
the guide bundled with that build. The [latest guide](https://javorraca.github.io/duckboost/AGENTS.md)
and the local skills work without that function. See also
[DuckDB's own skills](https://github.com/duckdb/duckdb-skills).

## Verify a checkout

From the repository root, with Python 3.10+, a DuckDB 2.0.1 CLI and the
extension already installed, run the following checks.

```sh
python3 scripts/package.py --check
python3 tests/check_skills.py
python3 tests/check_tuning.py
python3 tests/check_workflow.py
```

The SQL examples run in fresh in-memory sessions. Pass a CLI path as the
first argument to a test to use a local build. See the
[release checklist](AGENTS.md) for packaging and version checks.

[MIT license](LICENSE) · [Dataset attribution and CC0 terms](plugins/duckboost/data/README.md)
