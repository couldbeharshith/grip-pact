"""Paired QNX fleet trials. Reverse order in alternate pairs to reduce drift."""

import gzip
import hashlib
import json
import sys
from pathlib import Path
from statistics import median

from check import UI, check, validate
from engine import Guest, request

HERE = Path(__file__).resolve().parent
RAW = HERE / "isolation.json.gz"
SUMMARY = HERE / "isolation.json"
ORDER = ["sync_stall", "worker_stall", "worker_stall", "sync_stall"] * 5


def summarize(runs):
    groups = {fault: [] for fault in set(ORDER)}
    binary = json.loads((UI / "records/exploration.json").read_bytes())["binary"]
    check(len({run["trial"] for run in runs}) == len(ORDER), "Missing or reused trials")

    for fault, run in zip(ORDER, runs, strict=True):
        validate(run)
        check(
            run["binary"] == binary and run["request"] == request("swarm", fault),
            "Different plan or executable",
        )
        rows = run["rows"]
        plant = next(r for r in rows if r.get("plant") == 0)
        check(
            plant["injection"] and not plant["applications"], "Failed stall injection"
        )
        times = next(r["pulse_ns"] for r in rows if "complete" in r)
        events = {r["event"]: r for r in rows if r.get("j") == 0 and "event" in r}
        rejection = events[run["report"]["reasons"][0]]
        check(
            "dispatch_once" not in events
            and run["report"]["final"][:3] == ["safe", "denied", "done"],
            "Unexpected interlock scope",
        )

        groups[fault].append(
            {
                "gap_ms": max(b - a for a, b in zip(times, times[1:])) / 1e6,
                "stall_ms": (plant["stall_end_ns"] - plant["stall_begin_ns"]) / 1e6,
                "feedback_ms": (
                    events["compensated"]["decision_ns"] - rejection["stamp_ns"]
                )
                / 1e6,
                "south_done": run["report"]["final"][3] == "done",
                "callbacks_during_stall": sum(
                    plant["stall_begin_ns"] <= t < plant["stall_end_ns"] for t in times
                ),
            }
        )

    result = {"binary": binary}
    for fault in sorted(groups):
        samples = groups[fault]
        result[fault] = {
            "n": len(samples),
            "south_completed": sum(s["south_done"] for s in samples),
            "max_gap_ms": max(s["gap_ms"] for s in samples),
            "median": {
                k: median(s[k] for s in samples)
                for k in samples[0]
                if k != "south_done"
            },
        }

    return result


def main():
    if len(sys.argv) > 1:
        guest = Guest(sys.argv[1])
        runs = []
        for fault in ORDER:
            runs.append(guest.run(request("swarm", fault)))
            print(len(runs), fault, runs[-1]["report"]["final"], flush=True)
        data = gzip.compress(json.dumps(runs, separators=(",", ":")).encode(), mtime=0)
    else:
        data = RAW.read_bytes()
        runs = json.loads(gzip.decompress(data))

    result = summarize(runs)
    result["sha256"] = hashlib.sha256(data).hexdigest()
    if len(sys.argv) > 1:
        RAW.write_bytes(data)
        SUMMARY.write_text(json.dumps(result, indent=2) + "\n", newline="\n")
    else:
        check(result == json.loads(SUMMARY.read_bytes()), "Isolation results changed")

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
