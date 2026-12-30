# Releasing duckboost-plugin

Use the duckboost extension version (`X.Y.Z`) for a matching release.
For a plugin-only update, append a positive revision number (`X.Y.Z.N`).
For example, plugin `0.2.2.1` is the first revision for duckboost `0.2.2`.
This four-part label is a project convention outside strict SemVer. Check
the supported DuckDB and duckboost versions and list them in the release
notes. Keep published versions immutable.

Every plugin release must have a matching Git tag, a GitHub Release and
both installable archives in `dist/`.

## Keep the examples consistent

- The six skills share one physical copy of `plugins/duckboost/data/penguins.csv`.
  Compare it byte for byte with `data/penguins.csv` in the matching duckboost
  checkout. Keep the attribution with the data. Run each fenced SQL example
  in a fresh session from `plugins/duckboost/`.
- Preserve the same rows, feature order, preprocessing, seed and folds across
  the regression or binary example, SQL tuning grid and final export.
  Ask before the preview and agree on candidate lists before longer runs.
  Select settings on validation data and score the test set once.
  For regression with bias correction, reserve fold 3 for the median
  residual adjustment throughout, including the pilot and final fit.
- Update the matching website instructions and app downloads in the
  duckboost repository. Include the CSV and its attribution in standalone
  skills. Keep skills self-contained with instructions and DuckDB SQL.
  The optional tools in `tools/` stay outside the installed plugin and
  all app archives. The marketplace archives have a different directory
  structure from individual skill uploads.

## Prepare a release

Use the complete plugin version, including any revision, wherever you see `VERSION`.

1. Set the duckboost entry's `version` in both marketplace configurations,
   `.agents/plugins/marketplace.json` and `.claude-plugin/marketplace.json`.
   Set the identical value in both plugin manifests,
   `plugins/duckboost/.codex-plugin/plugin.json` and
   `plugins/duckboost/.claude-plugin/plugin.json`. Clients can prefer the
   plugin manifest, so verify all four values.
2. Update the download links in `README.md` and write release notes in
   `releases/VERSION.md`. Stage new plugin files before packaging. The build
   includes tracked plugin files, both marketplace definitions and the license.
   The version's release notes double as the archive README.
3. Run `python3 scripts/package.py`. Commit both `dist/duckboost-plugin-VERSION.zip`
   and `dist/duckboost-plugin-VERSION.tar.gz` with the source changes. Keep the
   current pair in `dist/` and preserve older archives on their GitHub Releases.
4. Run `python3 scripts/package.py --check --tag vVERSION`. With Python 3.10+,
   DuckDB 2.0.1 and duckboost installed, run `python3 tests/check_skills.py`,
   `python3 tests/check_tuning.py` and `python3 tests/check_workflow.py`.
   Test supported fallback builds as well. Extract each archive into a
   clean directory. Check both clients can install the marketplace and
   find all six skills and the data. Verify that no scripts are bundled.

## Publish and verify

Use the tested, merged commit for an authorized release. The tag must be
`v` followed by the exact marketplace version. Never move an existing tag.
Use the same tag for the GitHub Release, title it `duckboost-plugin vVERSION`
and attach both files from `dist/`. GitHub's automatic source archives do
not replace these installable bundles.

After the release is authorized, run the following against the tested
commit on `main`. Set `version` from the marketplace and `commit` to the
tested commit SHA. The tag push runs the checks again and publishes the
GitHub Release with both assets only if the checks pass.

```sh
python3 scripts/package.py --check --tag "v$version"
git tag -a "v$version" "$commit" -m "duckboost-plugin v$version"
git push origin "refs/tags/v$version"
```

Verify the tag resolves to the intended commit, the two downloadable assets
match the checked-in files byte for byte, and the published URL works.
Report the release link and both archive links. A pull request alone does
not publish a release.
