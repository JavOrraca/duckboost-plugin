"""Compare small training-only fits using the same pipeline that writes scoring SQL."""

import argparse
from itertools import product
import json
from pathlib import Path
import subprocess
import sys


INITIAL = (30, 3, 0.1)
PREVIEW = {"Initial": INITIAL, "Balanced": (60, 3, 0.1), "Thorough": (100, 4, 0.05)}
HERE = Path(__file__).resolve().parent
# Per-skill uploads include a local copy. Marketplace installs share one helper.
WORKFLOW = HERE / "workflow.py"
if not WORKFLOW.is_file():
    WORKFLOW = HERE.parents[1] / "duckboost-export" / "scripts" / "workflow.py"


def candidates(plan):
    if plan == "preview":
        return PREVIEW.items()
    if plan == "quick":
        return [("Initial", INITIAL)]
    depths, rates = ([2, 3], [0.1]) if plan == "balanced" else ([2, 3, 4], [0.1, 0.05])
    return [(plan.title(), settings) for settings in product([30, 60, 100], depths, rates)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--plan", choices=["preview", "quick", "balanced", "thorough"], default="preview")
    parser.add_argument("--target", required=True)
    parser.add_argument("--numeric", nargs="+", default=[])
    parser.add_argument("--categorical", nargs="+", default=[])
    parser.add_argument("--positive", help="Positive class for a binary target")
    parser.add_argument("--threshold", type=float)
    parser.add_argument("--id", default="id", help="Incoming ID column used to measure the scoring query")
    parser.add_argument("--calibrate", action="store_true", help="Reserve fold 3 for a median residual correction")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--duckdb", default="duckdb")
    args = parser.parse_args()
    # Deliberately no --output option. Only the separately chosen final fit may see test scores.
    base = [
        sys.executable, str(WORKFLOW), str(args.csv.resolve()), "--pilot",
        "--target", args.target, "--id", args.id, "--seed", str(args.seed), "--duckdb", args.duckdb,
    ]
    if args.numeric:
        base.extend(["--numeric", *args.numeric])
    if args.categorical:
        base.extend(["--categorical", *args.categorical])
    if args.positive is not None:
        base.extend(["--positive", args.positive])
    if args.threshold is not None:
        base.extend(["--threshold", str(args.threshold)])
    if args.calibrate:
        base.append("--calibrate")
    results = []
    before = args.csv.stat()
    for label, (rounds, depth, rate) in candidates(args.plan):
        proc = subprocess.run(
            [*base, "--n-estimators", str(rounds), "--max-depth", str(depth), "--learning-rate", str(rate)],
            stdout=subprocess.PIPE, text=True,
        )
        if proc.returncode:
            raise SystemExit(proc.returncode)
        row = json.loads(proc.stdout)
        after = args.csv.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            parser.error("The CSV changed during the search. Use a fixed snapshot and retry.")
        if row["stage"] != "validation":
            parser.error("Expected a validation-only fit.")
        if results and row["contract"] != results[0]["contract"]:
            parser.error("The CSV or input contract changed between candidates.")
        results.append(dict(plan=label, **row))
    print(json.dumps(results, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
