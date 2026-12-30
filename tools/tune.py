"""Compare small training-only fits using the same pipeline that writes scoring SQL."""

import argparse
from itertools import product
import json
import math
from pathlib import Path
import subprocess
import sys


INITIAL = (30, 3, 0.1)
PREVIEW = {"Initial": INITIAL, "Balanced": (60, 3, 0.1), "Thorough": (200, 4, 0.01)}
GRIDS = {
    "balanced": ([30, 60, 100], [2, 3], [0.1]),
    "thorough": ([30, 60, 100, 200, 500], [2, 3, 4, 5], [0.01, 0.03, 0.05, 0.1]),
}
WORKFLOW = Path(__file__).with_name("workflow.py")


def candidates(plan, rounds=None, depths=None, rates=None):
    if rounds or depths or rates:
        if plan:
            raise ValueError("Choose a preset with --plan or supply your own grid separately.")
        grid = []
        for choices, default in zip((rounds, depths, rates), INITIAL):
            values = dict.fromkeys(choices or [default])
            if any(not 0 < value < math.inf for value in values):
                raise ValueError("Use positive, finite grid values.")
            grid.append(values)
        return [("Custom", settings) for settings in product(*grid)]
    if plan is None:
        plan = "preview"
    if plan == "preview":
        return PREVIEW.items()
    if plan == "quick":
        return [("Initial", INITIAL)]
    return [(plan.title(), settings) for settings in product(*GRIDS[plan])]


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--plan", choices=["preview", "quick", *GRIDS],
                        help="Preset for the search. Defaults to preview without a custom grid.")
    grid = parser.add_argument_group("Custom grid", "Omit --plan. Each combination is a separate fit.")
    grid.add_argument("--n-estimators", type=int, nargs="+", metavar="N", help="Tree counts (default 30)")
    grid.add_argument("--max-depth", type=int, nargs="+", metavar="N", help="Tree depths (default 3)")
    grid.add_argument("--learning-rate", type=float, nargs="+", metavar="RATE", help="Rates (default 0.1)")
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
    try:
        settings = candidates(args.plan, args.n_estimators, args.max_depth, args.learning_rate)
    except ValueError as error:
        parser.error(str(error))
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
    for label, (rounds, depth, rate) in settings:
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
