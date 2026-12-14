"""Run the fault matrix on VMware or recheck all published records offline."""

import hashlib
import json
import sys
from copy import deepcopy
from datetime import UTC
from pathlib import Path

from engine import (
    FAULTS,
    PLANS,
    UI,
    Guest,
    audit,
    check,
    compile_plan,
    request,
    validate,
)
from experiments import experiment, restart_prefixes

REASONS = dict(
    zip(
        FAULTS,
        [
            None,
            "vote_no",
            "stale",
            "replay",
            "silence",
            "silence",
            "invariant",
            "vote_no",
            "stale",
            "unknown_outcome",
            "wrong_fence",
            "bad_effect",
            "actuator_timeout",
            "stale",
            "actuator_timeout",
        ],
    )
)

RECORDS = UI / "records"


def require_rejection(fn):
    try:
        fn()
    except (ValueError, TypeError, KeyError):
        return
    raise ValueError("Invalid evidence accepted")


def test_matrix(guest, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for scene in PLANS:
        for fault in FAULTS:
            req = request(scene, fault)
            path = folder / f"{scene}-{fault}.json"
            record = guest.run(req) if guest else json.loads(path.read_bytes())
            validate(record)
            check(record["request"] == req, "Preset changed")
            report = record["report"]
            result = report["final"][0]
            print(path.stem, report["final"], report["reasons"], flush=True)
            check(
                result == {"clean": "done", "jam": "locked"}.get(fault, "safe"),
                "Unexpected outcome",
            )

            check(
                report["reasons"][0]
                in (
                    ["margin", "stale", "capacity"]
                    if fault == "late"
                    else [REASONS[fault]]
                ),
                "Unexpected fault",
            )

            rows = record["rows"]
            pid = next(
                r["actor"]
                for r in rows
                if r.get("j") == 0 and r.get("peer") == 0 and "actor" in r
            )

            for r in rows:
                if "exit" in r:
                    check(
                        r["code"]
                        == (
                            {"freeze": -9, "lost": 33}.get(fault, 0)
                            if r["exit"] == pid
                            else 0
                        ),
                        f"Unexpected actor exit {r}",
                    )

            if fault in ("sync_stall", "driver_stall", "slow"):
                plant = next(r for r in rows if r.get("plant") == 0)
                check(
                    plant["applications"] == int(fault == "slow")
                    and ("0" in report["certificates"]) == (fault != "sync_stall"),
                    "Persistence, scheduling and reply stalls must be distinguishable",
                )

            if scene == "swarm":
                check(report["peak"] >= 2, "No disjoint overlap")
                if fault == "clean":
                    check(report["final"] == ["done"] * 4, "Starved")
                elif fault == "sync_stall":
                    # The broker itself is blocked beyond the other active lease.
                    check(
                        report["final"][1:] == ["denied", "done", "safe"]
                        and report["reasons"][3]
                        in ("stale", "silence", "actuator_timeout", "margin"),
                        "Expected a shared persistence stall",
                    )
                elif fault != "kill":
                    check(
                        report["final"][1:] == ["denied", "done", "done"],
                        "Interlock scope",
                    )

            if fault == "clean":
                for event in (
                    "sample",
                    "intent_synced",
                    "dispatch_once",
                    "effect_confirmed",
                    "released_all",
                ):
                    bad = deepcopy(rows)
                    bad.pop(
                        next(i for i, r in enumerate(rows) if r.get("event") == event)
                    )
                    require_rejection(lambda req=req, bad=bad: audit(req, bad))

                bad = deepcopy(rows)
                next(r for r in bad if "plant" in r)["applications"] = 2
                require_rejection(lambda req=req, bad=bad: audit(req, bad))
                for name, field in (
                    ("sample", "stamp_ns"),
                    ("await_effect", "ack_ns"),
                    ("released_all", "checked_ns"),
                ):
                    bad = deepcopy(rows)
                    next(r for r in bad if r.get("event") == name)[field] = 0
                    require_rejection(lambda req=req, bad=bad: audit(req, bad))

                if guest:
                    witness = report["certificates"]["0"]["witnesses"][0]
                    mutated = deepcopy(req)
                    for p, value in zip(
                        mutated["plan"]["jobs"][0]["peers"], witness["after"]
                    ):
                        p["after"] = value
                    failure = guest.run(mutated)["report"]
                    check(
                        failure["final"][0] == "safe"
                        and failure["reasons"][0] in ("bad_effect", "capacity"),
                        "Witness missed",
                    )

            if guest:
                path.write_text(
                    json.dumps(record, separators=(",", ":"), ensure_ascii=False)
                    + "\n",
                    encoding="utf-8",
                    newline="\n",
                )


def boundaries(guest, folder):
    for scene, fault, final in (
        ("bridge", "kill_armed", ["safe"]),
        ("bridge", "kill_before_write", ["safe"]),
        ("bridge", "kill_recovery", ["locked"]),
        ("swarm", "kill_pending", ["safe", "denied", "denied", "safe"]),
        ("swarm", "kill_worker_armed", ["safe", "denied", "denied", "safe"]),
        ("swarm", "kill_worker_recover", ["locked", "denied", "denied", "safe"]),
        ("swarm", "worker_clean", ["done"] * 4),
        ("swarm", "worker_stall", ["safe", "denied", "done", "done"]),
    ):
        req = request(scene, fault)
        path = folder / f"{scene}-{fault}.json"
        run = guest.run(req) if guest else json.loads(path.read_bytes())
        validate(run)
        check(
            run["request"] == req and run["report"]["final"] == final,
            "Boundary outcome",
        )

        if scene == "swarm" and fault.startswith("kill_"):
            check(
                "0" not in run["report"]["certificates"]
                and len([r for r in run["rows"] if "server" in r]) == 2,
                "Pending grant escaped",
            )

            if fault == "kill_pending":
                check(
                    any(
                        r.get("event") == "intent_synced" and r["j"] == 3
                        for r in run["rows"]
                    ),
                    "Missing disjoint sync",
                )

        if scene == "bridge":
            check(
                not run["report"]["certificates"]
                and len([r for r in run["rows"] if "server" in r]) == 2,
                "Crash boundary",
            )

        if guest:
            path.write_text(
                json.dumps(run, ensure_ascii=False, separators=(",", ":")) + "\n",
                encoding="utf-8",
                newline="\n",
            )

        print(path.stem, final)


def edge_cases(guest):
    req = deepcopy(request("bridge"))
    req["plan"]["jobs"][0]["capacity"] = 113
    run = guest.run(req)
    check(
        run["report"]["reasons"] == ["capacity"] and not run["report"]["certificates"],
        "Aggregate bypass",
    )
    trial = f"cd {guest.folder}/{run['trial']} && "
    wire = compile_plan(req)
    guest.remote(trial + "../arena", wire, 74)
    cold = guest.remote(trial + "../arena --recover", wire)
    check(b'"state":"safe"' in cold and b'"applications":0' in cold, "Cold replay")
    guest.remote(trial + "../arena --recover", compile_plan(request("bridge")), 75)
    guest.remote(trial + "printf x >> ledger && ../arena --recover", wire, 75)
    guest.remote(trial + "../arena", wire + b"9", 64)
    guest.remote(trial + "../arena", b"-1", 64)
    req = deepcopy(request("wafer"))
    req["plan"]["jobs"][0]["peers"][0]["loss"] = 1000
    result = guest.run(req)["report"]
    check(
        result["reasons"] == ["margin"] and not result["certificates"], "Decay ignored"
    )

    for scene in PLANS:
        req = request(
            scene,
            "drift",
            len(PLANS[scene]["jobs"]) - 1,
            len(PLANS[scene]["jobs"][-1]["peers"]) - 1,
        )

        check(
            guest.run(req)["report"]["reasons"][-1] == "invariant", "Target selection"
        )
    print(
        "Ledger reuse, recovery, corruption, changed plan, malformed input, aggregate, decay and late participant checks passed."
    )


def manifest():
    here = Path(__file__).resolve().parent
    files = [
        *here.glob("*.c"),
        *here.glob("*.h"),
        *here.glob("*.py"),
        here / "Makefile",
        UI / "plans.json",
        *RECORDS.glob("*.json"),
    ]

    return "".join(
        hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        + "  "
        + p.relative_to(here.parent).as_posix()
        + "\n"
        for p in sorted(files, key=lambda path: path.as_posix().casefold())
    )


if __name__ == "__main__":
    from datetime import datetime

    guest = Guest(sys.argv[1]) if len(sys.argv) > 1 else None
    publish = sys.argv[2:] == ["--publish"]
    folder = (
        RECORDS
        if not guest or publish
        else UI.parents[1]
        / "captures"
        / datetime.now(UTC).strftime("arena-%Y%m%dT%H%M%SZ")
    )

    test_matrix(guest, folder)
    boundaries(guest, folder)
    experiment(guest, folder)
    path = UI / "sources.sha256"

    if guest:
        edge_cases(guest)
        restart_prefixes(guest)
        if publish:
            path.write_text(manifest(), newline="\n")
        print(folder)
    else:
        check(path.read_text() == manifest(), "Source or trace changed")

    print(
        f"{len(PLANS) * len(FAULTS)} matrix trials and 8 boundary trials verified, {len(PLANS) * 9} altered event streams rejected."
    )
