"""Read-only reconciliation of a transaction trace and an endpoint event CSV."""

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from check import describe, strict_json
from engine import UI, check

HERE = Path(__file__).resolve().parent
FIELDS = "sequence,endpoint,job,token,event,at_ns,mask".split(",")


def reconcile(run, raw, clock=None):
    offset = error = 0
    if clock is not None:
        check(
            type(clock) is dict
            and set(clock) == {"offset_ns", "uncertainty_ns", "trial"}
            and clock["trial"] == run["trial"],
            "Clock mapping needs a matching trial",
        )

        offset, error = clock["offset_ns"], clock["uncertainty_ns"]
        check(
            type(offset) is int and type(error) is int and error >= 0,
            "Invalid clock bounds",
        )

    report = describe(run)
    rows = run["rows"]
    plants = {r["plant"]: r for r in rows if "plant" in r}
    tokens = {r["j"]: r["tx"] for r in rows if r.get("event") == "queued"}
    jobs = run["request"]["plan"]["jobs"]
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    check(reader.fieldnames == FIELDS, "Unexpected controller CSV schema")
    records = list(reader)
    check(records and records[-1]["event"] == "end", "Incomplete controller history")

    if len(records) == 1:
        # Legacy exports have no trial token in the end row.
        check(
            run["trial"]
            == strict_json((UI / "records/bridge-jam.json").read_bytes())["trial"]
            and raw.replace(b"\r\n", b"\n")
            == (HERE / "history/bridge-jam.csv").read_bytes().replace(b"\r\n", b"\n"),
            "Unbound empty history",
        )

    previous = 0
    actual = [{} for _ in jobs]
    for index, r in enumerate(records, 1):
        check(set(r) == set(FIELDS) and all(r.values()), "Malformed history row")
        job = int(r["job"])
        at = int(r["at_ns"]) + offset
        event = r["event"]

        check(
            int(r["sequence"]) == index
            and at > 0
            and at >= previous
            and job in plants
            and int(r["endpoint"]) == plants[job]["endpoint"],
            "Controller sequence, clock or identity mismatch",
        )

        previous = at
        if event == "end":
            check(
                index == len(records)
                and job == 0
                and r["mask"] == r["token"] == "0"
                and at - error >= max(e["log_ns"] for e in rows if "event" in e),
                "Controller history ended early",
            )

            continue
        check(
            r["token"] == tokens[job] and int(r["mask"]) == jobs[job]["mask"],
            "Controller fence or resource mismatch",
        )
        check(
            event in ("applied", "secured", "expired", "revoked")
            and event not in actual[job],
            "Unexpected or repeated operation",
        )

        actual[job][event] = at
    for j, p in plants.items():
        expected = {}
        if p["applications"]:
            expected["applied"] = p["applied_ns"]
        if p["secured"]:
            expected["secured"] = p["secured_ns"]
        if p["rejection"]:
            expected[{2: "expired", 3: "revoked"}[p["rejection"]]] = p["rejected_ns"]
        check(
            expected.keys() == actual[j].keys()
            and all(abs(actual[j][k] - v) <= error for k, v in expected.items()),
            f"Controller and harness disagree for job {j}",
        )

        if "applied" in expected and error:
            grant = next(
                r for r in rows if r.get("event") == "dispatch_once" and r["j"] == j
            )
            expiry = grant["stamp_ns"] + jobs[j]["budget"] * 1_000_000
            at = actual[j]["applied"]
            check(
                at - error >= p["received_ns"] and at + error < expiry,
                "Application interval overlaps grant boundary",
            )
            if "secured" in actual[j]:
                check(
                    at + error < actual[j]["secured"] - error,
                    "Ambiguous recovery order",
                )

        report["jobs"][j]["controller"] = actual[j]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path, nargs="?")
    parser.add_argument("history", type=Path, nargs="?")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    check(bool(args.trace) == bool(args.history), "Supply both trace and history")

    cases = (
        [(args.trace, args.history)]
        if args.trace
        else [
            (UI / "records" / (name + ".json"), HERE / "history" / (name + ".csv"))
            for name in (
                "bridge-driver_stall",
                "bridge-slow",
                "bridge-kill",
                "bridge-jam",
                "swarm-kill_pending",
            )
        ]
    )

    results = {}
    for trace, history in cases:
        report = reconcile(strict_json(trace.read_bytes()), history.read_bytes())
        results[trace.stem] = report

        if not args.json:
            print(trace.stem, "| held", ", ".join(report["held"]) or "none")
            for job in report["jobs"]:
                print(
                    " ",
                    job["name"],
                    "|",
                    job["reason"] or job["final"],
                    "| endpoint",
                    ", ".join(job["controller"]) or "no recorded operation",
                )

            if report["held"]:
                print("  Keep interlocked. No automatic retry or rearm.")
    if args.json:
        print(json.dumps(results, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, IndexError, OSError, csv.Error) as exc:
        print(f"UNRESOLVED — keep interlocked. {exc}", file=sys.stderr)
        sys.exit(2)
