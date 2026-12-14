"""Generate an inspectable negative acceptance case from a measured CSV."""

import argparse
import csv
from decimal import DecimalException
from bisect import bisect_left
import hashlib
import json
from copy import deepcopy
from pathlib import Path
import sys

from replay import evaluate, read
from check import strict_json
from engine import Guest, check, compile_plan, digest, request, floor_value


def materialize(
    raw, series, rate, ms, threshold, budget, error, unit, expect, crossing=False
):
    points = read(raw)
    check(series in points, "Unknown series")
    check(
        0 <= rate <= 1000 and ms > 0 and 0 < threshold <= 10000 and error >= 0,
        "Invalid rate, interval, threshold or allowance",
    )
    _, worst, eligible = evaluate(points[series], rate * 10, ms, threshold * 10)
    check(eligible and worst, "No eligible lower-bound violation")

    if crossing:
        timestamps = [t for t, _ in points[series]]
        candidates = []
        for t, v in points[series]:
            k = bisect_left(timestamps, t + ms * 1000000)
            if k == len(timestamps):
                break
            stop, actual = points[series][k]
            lower = floor_value(v, rate * 10, stop - t)
            if actual < threshold * 10 <= lower:
                candidates.append((lower - actual, t, stop, v, lower, actual))

        check(candidates, "No threshold crossing")
        worst = max(candidates)
    _, start, end, before, floor, after = worst
    check(
        after < threshold * 10 <= floor,
        "Worst miss does not straddle the requested threshold",
    )
    req = deepcopy(request("wafer"))
    job = req["plan"]["jobs"][0]
    job.update(name="Signal challenge", budget=budget)

    job["peers"][0].update(
        name="Recorded suction",
        unit=unit + " tenths",
        before=before,
        after=after,
        minimum=threshold * 10,
        maximum=100000,
        post=threshold * 10,
        loss=rate * 10,
        error=error,
    )

    compile_plan(req)
    expected = {
        "target": 0,
        "victim": 0,
        "plan_sha256": digest(req["plan"]),
        "reason": [expect],
        "applications": [int(expect == "bad_effect")],
        "final": ["safe"],
        "held": req["plan"]["resources"],
    }

    return {
        "schema": 1,
        "csv_sha256": hashlib.sha256(
            raw.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest(),
        "series": series,
        "interval_ns": [start, end],
        "floor_tenths": floor,
        "minimum_interval_ms": ms,
        "age_source": "guest monotonic acquisition to grant",
        "request": req,
        "expect": expected,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("csv", type=Path)
    ap.add_argument("series")
    ap.add_argument("out", type=Path)
    ap.add_argument("--rate", type=int, required=True, help="integer signal units/s")
    ap.add_argument("--threshold", type=int, required=True, help="integer signal units")
    ap.add_argument("--unit", required=True)
    ap.add_argument("--ms", type=int, default=40)
    ap.add_argument("--budget", type=int, default=25)
    ap.add_argument("--error-tenths", type=int, default=0)
    ap.add_argument("--expect", choices=["margin", "bad_effect"], required=True)
    ap.add_argument(
        "--crossing",
        action="store_true",
        help="Choose the largest miss crossing the threshold",
    )

    ap.add_argument("--guest", help="optional SSH alias for a live run")
    args = ap.parse_args()
    case = materialize(
        args.csv,
        args.series,
        args.rate,
        args.ms,
        args.threshold,
        args.budget,
        args.error_tenths,
        args.unit,
        args.expect,
        args.crossing,
    )

    args.out.mkdir(parents=True, exist_ok=True)

    def save(name, data):
        path = args.out / name
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        if path.exists():
            check(
                strict_json(path.read_bytes()) == data,
                f"Refusing to replace {path}. Use a new output directory.",
            )
        else:
            path.write_text(text, encoding="utf-8", newline="\n")

    save("mapping.json", case)
    save("plan.json", case["request"]["plan"])
    save("suite.json", {"wafer-clean": case["expect"]})
    print("Witness", case["interval_ns"], "ns, expected", args.expect)

    if args.guest:
        check(
            not (args.out / "wafer-clean.json").exists(),
            "Existing trial. Use a new directory.",
        )
        run = Guest(args.guest).run(case["request"])
        save("wafer-clean.json", run)
        from check import evaluate as assess

        result = assess(run, case["expect"])
        check(not result["errors"], str(result["errors"]))
        cert = run["report"]["certificates"].get("0")
        print("Guest acceptance passed")

        print(
            "Signal unit",
            args.unit,
            "| allowance",
            args.error_tenths / 10,
            "| recorded interval ms",
            (case["interval_ns"][1] - case["interval_ns"][0]) / 1e6,
            "| recorded floor",
            case["floor_tenths"] / 10,
            "| guest horizon ms",
            cert["horizon_ns"][0] / 1e6 if cert else "no grant",
            "| grant floor",
            cert["floors"][0] / 10 if cert else "no grant",
        )

    print(
        f'python commission/check.py "{args.out / "suite.json"}" --records "{args.out}"'
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, DecimalException, csv.Error) as exc:
        print(f"Cannot accept witness — {exc}", file=sys.stderr)
        sys.exit(2)
