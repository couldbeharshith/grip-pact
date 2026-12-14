"""Independent, offline acceptance oracle for the bundled QNX fault campaign."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILES = json.loads((ROOT / "console/profiles.json").read_text())
REASONS = {
    "clean": "accept",
    "stale": "stale",
    "replay": "order",
    "foreign": "identity",
    "slip": "witness",
    "hazard": "invariant",
    "stall": "silence",
    "lost": "silence",
    "crash": "silence",
    "post": "postcondition",
    "jam": "witness",
    "decay": "witness",
    "write": "io",
}

MS = 1_000_000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(run):
    require(isinstance(run, dict), "trace must be an object")
    profile = PROFILES[run["scenario"]]
    fault = run["fault"]
    require(fault in REASONS and isinstance(run["tx"], str), "unknown path")

    if "pulse_count" in run:
        require(
            run["fifo_priority"] == 15
            and run["pulse_count"] > 0
            and run["max_gap_ns"] > 0,
            "watchdog telemetry",
        )

    q = profile["n"]
    require(run["quorum"] == q and int(run["tx"]) > 0, "contract identity")
    require(
        [run[k] for k in ("fresh_ms", "watch_ms", "limit_ms", "recovery_ms")]
        == [320, 240, 1800, 300],
        "timing profile",
    )

    events = run["events"]
    stop = {"lost": q + 3, "clean": q + 3, "post": q + 3, "write": q + 2}.get(fault, 4)
    require(isinstance(events, list), "expected event list")
    require(len(events) == stop + 1 + (fault != "clean"), "incomplete trace")
    previous = 0
    captured = -1

    for i, e in enumerate(events):
        require(isinstance(e, dict), "expected event object")
        t = e["ns"]
        require(type(t) is int and t >= previous, "clock regression")
        state, owner, reason, action = "prepare", "source", "start", ""

        if i == 0:
            require(t == 0 and "input" not in e, "initial event")
        elif i > stop:
            jam = fault == "jam"
            require(
                (t - previous >= 300 * MS) == jam and "input" not in e, "recovery bound"
            )
            state, owner, reason = (
                ("locked" if jam else "safe"),
                "interlock",
                ("escalated" if jam else "compensated"),
            )
        else:
            require(t < 1800 * MS, "deadline")
            reason = "accept"

            if fault in ("crash", "lost", "stall") and i == stop:
                require(
                    t - previous >= 240 * MS and "input" not in e, "missing watchdog"
                )
                reason = "silence"
            else:
                require(
                    t - previous < 240 * MS and (i == 1 or t - captured < 320 * MS),
                    "expired lease",
                )
                f = e["input"]
                require(
                    f["phase"]
                    == (0 if i == 1 else 1 if i == 2 else 2 if i <= q + 2 else 3),
                    "phase",
                )

                age = f["age_ns"]
                require(
                    type(age) is int
                    and type(f["seq"]) is int
                    and isinstance(f["tx"], str),
                    "input types",
                )

                values = f["values"]
                require(
                    isinstance(values, list)
                    and len(values) == 4
                    and all(type(v) is int for v in values),
                    "channels",
                )

                a, b, c, d = [
                    lo <= v <= hi for v, (lo, hi) in zip(values, profile["ranges"])
                ]
                if run["scenario"] == "wafer" and i >= 2:
                    c = c and (values[2] - 65) * 4 * MS >= age + 2 * MS

                if f["tx"] != run["tx"]:
                    reason = "identity"
                elif f["seq"] != i:
                    reason = "order"
                elif (
                    age < 0
                    or age >= 320 * MS
                    or t - age <= captured
                    or (i == q + 3 and t - age <= previous)
                ):
                    reason = "stale"
                elif not b:
                    reason = "invariant"
                elif i <= q + 2 and not a:
                    reason = "precondition"
                elif i >= 2 and not c:
                    reason = "witness"
                elif i == q + 3 and not d:
                    reason = "postcondition"
                elif i == q + 2 and fault == "write":
                    reason = "io"

                captured = t - age
            require(
                reason == (REASONS[fault] if i == stop else "accept"),
                f"unexpected input at {i}",
            )

            if reason != "accept":
                state, owner, action = "recover", "interlock", "compensate"
            elif i == 1:
                state, action = "verify", "reserve"
            elif i < q + 2:
                state, owner, action = "shared", "both", ("engage" if i == 2 else "")
            elif i == q + 2:
                state, owner, action = "confirm", "pending", "transfer"
            else:
                state, owner = "committed", "destination"

        accepted = min(i, stop - (fault not in ("clean", "write")))
        votes = min(q, max(0, accepted - 2))
        require(
            (e["state"], e["owner"], e["reason"], e["action"], e["votes"])
            == (state, owner, reason, action, votes)
            and e["attempted"] is (votes == q),
            f"decision mismatch at event {i}",
        )

        mask = {"wafer": 1, "lift": 6, "aisle": 24, "sample": 96}[run["scenario"]]
        require(
            e["requested"] == (mask if owner == "interlock" else 0)
            and e["observed"] == (mask if state == "safe" else 0),
            "feedback lines",
        )

        previous = t
    return run


if __name__ == "__main__":
    for name in sys.argv[1:]:
        result = verify(json.loads(Path(name).read_text()))
        print(name, result["events"][-1]["state"])
