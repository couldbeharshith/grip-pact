"""Audit the frozen medium-motion counterexample and simulated QNX response."""

import argparse
import csv
import json
import sys
from check import UI, check, evaluate, strict_json
from holdout import compare, DATA, HERE
from reconcile import reconcile
from study import sha
from witness import materialize


from pathlib import Path
from decimal import DecimalException
from replay import read, evaluate as score


def custom(path):
    spec = strict_json(path.read_bytes())
    required = {"csv", "rate", "threshold", "horizon_ms", "min_grants"}
    check(
        type(spec) is dict
        and required
        <= spec.keys()
        <= required | {"witness", "series", "budget", "binary", "clock", "surfaces"},
        "Unexpected contract fields",
    )

    for key in required - {"csv"}:
        check(
            type(spec[key]) is int and spec[key] >= int(key != "rate"), "Invalid " + key
        )

    check(
        spec["rate"] <= 1000
        and spec["threshold"] <= 10000
        and isinstance(spec["csv"], str),
        "Invalid envelope",
    )

    source = path.parent / spec["csv"]
    groups = read(source)
    if "surfaces" in spec:
        labels = spec["surfaces"]

        check(
            type(labels) is list
            and len(labels) == len(groups)
            and set(labels) == set(groups),
            "Unexpected or missing series",
        )

    if "clock" in spec:
        check(type(spec["clock"]) is dict, "Expected clock mapping")
    detail = {}
    totals = [0] * 5

    for label, points in groups.items():
        if points[-1][0] - points[0][0] < spec["horizon_ms"] * 1000000:
            counts, eligible = [0] * 5, 0
        else:
            counts, _, eligible = score(
                points, spec["rate"] * 10, spec["horizon_ms"], spec["threshold"] * 10
            )

        detail[label] = dict(
            eligible=eligible, grants=counts[1], misses=counts[2], withheld=counts[4]
        )
        totals = [a + b for a, b in zip(totals, counts)]

    sparse = [
        name for name, row in detail.items() if row["grants"] < spec["min_grants"]
    ]
    verdict = (
        "REJECT" if totals[2] else "INSUFFICIENT" if sparse else "NO OBSERVED VIOLATION"
    )

    result = dict(
        disposition=verdict,
        regression="UNTESTED",
        frozen=spec,
        hashes=dict(csv=sha(source.read_bytes().replace(b"\r\n", b"\n"))),
        counts=dict(
            zip(
                ["windows", "grants", "bound_misses", "threshold_misses", "withheld"],
                totals,
            )
        ),
        surfaces=detail,
        below_minimum=sparse,
        action="No equipment approval. Review coverage and validate on independent data.",
    )

    if "witness" in spec:
        check(type(spec["budget"]) is int and spec["budget"] > 0, "Invalid budget")
        mapping = materialize(
            source,
            spec["series"],
            spec["rate"],
            spec["horizon_ms"],
            spec["threshold"],
            spec["budget"],
            0,
            "signal",
            "bad_effect",
            True,
        )

        return review(path.parent / spec["witness"], mapping, result)
    check(spec.keys() <= required | {"surfaces"}, "Witness options require a witness")
    return result


def review(case, mapping=None, result=None):
    def load(name):
        return strict_json((case / name).read_bytes())

    mapping = mapping or materialize(
        DATA, "sinusoidal", 42, 40, 20, 25, 0, "signal", "bad_effect", True
    )
    req = mapping["request"]
    run = load("wafer-clean.json")

    check(
        load("mapping.json") == mapping
        and load("plan.json") == req["plan"]
        and load("suite.json") == {"wafer-clean": mapping["expect"]}
        and run["request"] == req,
        "Case differs from measured crossing",
    )

    check(
        run["binary"]
        == (
            result["frozen"]["binary"]
            if result
            else strict_json((UI / "records/exploration.json").read_bytes())["binary"]
        ),
        "Arena binary changed",
    )

    check(not evaluate(run, mapping["expect"])["errors"], "Unexpected response")
    history = (case / "endpoint.csv").read_bytes()
    report = reconcile(run, history, result["frozen"].get("clock") if result else None)
    if result is None:
        plan, record, counts = compare(log=lambda *args: None)
        check(counts[2] > 0 and counts[3] > 0, "Missing counterexample")

        result = dict(
            frozen=plan,
            hashes=record["pins"],
            projection_binary=record["binary"],
            counts=dict(
                zip(
                    [
                        "windows",
                        "grants",
                        "bound_misses",
                        "threshold_misses",
                        "withheld",
                    ],
                    counts,
                )
            ),
        )

    cert = run["report"]["certificates"]["0"]
    peer = req["plan"]["jobs"][0]["peers"][0]
    result.update(
        disposition="REJECT",
        regression="PASS",
        action="Keep interlocked. No retry. Refit and validate on new motion data.",
        recorded=dict(
            series=mapping["series"],
            interval_ns=mapping["interval_ns"],
            before=peer["before"] / 10,
            after=peer["after"] / 10,
            floor=mapping["floor_tenths"] / 10,
        ),
        simulated=dict(
            horizon_ns=cert["horizon_ns"][0],
            floor=cert["floors"][0] / 10,
            trace_sha256=run["sha256"],
            endpoint_sha256=sha(history.replace(b"\r\n", b"\n")),
            **report,
        ),
    )

    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--require-fit", action="store_true", help="Exit 1 when the assumption fails"
    )
    parser.add_argument("--contract", type=Path)
    args = parser.parse_args()

    try:
        result = custom(args.contract) if args.contract else review(HERE / "witness-c")
    except (
        DecimalException,
        ValueError,
        OSError,
        KeyError,
        IndexError,
        TypeError,
        csv.Error,
    ) as exc:
        if args.json:
            print(
                json.dumps(
                    dict(
                        disposition="UNRESOLVED",
                        regression="UNVERIFIED",
                        error=str(exc),
                        action="Keep interlocked.",
                    )
                )
            )
        else:
            print("UNRESOLVED — keep interlocked.", exc, file=sys.stderr)

        return 2
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        c = result["counts"]

        print(
            result["disposition"],
            "rate",
            result["frozen"]["rate"],
            "units/s | REGRESSION",
            result["regression"],
        )

        print(
            f"{c['grants']} grants in {c['windows']} windows | {c['bound_misses']} bound misses | {c['threshold_misses']} threshold crossings | {c['withheld']} withheld above threshold"
        )
        if result.get("below_minimum"):
            print("Insufficient grants on", ", ".join(result["below_minimum"]))

    if not args.json and "recorded" in result:
        raw = result["recorded"]
        guest = result["simulated"]
        start, end = raw["interval_ns"]

        print(
            raw["series"],
            raw["before"],
            "to",
            raw["after"],
            "in",
            (end - start) / 1e6,
            "ms | floor",
            raw["floor"],
            "| threshold",
            result["frozen"]["threshold"],
        )

        print(
            "Simulated QNX horizon",
            guest["horizon_ns"] / 1e6,
            "ms | floor",
            guest["floor"],
            "|",
            guest["jobs"][0]["reason"],
        )

        print(
            "Endpoint reconciled",
            ", ".join(
                f"{k} at {v / 1e6:.6f} ms"
                for k, v in guest["jobs"][0]["controller"].items()
            ),
            "| trial-relative | SAFE",
            "| held",
            ", ".join(guest["held"]),
        )

    if not args.json:
        print(result["action"])
    if result["disposition"] == "INSUFFICIENT":
        return 2
    return int(args.require_fit and result["disposition"] == "REJECT")


if __name__ == "__main__":
    sys.exit(main())
