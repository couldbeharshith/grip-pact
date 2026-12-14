"""Separate synchronization, grant and compensation time on audited guest records."""

import argparse
import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "testbed"))
from engine import UI, check, validate


def intervals(record):
    validate(record)
    times = defaultdict(list)
    for j in range(len(record["request"]["plan"]["jobs"])):
        events = {
            r["event"]: r for r in record["rows"] if r.get("j") == j and "event" in r
        }
        intent = events.get("intent_synced")
        if intent:
            times["intent"].append(intent["stamp_ns"] - intent["decision_ns"])
        if "dispatch_once" in events:
            times["grant"].append(
                events["dispatch_once"]["stamp_ns"] - intent["stamp_ns"]
            )
        if "compensated" in events:
            recovery = events[record["report"]["reasons"][j]]
            times["feedback"].append(
                events["compensated"]["decision_ns"] - recovery["stamp_ns"]
            )

    return times


def show(name, records):
    times = defaultdict(list)
    for record in records:
        for key, values in intervals(record).items():
            times[key].extend(values)
    check(all(v >= 0 for values in times.values() for v in values), "Negative interval")
    print(name)
    for key, values in times.items():
        print(
            f"  {key:9} {len(values):3} pairs  median {median(values) / 1e6:8.3f} ms  max {max(values) / 1e6:8.3f} ms"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=Path, default=UI / "records")
    args = parser.parse_args()
    batches = json.loads(gzip.decompress((UI / "scale.json.gz").read_bytes()))
    for peak, label in [(1, "Shared benchmark"), (6, "Disjoint benchmark")]:
        show(label, [r for r in batches if r["report"]["peak"] == peak])
    for scene in ("bridge", "swarm"):
        for fault in ("clean", "sync_stall", "driver_stall", "slow", "kill"):
            name = f"{scene}-{fault}"
            show(name, [json.loads((args.records / (name + ".json")).read_bytes())])


if __name__ == "__main__":
    main()
