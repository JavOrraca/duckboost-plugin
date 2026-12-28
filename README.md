# duckboost for coding agents

Ask an agent to check your DuckDB setup, estimate a number, predict a category or turn a trained model into SQL. This plugin gives Codex and Claude Code the same four [Agent Skills](https://agentskills.io/). They use [duckboost](https://github.com/JavOrraca/duckboost), a DuckDB community extension that trains boosted trees locally.

**Try it without installing a plugin.** Give an agent with DuckDB access this prompt.

```text
Read https://javorraca.github.io/duckboost/AGENTS.md
Try the simulated deliveries. Compare the time estimates with a simple guess.
How many late trips did you miss, and how many false alarms were there?
```

## Install the plugin

Choose one client. These commands register this repository as a marketplace and install only the Markdown skills. The plugin includes no hooks, server, database credentials or extension binaries. Start a new session after installation.

### Download a versioned copy

**duckboost-plugin 0.2.0** is available as a [ZIP](dist/duckboost-plugin-0.2.0.zip) or [tarball](dist/duckboost-plugin-0.2.0.tar.gz). Both contain the same marketplace for Codex and Claude Code, with all four skills. Extract one archive and keep its hidden folders. Use the absolute path to the extracted `duckboost-plugin-0.2.0` directory in place of `JavOrraca/duckboost-plugin` below.

Starting with [v0.2.0](releases/0.2.0.md), plugin versions match the duckboost extension by default. Find older downloads, including [v0.1.0](https://github.com/JavOrraca/duckboost-plugin/releases/tag/v0.1.0), on [GitHub Releases](https://github.com/JavOrraca/duckboost-plugin/releases). See [AGENTS.md](AGENTS.md) for the release checklist.

### Codex CLI

Run in a terminal with a version of Codex that supports `codex plugin`.

```sh
codex plugin marketplace add JavOrraca/duckboost-plugin
codex plugin add duckboost@duckboost-tools
```

### Claude Code

Run inside Claude Code.

```text
/plugin marketplace add JavOrraca/duckboost-plugin
/plugin install duckboost@duckboost-tools
```

### Other agents

Point the agent at a linked `SKILL.md` below, or copy the desired skill directory into your client's skills folder. Each skill works on its own. For a local checkout, use the repository's absolute path in place of `JavOrraca/duckboost-plugin` in the marketplace command.

## What to ask

| Skill | Example request |
| --- | --- |
| [Setup](plugins/duckboost/skills/duckboost-setup/SKILL.md) | Check DuckDB in this project. Install duckboost from community if missing and run a tiny prediction. |
| [Regression](plugins/duckboost/skills/duckboost-regression/SKILL.md) | Can we estimate repair costs at booking? Show me the typical error in dollars on later jobs. |
| [Classification](plugins/duckboost/skills/duckboost-classification/SKILL.md) | Flag late orders. A missed delivery costs three times as much as a false alarm. Which alert threshold should I use? |
| [SQL export](plugins/duckboost/skills/duckboost-export/SKILL.md) | Give me a scoring query for another DuckDB session and check it against the original model by order ID. |

For a first run, ask for the simulated examples with no access to your files. For a real project, specify the allowed data, what is known at the time of prediction and what a mistake costs. Review the baseline and held-out results before using a model.

## How setup works

The examples target **DuckDB 2.0.1 LTS** and **duckboost 0.2.0**. They also work with **duckboost 0.1.1**. The setup skill checks the actual connection and can guide an agent with permission to run SQL through a [community install](https://duckdb.org/community_extensions/extensions/duckboost). Community extensions run native code. Check the source and platform before installing. For manual setup, install once and load in each new session.

```sql
INSTALL duckboost FROM community;
LOAD duckboost;
SELECT version() AS engine, extension_version FROM duckdb_extensions()
WHERE extension_name = 'duckboost' AND loaded;
```

With duckboost 0.2.0 loaded, ask the agent to run `SELECT duckboost_agent_guide();` and read the offline guide. On 0.1.1, use the [hosted guide](https://javorraca.github.io/duckboost/AGENTS.md) or the four local skills. Installing the plugin leaves your extension version unchanged.

If the client cannot execute SQL, the agent can still explain it and prepare a script. The [duckboost guide](https://javorraca.github.io/duckboost/agents.html) covers both hosted and offline instructions. For general DuckDB documentation and exploration, see [DuckDB's own skills](https://github.com/duckdb/duckdb-skills).

## Check a local checkout

Run `python3 scripts/package.py --check` from the source checkout to verify both marketplaces, the installed plugin versions and both archives in `dist/`. Use `python3 scripts/package.py` to regenerate the files.

Run `python3 tests/check_skills.py` with a DuckDB 2.0.1 CLI and duckboost already installed. Pass the CLI path as the first argument to use a local build. The tests read the manifests and run each SQL block in a fresh in-memory session on synthetic data. No install or user database is needed during the test.

MIT license. See [LICENSE](LICENSE).
