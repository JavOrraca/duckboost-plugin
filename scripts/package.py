"""Build or check the shared Codex and Claude Code marketplace archives."""

import argparse
import gzip
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MARKETS = [".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json"]
PLUGIN = "plugins/duckboost"


def valid_version(value):
    """An extension version, optionally followed by a positive plugin revision."""
    component = r"(?:0|[1-9][0-9]*)"
    pattern = r"\.".join([component] * 3) + r"(?:\.[1-9][0-9]*)?"
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def version():
    versions = {}
    for path in MARKETS:
        entries = json.loads((ROOT / path).read_text(encoding="utf-8"))["plugins"]
        (entry,) = [p for p in entries if p["name"] == "duckboost"]
        versions[path] = entry["version"]
    for client in ("codex", "claude"):
        path = f"{PLUGIN}/.{client}-plugin/plugin.json"
        versions[path] = json.loads((ROOT / path).read_text(encoding="utf-8"))["version"]
    value = versions[MARKETS[0]]
    if not valid_version(value) or any(v != value for v in versions.values()):
        raise SystemExit(f"Expected matching X.Y.Z or X.Y.Z.N versions in marketplaces and manifests. Found {versions}")
    return value


def package(check, tag):
    release = version()
    if tag is not None and tag != f"v{release}":
        raise SystemExit(f"Expected tag v{release}, got {tag}")
    name = f"duckboost-plugin-{release}"
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "--", *MARKETS, "LICENSE", PLUGIN], cwd=ROOT
    ).decode().split("\0")
    # Everything tracked inside the plugin is also available to marketplace clients.
    for path in paths:
        if path.startswith(f"{PLUGIN}/") and Path(path).suffix not in {".json", ".md", ".png", ".csv", ".sql"}:
            raise SystemExit(f"Unexpected plugin file {path}. Keep optional scripts in tools/.")
    files = {f"{name}/{path}": (ROOT / path).read_bytes() for path in paths if path}
    files[f"{name}/README.md"] = (ROOT / "releases" / f"{release}.md").read_bytes()
    # Claude looks inside the plugin when the extracted directory has no Git root.
    files.setdefault(f"{name}/{PLUGIN}/README.md", files[f"{name}/README.md"])
    dist = ROOT / "dist"
    zipped = dist / f"{name}.zip"
    tarred = dist / f"{name}.tar.gz"

    if not check:
        dist.mkdir(exist_ok=True)
        # Fixed timestamps and permissions keep identical inputs reproducible.
        with zipfile.ZipFile(zipped, "w") as archive:
            for path, data in files.items():
                info = zipfile.ZipInfo(path)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
        with tarred.open("wb") as out, gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as stream:
            with tarfile.open(mode="w", fileobj=stream) as archive:
                for path, data in files.items():
                    info = tarfile.TarInfo(path)
                    info.size = len(data)
                    archive.addfile(info, io.BytesIO(data))

    # Compare the contents so validation also works across compression library versions.
    with zipfile.ZipFile(zipped) as archive:
        if archive.namelist() != list(files) or any(archive.read(p) != data for p, data in files.items()):
            raise SystemExit(f"Stale or incomplete {zipped.name}")
    with tarfile.open(tarred, "r:gz") as archive:
        if archive.getnames() != list(files) or any(
            not item.isfile() or archive.extractfile(item).read() != files[item.name] for item in archive
        ):
            raise SystemExit(f"Stale or incomplete {tarred.name}")
    print(f"Verified {zipped.name} and {tarred.name} for v{release}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the existing files without writing")
    parser.add_argument("--tag", help="Require the GitHub release tag to match the plugin version")
    args = parser.parse_args()
    package(args.check, args.tag)
