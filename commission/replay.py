"""Falsify proposed loss bounds on measured suction signal windows."""

import argparse
import csv
from bisect import bisect_left
from collections import defaultdict
from decimal import Decimal, DecimalException
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "testbed"))
from engine import floor_value, check


def read(path):
    trials = defaultdict(list)
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        check(
            reader.fieldnames == ["surface", "elapsed_ns", "suction"],
            "Expected surface,elapsed_ns,suction exactly once in order",
        )

        for row in reader:
            check(
                None not in row and all(v and v.strip() for v in row.values()),
                f"Missing or extra field at line {reader.line_num}",
            )
            value = Decimal(row["suction"])

            check(
                value.is_finite()
                and value.copy_abs() <= 1_000_000
                and value.as_tuple().exponent >= -1000,
                f"Invalid signal at line {reader.line_num}",
            )

            points = trials[row["surface"]]
            t = int(row["elapsed_ns"])
            check(t >= 0 and (not points or points[-1][0] < t), "Nonmonotonic input")
            # Quantize down to tenths, keeping negative observations for scoring.
            numerator, denominator = value.as_integer_ratio()
            points.append((t, numerator * 10 // denominator))

    check(trials and all(len(v) > 1 for v in trials.values()), "Missing measurements")
    return trials


def evaluate(points, rate, horizon_ms, threshold):
    times = [t for t, v in points]
    checked = grants = breaches = crossings = withheld = eligible = 0
    worst = None

    for i, (t, value) in enumerate(points):
        k = bisect_left(times, t + horizon_ms * 1000000, lo=i + 1)
        if k == len(points):
            break
        end, actual = points[k]
        checked += 1
        if value < threshold:
            continue
        eligible += 1
        lower = floor_value(value, rate, end - t)
        if lower > actual:
            breaches += 1
            gap = lower - actual
            if worst is None or gap > worst[0]:
                worst = (gap, t, end, value, lower, actual)

        if lower >= threshold:
            grants += 1
            crossings += actual < threshold
        elif actual >= threshold:
            withheld += 1

    check(checked, "Horizon exceeds trace")
    return (checked, grants, breaches, crossings, withheld), worst, eligible


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--csv", type=Path, default=Path(__file__).with_name("suction.csv")
    )
    parser.add_argument("--rate", type=int, default=100, help="signal units per second")
    parser.add_argument("--threshold", type=int, default=20, help="signal units")
    parser.add_argument(
        "--ms", type=int, default=40, help="minimum observation interval"
    )
    parser.add_argument(
        "--require-bound",
        action="store_true",
        help="exit 1 for any lower-bound violation",
    )

    args = parser.parse_args()
    check(
        0 <= args.rate <= 1000 and args.threshold > 0 and args.ms > 0,
        "Invalid envelope",
    )
    results = []
    empty = []
    print(
        "surface  windows  grants  bound_misses  threshold_misses  withheld_above  eligible"
    )

    for name, points in read(args.csv).items():
        counts, worst, eligible = evaluate(
            points, args.rate * 10, args.ms, args.threshold * 10
        )
        results.append(counts)
        if not eligible:
            empty.append(name)
        print(name, *counts, eligible)
        if worst:
            gap, t, end, value, lower, actual = worst
            print(
                f"  worst at {t / 1e6:.3f} to {end / 1e6:.3f} ms, start {value / 10}, floor {lower / 10}, observed {actual / 10}"
            )

    total = list(map(sum, zip(*results)))
    print("ALL", *total)
    if empty:
        print("Insufficient coverage for", ", ".join(empty))
        if args.require_bound and not total[2]:
            return 2
    return int(args.require_bound and total[2] > 0)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, DecimalException, csv.Error) as exc:
        print(f"Invalid input — {exc}", file=sys.stderr)
        sys.exit(2)
