"""Check commissioning expectations against audited batches. Exit 1 on mismatch."""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "testbed"))
from engine import UI, check, digest, pulse_history, validate


def strict_json(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            check(key not in result, f"Duplicate JSON key {key!r}")
            result[key] = value
        return result

    return json.loads(data, object_pairs_hook=unique)


def describe(record):
    validate(record)
    plan = record["request"]["plan"]
    rows = record["rows"]
    report = record["report"]
    held = 0
    jobs = []

    for j, job in enumerate(plan["jobs"]):
        final = report["final"][j]
        if final in ("safe", "locked"):
            held |= job["mask"]
        plant = next(r for r in rows if r.get("plant") == j)
        cert = report["certificates"].get(str(j))
        units = [p["unit"] for p in job["peers"] if p["weight"]]

        jobs.append(
            dict(
                name=job["name"],
                final=final,
                reason=report["reasons"][j],
                granted=cert is not None,
                applications=plant["applications"],
                applied_ns=plant["applied_ns"],
                capacity=f"{cert['capacity']} {units[0]}" if cert and units else None,
            )
        )

    pulses = pulse_history(rows)
    return dict(
        max_gap_ns=max(b - a for a, b in zip(pulses, pulses[1:])),
        trial=record["trial"],
        plan_sha256=digest(plan),
        target=record["request"]["target"],
        victim=record["request"]["victim"],
        binary=record["binary"],
        jobs=jobs,
        held=[r for i, r in enumerate(plan["resources"]) if held & (1 << i)],
        max_gap_us=max(b - a for a, b in zip(pulses, pulses[1:])) / 1000,
    )


def evaluate(record, expected):
    check(type(expected) is dict, "Expected a requirement object")
    summary = describe(record)
    jobs = summary["jobs"]
    observed = {
        key: [j[key] for j in jobs]
        for key in ("final", "granted", "applications", "reason")
    }
    observed["held"] = summary["held"]
    pins = {"plan_sha256", "binary", "target", "victim"}
    observed.update({key: summary[key] for key in pins})
    check(
        expected and expected.keys() <= observed.keys() | {"max_gap_us"},
        "Unknown check",
    )
    errors = []

    for key, want in expected.items():
        if key in pins:
            if key in ("target", "victim"):
                check(type(want) is int and want >= 0, "Expected participant index")
            else:
                check(
                    type(want) is str and re.fullmatch("[0-9a-f]{64}", want),
                    "Expected SHA-256",
                )

            if observed[key] != want:
                errors.append(f"{key} expected {want}, observed {observed[key]}")
        elif key == "max_gap_us":
            check(type(want) is int and want > 0, "Expected positive pulse gap limit")
            if summary["max_gap_ns"] > want * 1000:
                errors.append(
                    f"{key} limit {want}, measured {summary['max_gap_ns'] / 1000:.3f}"
                )
        else:
            check(
                type(want) is list
                and all(
                    (key == "reason" and item is None)
                    or type(item)
                    is {"applications": int, "granted": bool}.get(key, str)
                    for item in want
                ),
                f"Invalid expectation for {key}",
            )

            if observed[key] != want:
                errors.append(f"{key} expected {want}, observed {observed[key]}")
    return dict(**summary, errors=errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path)
    parser.add_argument("--records", type=Path, default=UI / "records")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    suite = strict_json(args.suite.read_bytes())
    check(type(suite) is dict and suite, "Empty suite")
    results = {}

    for name, expected in suite.items():
        check(Path(name).name == name, "Expected a recording name")
        record = strict_json((args.records / (name + ".json")).read_bytes())
        req = record["request"]
        check(name == f"{req['scene']}-{req['fault']}", "Wrong recording")
        results[name] = evaluate(record, expected)

    check(len({r["binary"] for r in results.values()}) == 1, "Mixed binaries")
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for name, result in results.items():
            print(
                "FAIL" if result["errors"] else "PASS",
                name,
                "| held",
                ", ".join(result["held"]) or "none",
                "| max pulse gap",
                result["max_gap_us"],
                "us",
            )

            for job in result["jobs"]:
                print(
                    " ",
                    job["name"],
                    job["final"],
                    job["reason"] or "",
                    "| grant",
                    int(job["granted"]),
                    "| applied",
                    job["applications"],
                    job["capacity"] or "",
                )

            for error in result["errors"]:
                print(" ", error)
    return int(any(result["errors"] for result in results.values()))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, IndexError, KeyError) as exc:
        sys.exit(f"Invalid commissioning input — {exc}")
