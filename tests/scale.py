"""Paired maximum-size workload. QNX time excludes SSH, launch and browser replay."""

import gzip
import hashlib
import json
import statistics
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "testbed"))
from engine import UI, Guest, check, request, validate


def workload(serial):
    req = deepcopy(request("bridge"))
    plan = req["plan"]
    plan["resources"] = [f"Interface {i + 1}" for i in range(12)]
    base = plan["jobs"][0]
    base["monitor"] = 120
    base["peers"].append({**base["peers"][2], "name": "Motion permit"})
    plan["jobs"] = [
        {**base, "name": f"Module {i + 1}", "mask": 3 if serial else 3 << (2 * i)}
        for i in range(6)
    ]
    return req


def measure(records):
    samples = {True: [], False: []}
    gaps = []
    check(len(records) == 20, "Pair count")

    for i, record in enumerate(records):
        serial = i % 4 in (0, 3)
        validate(record)
        check(record["request"] == workload(serial), "Workload changed")
        report = record["report"]
        check(
            report["actors"] == 36 and report["final"] == ["done"] * 6,
            "Incomplete batch",
        )
        check(report["peak"] == (1 if serial else 6), "Unexpected concurrency")
        first = next(r["us"] for r in record["rows"] if r.get("event") == "queued")
        samples[serial].append((report["elapsed"] - first) / 1000)
        gaps.append(
            next(r["max_gap_us"] for r in record["rows"] if "complete" in r) / 1000
        )

    check(
        len({r["binary"] for r in records}) == 1
        and len({r["trial"] for r in records}) == 20,
        "Trial identity",
    )

    medians = [statistics.median(x) for x in samples.values()]
    return {
        "shared_ms": samples[True],
        "disjoint_ms": samples[False],
        "median_ratio": medians[0] / medians[1],
        "max_pulse_gap_ms": max(gaps),
        "binary": records[0]["binary"],
    }


def run():
    path = UI / "scale.json.gz"
    summary = UI / "scale.json"
    if len(sys.argv) > 1:
        guest = Guest(sys.argv[1])
        records = []

        for i in range(20):
            record = guest.run(workload(i % 4 in (0, 3)))
            records.append(record)
            print(
                i + 1, record["report"]["final"], record["report"]["peak"], flush=True
            )

        result = measure(records)
        data = gzip.compress(
            json.dumps(records, separators=(",", ":")).encode(), mtime=0
        )
        path.write_bytes(data)
        result["sha256"] = hashlib.sha256(data).hexdigest()
        summary.write_text(json.dumps(result, indent=2) + "\n", newline="\n")
    else:
        data = path.read_bytes()
        result = measure(json.loads(gzip.decompress(data)))
        result["sha256"] = hashlib.sha256(data).hexdigest()
        check(result == json.loads(summary.read_bytes()), "Timing summary mismatch")

    check(
        result["binary"]
        == json.loads((UI / "records" / "exploration.json").read_bytes())["binary"],
        "Benchmark executable changed",
    )

    print(result)
    print([statistics.median(result[k]) for k in ("shared_ms", "disjoint_ms")])


if __name__ == "__main__":
    run()
