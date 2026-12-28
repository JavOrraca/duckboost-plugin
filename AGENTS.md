# Releasing duckboost-plugin

Version this plugin independently of DuckDB and the duckboost extension.
Every plugin release must have a matching Git tag, a GitHub Release and
both installable archives in `dist/`. Use semantic versions (`X.Y.Z`).
The first plugin version is `0.1.0` and its tag is `v0.1.0`.

## Prepare a release

1. Set the duckboost entry's `version` in both marketplace configurations,
   `.agents/plugins/marketplace.json` and `.claude-plugin/marketplace.json`.
   Set the identical value in both plugin manifests,
   `plugins/duckboost/.codex-plugin/plugin.json` and
   `plugins/duckboost/.claude-plugin/plugin.json`. Clients can prefer the
   plugin manifest, so verify all four values.
2. Update the download links in `README.md` and write release notes in
   `releases/X.Y.Z.md`. Stage new plugin files before packaging. The build
   includes tracked plugin files, both marketplace definitions and the license.
   The version's release notes double as the archive README.
3. Run `python3 scripts/package.py`. Commit both `dist/duckboost-plugin-X.Y.Z.zip`
   and `dist/duckboost-plugin-X.Y.Z.tar.gz` with the source changes. Never
   replace a published version with different contents. Bump the version
   when the released plugin changes.
4. Run `python3 scripts/package.py --check --tag vX.Y.Z` and
   `python3 tests/check_skills.py` with DuckDB 2.0.1 and duckboost installed.
   Extract both files into clean directories. Check both clients can install
   the extracted marketplace and see all four skills.

## Publish and verify

Use the tested, merged commit for an authorized release. The tag must be
`v` followed by the exact marketplace version. Never move an existing tag.
Use the same tag for the GitHub Release, title it `duckboost-plugin vX.Y.Z`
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
