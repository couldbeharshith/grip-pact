"""Nearest-rank p95 and raw maximum. All durations in guest milliseconds."""

import json
from math import ceil
from statistics import median

from audit import verify


def summarize(data):
    runs = [verify(json.loads(line)) for line in data.splitlines()]
    if len(runs) != 10 or any(
        (r["scenario"], r["fault"]) != ("wafer", "stall") for r in runs
    ):
        raise ValueError("wrong timing batch")

    def stats(seq):
        a = sorted(v / 1e6 for v in seq)
        return {"median": median(a), "p95": a[ceil(0.95 * len(a)) - 1], "max": max(a)}

    return {
        "n": len(runs),
        "silence": stats(r["events"][-2]["ns"] - r["events"][-3]["ns"] for r in runs),
        "pulse_gap": stats(r["max_gap_ns"] for r in runs),
    }
