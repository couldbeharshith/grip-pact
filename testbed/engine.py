"""Local contract compiler, QNX transport, and independent trace checks."""

import hashlib
import json
import re
import secrets
import subprocess
import sys
from pathlib import Path
from threading import Timer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
from transport import ssh

UI = ROOT / "console" / "arena"
PLANS = json.loads((UI / "plans.json").read_bytes())
FAULTS = [
    "clean",
    "veto",
    "stale",
    "replay",
    "freeze",
    "lost",
    "drift",
    "jam",
    "late",
    "kill",
    "fence",
    "effect",
    "slow",
    "sync_stall",
    "driver_stall",
]

EXTRA = [
    "kill_armed",
    "kill_recovery",
    "worker_stall",
    "worker_clean",
    "kill_before_write",
    "kill_pending",
    "kill_worker_armed",
    "kill_worker_recover",
]

WORKERS = {
    "worker_clean",
    "worker_stall",
    "kill_pending",
    "kill_worker_armed",
    "kill_worker_recover",
}

CRASH = {
    "kill_pending": "kill_pending",
    "kill_worker_armed": "kill_before_dispatch",
    "kill_worker_recover": "kill_in_recovery",
    "kill": "kill_before_proof",
    "kill_before_write": "kill_before_write",
    "kill_armed": "kill_before_dispatch",
    "kill_recovery": "kill_in_recovery",
}

FIELDS = {
    "rounds": (1, 5),
    "lease": (80, 500),
    "monitor": (80, 1200),
    "budget": (5, 100),
    "capacity": (0, 500000),
    "recovery": (80, 500),
}

RULES = {
    "before": (0, 100000),
    "after": (0, 100000),
    "minimum": (1, 100000),
    "maximum": (1, 100000),
    "post": (1, 100000),
    "loss": (0, 10000),
    "weight": (0, 1),
    "error": (0, 100000),
}


def check(condition, why):
    if not condition:
        raise ValueError(why)


def number(n, lo, hi):
    check(type(n) is int and lo <= n <= hi, f"Expected integer {lo}..{hi}")
    return n


def label(s):
    check(
        isinstance(s, str) and re.fullmatch(r"[\w .%+°·/()-]{1,36}", s), "Invalid label"
    )


def request(scene, fault="clean", target=0, victim=0):
    return {
        "scene": scene,
        "fault": fault,
        "target": target,
        "victim": victim,
        "plan": PLANS[scene],
    }


def compile_plan(req):
    check(
        set(req) == {"plan", "scene", "fault", "target", "victim"}
        and req["scene"] in PLANS,
        "Unknown scene",
    )

    plan = req["plan"]
    check(set(plan) == {"jobs", "resources"}, "Plan shape")
    jobs = plan["jobs"]
    resources = plan["resources"]

    check(
        type(resources) is list
        and 1 <= len(resources) <= 16
        and len(set(resources)) == len(resources),
        "Resources",
    )

    for resource in resources:
        label(resource)
    check(type(jobs) is list and 1 <= len(jobs) <= 6, "Job count")
    target = number(req["target"], 0, len(jobs) - 1)
    data = [len(jobs), (FAULTS + EXTRA).index(req["fault"]), target]

    for j in jobs:
        check(set(j) == set(FIELDS) | {"name", "mask", "peers"}, "Job fields")
        label(j["name"])
        peers = j["peers"]
        check(type(peers) is list and 2 <= len(peers) <= 5, "Peer count")
        data.extend([number(j["mask"], 1, (1 << len(resources)) - 1), len(peers)])
        data.extend(number(j[k], *v) for k, v in FIELDS.items())

        for p in peers:
            check(set(p) == set(RULES) | {"name", "unit"}, "Participant fields")
            label(p["name"])
            label(p["unit"])
            data.extend(number(p[k], *v) for k, v in RULES.items())
            check(
                max(p["minimum"], p["post"]) <= p["maximum"], "Minimum exceeds maximum"
            )

        units = {p["unit"] for p in peers if p["weight"]}
        check(len(units) <= 1, "Combined capacity requires identical units")
        check(not j["capacity"] or units, "Capacity requires a contributor")
        check(all(unit.strip() for unit in units), "Missing capacity unit")

    data.append(number(req["victim"], 0, len(jobs[target]["peers"]) - 1))
    return (" ".join(map(str, data)) + "\n").encode("ascii")


def digest(obj):
    return hashlib.sha256(
        json.dumps(
            obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def floor_value(value, rate, ns):
    return max(0, value - (rate * ns + 999_999_999) // 1_000_000_000)


def certify(job, samples, stamp, *, pre=True, search=True):
    # Mirror the dispatch decision using exact sample times, independent of displayed microseconds.
    floors = []
    horizons = []

    for i, p in enumerate(job["peers"]):
        age = stamp - samples[i]["stamp_ns"]
        check(0 <= age < job["lease"] * 10**6, "Expired at dispatch")
        horizon = age + (job["budget"] * 10**6 if pre else 0)
        bound = floor_value(samples[i]["value"] - p["error"], p["loss"], horizon)
        check(
            bound >= p["minimum" if pre else "post"]
            and samples[i]["value"] <= p["maximum"],
            "Unsafe grant",
        )

        floors.append(bound)
        horizons.append(horizon)
    capacity = sum(p["weight"] * v for p, v in zip(job["peers"], floors))
    check(capacity >= job["capacity"], "Insufficient load bearing capacity")
    if not search:
        return None
    # Search a single underestimated decay parameter. Hold other peers at their
    # projected floors. Only return witnesses that breach the confirmation guard.
    witnesses = []

    for i, p in enumerate(job["peers"]):
        if not p["loss"]:
            continue

        def breach(rate, i=i, p=p):
            value = floor_value(samples[i]["value"] - p["error"], rate, horizons[i])
            return (
                value < min(p["post"], p["minimum"])
                or capacity + (value - floors[i]) * p["weight"] < job["capacity"]
            )

        lo, hi = p["loss"], 10000
        if not breach(hi):
            continue
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if breach(mid):
                hi = mid
            else:
                lo = mid

        values = floors.copy()
        values[i] = floor_value(samples[i]["value"] - p["error"], hi, horizons[i])
        witnesses.append({"peer": i, "rate": hi, "after": values})
    return {
        "floors": floors,
        "horizon_ns": horizons,
        "capacity": capacity,
        "witnesses": witnesses,
    }


def check_restart(req, rows, servers, ids):
    # The supervisor waits for the death before forking the replacement.
    sequence = [r for r in rows if "server" in r or "killed" in r or "event" in r]
    markers = [i for i, r in enumerate(sequence) if r.get("event") in CRASH.values()]
    restores = [r["j"] for r in sequence if r.get("event") == "restore"]
    check(sequence[0] == servers[0], "Missing initial broker")

    if len(servers) == 1:
        check(
            not markers and not restores and not any("killed" in r for r in rows),
            "Spurious restart",
        )
        return

    check(
        req["fault"] in CRASH
        and len(markers) == 1
        and restores == list(ids)
        and sum("killed" in r for r in rows) == 1,
        "Incomplete crash sequence",
    )

    i = markers[0]
    check(
        sequence[i].get("event") == CRASH[req["fault"]]
        and sequence[i]["j"] == req["target"]
        and sequence[i + 1 : i + 3] == [{"killed": servers[0]["server"]}, servers[1]]
        and sequence[i]["log_ns"] // 1000 <= servers[1]["us"],
        "Broker death order",
    )

    i += 3
    for j in ids:
        check(i < len(sequence), "Missing restore")
        row = sequence[i]

        check(
            row.get("event") == "restore"
            and row["j"] == j
            and row["us"] >= servers[1]["us"],
            "Missing ordered restore",
        )

        i += 1
        phase = row["state"]
        if phase in ("safe", "locked", "done", "denied"):
            continue
        reason = {"wait": "restart_cancel", "recover": "recovery_interrupted"}.get(
            phase, "unknown_outcome"
        )

        check(
            i < len(sequence)
            and sequence[i].get("event") == reason
            and sequence[i]["j"] == j,
            "Missing restart disposition",
        )

        i += 1


def pulse_history(rows):
    starts = [i for i, r in enumerate(rows) if "server" in r]
    arms = [i for i, r in enumerate(rows) if "timer" in r]
    ends = [i for i, r in enumerate(rows) if "stopped" in r or "complete" in r]
    check(len(arms) == len(starts) == len(ends), "Missing timer history")
    full = []

    for n, (start, arm, end) in enumerate(zip(starts, arms, ends)):
        pid = rows[start]["server"]
        check(
            start < arm < end
            and rows[arm]["timer"] == pid
            and (n == 0 or ends[n - 1] < start),
            "Timer order",
        )

        if n < len(starts) - 1:
            check(
                rows[end].get("stopped") == pid and rows[end + 1].get("killed") == pid,
                "Missing dying broker history",
            )
        else:
            check("complete" in rows[end], "Missing final timer history")

        times = rows[end]["pulse_ns"]
        check(
            times
            and all(type(t) is int for t in times)
            and times[0] == rows[arm]["armed_ns"]
            and times[0] // 1000 >= rows[start]["us"],
            "Timer setup mismatch",
        )

        for row in rows[start + 1 : arm]:
            if "event" in row:
                check(
                    row["log_ns"] <= times[0]
                    and row["event"]
                    in (
                        "queued",
                        "reserved_all",
                        "restore",
                        "restart_cancel",
                        "unknown_outcome",
                        "recovery_interrupted",
                        "interlocked",
                    ),
                    "Request before timer setup",
                )

        for row in rows[arm + 1 : end]:
            if "event" in row:
                check(row["log_ns"] >= times[0], "Event before timer")
        if n < len(starts) - 1:
            check(times[-1] <= rows[end - 1]["log_ns"], "Callback after crash")
        full.extend(times if not n else times[1:])

    check(all(b >= a for a, b in zip(full, full[1:])), "Reversed callback")
    return full


def check_pulses(summary, server, last_log):
    times = summary["pulse_ns"]
    check(
        summary["complete"] is True
        and len(times) == summary["ticks"] + 1
        and len(times) > 1
        and times[0] // 1000 >= server["us"]
        and times[-1] >= last_log
        and all(type(t) is int for t in times),
        "Pulse history",
    )

    gaps = [b - a for a, b in zip(times, times[1:])]
    check(
        min(gaps) >= 0 and max(gaps) // 1000 == summary["max_gap_us"],
        "Pulse gap disagrees with callback history",
    )


def check_application(job, plant, events, fault):
    issued = events.get("dispatch_once", {}).get("stamp_ns", 0)
    applied = plant["applied_ns"]
    check(
        type(applied) is int
        and applied >= 0
        and (applied > 0) == (plant["applications"] == 1),
        "Application timestamp",
    )

    receipt = plant["received_ns"]
    check(
        type(receipt) is int
        and receipt >= 0
        and (not receipt or (issued and events["dispatch_once"]["log_ns"] <= receipt)),
        "Noncausal grant receipt",
    )

    if issued and fault in ("slow", "driver_stall"):
        check(receipt, "Missing driver receipt")
    if applied:
        check(
            receipt and receipt <= applied < issued + job["budget"] * 10**6,
            "Application outside grant deadline",
        )

        for event in ("actuator_timeout", "compensated", "feedback_timeout"):
            if event in events:
                check(
                    applied <= events[event]["decision_ns"],
                    "Application after recovery",
                )

    secured = plant["secured_ns"]
    check(
        type(secured) is int
        and secured >= 0
        and bool(secured) == bool(plant["secured"])
        and (not secured or applied < secured),
        "Endpoint feedback order",
    )

    rejection, rejected = plant["rejection"], plant["rejected_ns"]
    check(
        type(rejected) is int
        and rejected >= 0
        and rejection in (0, 2, 3)
        and bool(rejected) == bool(rejection),
        "Rejection evidence",
    )

    if rejection:
        check(
            issued
            and rejected >= issued + job["budget"] * 10**6
            and (
                (rejection == 2 and not applied)
                or (rejection == 3 and 0 < secured <= rejected)
            ),
            "Stale endpoint command",
        )

    injection = plant["injection"]
    start, end = plant["stall_begin_ns"], plant["stall_end_ns"]
    if fault in ("kill_pending", "kill_worker_recover"):
        marker = CRASH[fault]

        check(
            injection == (FAULTS + EXTRA).index(fault)
            and "sync_pending" in events
            and marker in events
            and events["sync_pending"]["log_ns"] <= start <= events[marker]["log_ns"]
            and end == 0
            and not issued
            and "intent_synced" not in events,
            "Interrupted sync",
        )

        return
    if not injection:
        check(start == end == 0, "Unlabeled stall")
        check(
            not (issued and fault in ("slow", "driver_stall"))
            and not ("intent_synced" in events and fault == "sync_stall")
            and not ("sync_pending" in events and fault == "worker_stall"),
            "Missing delay evidence",
        )

        return
    check(
        fault in ("slow", "driver_stall", "sync_stall", "worker_stall")
        and injection == (FAULTS + EXTRA).index(fault)
        and type(start) is type(end) is int
        and 0 < start < end,
        "Fault injection mismatch",
    )

    if fault == "worker_stall":
        check(
            "sync_pending" in events
            and events["sync_pending"]["log_ns"] <= start
            and end - start >= (job["lease"] + 10) * 10**6
            and not issued
            and "intent_synced" not in events
            and "silence" in events,
            "Worker order",
        )
    elif fault == "sync_stall":
        intent = events["intent_synced"]

        check(
            intent["decision_ns"] <= start < end <= intent["stamp_ns"]
            and end - start >= (job["lease"] + 10) * 10**6
            and not issued,
            "Sync stall order",
        )
    else:
        check(
            issued
            and receipt
            and start >= receipt
            and end - start
            >= (job["budget"] + (30 if fault == "slow" else 10)) * 10**6,
            "Driver stall duration",
        )

        if "compensated" in events:
            check(end < events["compensated"]["decision_ns"], "Driver still stalled")
        if fault == "slow":
            check(
                0 < applied <= start
                and (
                    "compensated" not in events
                    or (
                        rejection == 3
                        and end
                        < secured
                        <= rejected
                        <= events["compensated"]["decision_ns"]
                    )
                ),
                "Reply delay or replay order",
            )
        else:
            check(
                not applied
                and start < issued + job["budget"] * 10**6
                and rejection == 2
                and end <= rejected
                and (not secured or rejected < secured),
                "Driver stall order",
            )


def audit(req, rows):
    compile_plan(req)
    jobs = req["plan"]["jobs"]
    ids = range(len(jobs))
    servers = [r for r in rows if "server" in r]

    check(
        len(servers) in (1, 2)
        and all(
            s["device"] == "/dev/grippact" and s["restart"] == (i > 0)
            for i, s in enumerate(servers)
        ),
        "Server sequence",
    )

    if len(servers) == 2:
        check(
            servers[0]["server"] != servers[1]["server"]
            and {"killed": servers[0]["server"]} in rows,
            "Missing broker death",
        )

    kinds = {
        "server",
        "actor",
        "event",
        "timer",
        "stopped",
        "killed",
        "complete",
        "exit",
        "plant",
    }

    check(
        all(len(kinds.intersection(r)) == 1 for r in rows), "Unknown or ambiguous row"
    )
    check_restart(req, rows, servers, ids)
    check(
        len({s["server"] for s in servers}) == len(servers)
        and all(type(s["server"]) is int and s["server"] > 0 for s in servers),
        "Invalid broker PID",
    )

    actors = {(r["j"], r["peer"]): r["actor"] for r in rows if "actor" in r}
    exits = {r["exit"]: r["code"] for r in rows if "exit" in r}
    check(
        set(actors) == {(j, i) for j in ids for i in range(len(jobs[j]["peers"]) + 1)}
        and len(set(actors.values())) == len(actors)
        and set(exits) == set(actors.values())
        and all(
            type(pid) is int and pid > 0 and pid not in {s["server"] for s in servers}
            for pid in actors.values()
        ),
        "Process census",
    )

    plant = {r["plant"]: r for r in rows if "plant" in r}
    complete = [r for r in rows if "complete" in r]
    check(len(complete) == 1 and set(plant) == set(ids), "Incomplete run")
    check(
        len(actors) == sum("actor" in r for r in rows)
        and len(exits) == sum("exit" in r for r in rows)
        and len(plant) == sum("plant" in r for r in rows),
        "Duplicate census",
    )

    check(
        rows[0] == servers[0]
        and rows[-len(jobs) :] == [plant[j] for j in ids]
        and rows[-len(jobs) - len(actors) - 1] == complete[0]
        and all("exit" in r for r in rows[-len(jobs) - len(actors) : -len(jobs)]),
        "Incomplete terminal census",
    )

    endpoints = {p["endpoint"] for p in plant.values()}
    check(
        len(endpoints) == 1
        and all(type(pid) is int and pid > 0 for pid in endpoints)
        and not endpoints.intersection(exits)
        and not endpoints.intersection(s["server"] for s in servers),
        "Independent endpoint identity",
    )

    held = set()
    grants = set()
    tokens = {}
    certs = {}
    peak = t = wal = 0
    state = [None] * len(jobs)
    samples = [{} for _ in jobs]
    latest = [{} for _ in jobs]
    rounds = [0] * len(jobs)
    guard = [0] * len(jobs)
    epoch = [0] * len(jobs)
    issued = [0] * len(jobs)
    events = [{} for _ in jobs]
    recovered = [0] * len(jobs)
    restored = set()
    last_log = event_index = 0
    reasons = [None] * len(jobs)

    for r in rows:
        if "server" in r:
            event_index = 0
        if "event" not in r:
            continue
        event_index += 1
        check(
            type(r["index"]) is int and r["index"] == event_index,
            "Missing or reordered broker event",
        )
        j = number(r["j"], 0, len(jobs) - 1)
        job = jobs[j]
        peers = job["peers"]
        event = r["event"]
        phase = r["state"]
        if event == "sync_pending":
            check(
                event not in events[j] and last_log <= r["decision_ns"] <= r["log_ns"],
                "Duplicate or noncausal staging",
            )

        events[j][event] = r
        prev = state[j]
        seen = samples[j]
        durable = event not in {
            "sample",
            "round_ok",
            "monitor_ok",
            "dispatch_once",
            *CRASH.values(),
            "sync_pending",
            "restore",
        }

        # WAL indexes appends. Worker synchronization completes later.
        appended = event == "sync_pending" or (
            durable and not (event == "intent_synced" and "sync_pending" in events[j])
        )
        check(
            r["us"] >= t and r["wal"] == wal + int(appended), "Time or ledger sequence"
        )

        check(
            all(
                0 <= r[key] < (r["us"] + 1) * 1000
                for key in ("stamp_ns", "checked_ns", "ack_ns")
            ),
            "Future timestamp",
        )

        logged = r["log_ns"]
        decision = r["decision_ns"]
        stamp = r["stamp_ns"]
        check(
            last_log <= logged
            and logged // 1000 == r["us"]
            and all(
                type(r[k]) is int and 0 <= r[k] <= logged
                for k in ("stamp_ns", "decision_ns", "checked_ns", "ack_ns", "log_ns")
            ),
            "Noncausal nanosecond timestamp",
        )

        if durable:
            check(
                last_log <= stamp <= logged and decision <= stamp, "Persistence order"
            )

        if event in (
            "sample",
            "round_ok",
            "monitor_ok",
            "intent_synced",
            "effect_confirmed",
            "released_all",
            "dispatch_once",
            "await_effect",
            "kill_before_proof",
            "compensated",
            "feedback_timeout",
        ) or (
            phase == "recover"
            and event not in ("restore", "unknown_outcome", "kill_in_recovery")
        ):
            if event in ("vote_no", "bad_effect", "invariant"):
                check(
                    seen and decision == list(seen.values())[-1]["decision_ns"],
                    "Vote decision",
                )
            else:
                check(last_log <= decision <= logged, "Decision order " + event)

        last_log = logged
        t, wal = r["us"], r["wal"]
        check(tokens.setdefault(j, r["tx"]) == r["tx"], "Fence changed")
        if event == "queued":
            check(prev is None and phase == "wait", "Duplicate admission")
        elif event == "sync_pending":
            check(
                req["fault"] in WORKERS
                and prev == phase == "prepare"
                and len(seen) == len(peers)
                and rounds[j] == job["rounds"]
                and decision == r["checked_ns"]
                and decision < epoch[j] + job["lease"] * 10**6,
                "Unexpected staging",
            )

            certify(job, seen, decision, search=False)
        elif event == "kill_pending":
            check(
                prev == phase == "prepare"
                and len(servers) == 2
                and "sync_pending" in events[j],
                "Pending sync crash",
            )
        elif event == "kill_before_write":
            check(
                prev == phase == "prepare"
                and len(servers) == 2
                and len(seen) == len(peers)
                and decision == r["checked_ns"]
                and rounds[j] == job["rounds"],
                "Pre-write death",
            )

            certify(job, seen, decision, search=False)
        elif event in ("kill_before_dispatch", "kill_in_recovery"):
            check(
                prev
                == phase
                == ("armed" if event == "kill_before_dispatch" else "recover")
                and len(servers) == 2,
                "Crash boundary",
            )
        elif event == "restore":
            restored.add(j)
            seen.clear()
            rounds[j] = 0
            if prev == "recover":
                recovered[j] = 0

            check(
                len(servers) == 2
                and phase
                == (
                    "armed"
                    if prev == "sent"
                    or (prev == "prepare" and "sync_pending" in events[j])
                    else prev
                ),
                "Restored state",
            )
        elif event == "reserved_all":
            check(prev == "wait" and phase == "prepare", "Reservation order")
            check(
                all(not job["mask"] & jobs[k]["mask"] for k in held),
                "Overlapping owners",
            )

            check(
                all(
                    state[k] != "wait" or not job["mask"] & jobs[k]["mask"]
                    for k in range(j)
                ),
                "Skipped conflicting waiter",
            )

            held.add(j)
            peak = max(
                peak,
                1
                + sum(
                    state[k]
                    in ("prepare", "armed", "sent", "confirm", "guarded", "recover")
                    for k in held
                    if k != j
                ),
            )

            rounds[j] = 1
            epoch[j] = r["stamp_ns"]
        elif event == "sample":
            i = number(r["peer"], 0, len(peers) - 1)

            check(
                phase == prev
                and phase in ("prepare", "confirm", "guarded")
                and rounds[j] == r["round"]
                and i not in seen,
                "Duplicate or out-of-phase sample",
            )

            seen[i] = latest[j][i] = r
            check(
                epoch[j] < stamp <= decision < epoch[j] + job["lease"] * 10**6
                and abs(r["us"] - r["stamp_ns"] // 1000 - r["age_us"]) <= 1
                and r["age_us"] == (logged - stamp) // 1000,
                "Noncausal sample",
            )

            check(r["votes"] == sum(1 << k for k in seen), "Vote mask")
            expected = peers[i]["before" if phase == "prepare" else "after"]
            injected = (
                j == req["target"]
                and i == req["victim"]
                and req["fault"]
                in {
                    "prepare": ["veto", "jam", "kill_recovery"],
                    "confirm": ["effect"],
                    "guarded": ["drift"],
                }[phase]
            )

            check(r["value"] == (0 if injected else expected), "Reading mismatch")
        elif event in (
            "round_ok",
            "intent_synced",
            "effect_confirmed",
            "monitor_ok",
            "released_all",
        ):
            check(len(seen) == len(peers) and j in held, "Incomplete quorum")

            expected = {
                "round_ok": ("prepare", "prepare"),
                "intent_synced": ("prepare", "armed"),
                "effect_confirmed": ("confirm", "guarded"),
                "monitor_ok": ("guarded", "guarded"),
                "released_all": ("guarded", "done"),
            }

            check((prev, phase) == expected[event], "Invalid transition")
            check(
                decision == r["checked_ns"]
                and decision < epoch[j] + job["lease"] * 10**6,
                "Round deadline",
            )

            certify(job, seen, r["checked_ns"], pre=prev == "prepare", search=False)
            epoch[j] = r["stamp_ns"] if event == "effect_confirmed" else r["checked_ns"]
            check(
                all(
                    p["minimum" if prev == "prepare" else "post"]
                    <= seen[i]["value"]
                    <= p["maximum"]
                    for i, p in enumerate(peers)
                ),
                "Out-of-range vote",
            )

            check(
                sum(seen[i]["value"] * p["weight"] for i, p in enumerate(peers))
                >= job["capacity"],
                "Lost support",
            )

            if event == "effect_confirmed":
                guard[j] = r["stamp_ns"]
            if event == "released_all":
                check(
                    r["checked_ns"] - guard[j] >= job["monitor"] * 10**6,
                    "Premature release",
                )
                held.remove(j)
            elif event == "intent_synced":
                check(rounds[j] == job["rounds"], "Missing prepare rounds")
                if req["fault"] in WORKERS:
                    check("sync_pending" in events[j], "Worker bypass")
            else:
                seen.clear()
                rounds[j] += 1
        elif event == "dispatch_once":
            check(
                prev == "armed" and phase == "sent" and j not in grants and j in held,
                "Duplicate or unauthorized command",
            )
            certs[str(j)] = certify(job, seen, r["stamp_ns"])
            check(stamp == decision == r["checked_ns"], "Dispatch check missing")
            issued[j] = r["stamp_ns"]
            grants.add(j)
        elif event == "kill_before_proof":
            check(
                prev == phase == "sent"
                and len(servers) == 2
                and issued[j]
                <= plant[j]["applied_ns"]
                <= decision
                < issued[j] + job["budget"] * 10**6,
                "Crash position",
            )
        elif event == "await_effect":
            check(prev == "sent" and phase == "confirm", "Missing command")

            check(
                0 < r["ack_ns"] - issued[j] < job["budget"] * 10**6
                and issued[j]
                <= plant[j]["applied_ns"]
                <= r["ack_ns"]
                == decision
                <= stamp
                and not (req["fault"] == "kill" and j == req["target"]),
                "Late driver reply",
            )

            epoch[j] = r["stamp_ns"]
            seen.clear()
            rounds[j] += 1
        elif phase == "recover":
            check(
                prev in ("prepare", "armed", "sent", "confirm", "guarded")
                and j in held,
                "Unowned recovery",
            )

            allowed = {
                "prepare": {
                    "replay",
                    "wrong_fence",
                    "vote_no",
                    "stale",
                    "silence",
                    "margin",
                    "capacity",
                },
                "armed": {"margin", "stale", "capacity"},
                "sent": {"actuator_timeout"},
                "confirm": {"bad_effect", "stale", "silence", "margin", "capacity"},
                "guarded": {"invariant", "stale", "silence", "margin", "capacity"},
            }

            check(
                event == "unknown_outcome" if j in restored else event in allowed[prev],
                "Invalid recovery reason",
            )

            if event in ("margin", "capacity", "stale") and not (
                event == "stale"
                and req["fault"] == "stale"
                and j == req["target"]
                and prev == "prepare"
            ):
                # During monitoring the broker also checks the last complete
                # measurements as individual peers replace their observations.
                pre = prev in ("prepare", "armed")
                readings = latest[j] if prev == "guarded" else seen
                check(len(readings) == len(peers), "No quorum for projection")
                capacity = 0
                failed = None

                for i, p in enumerate(peers):
                    age = decision - readings[i]["stamp_ns"]
                    if age >= job["lease"] * 10**6:
                        failed = "stale"
                        break
                    horizon = age + (job["budget"] * 10**6 if pre else 0)
                    value = readings[i]["value"]
                    floor = floor_value(value - p["error"], p["loss"], horizon)
                    if floor < p["minimum" if pre else "post"] or value > p["maximum"]:
                        failed = "margin"
                        break
                    capacity += floor * p["weight"]

                if not failed and capacity < job["capacity"]:
                    failed = "capacity"
                check(
                    failed == event, "Projection failure not supported by observations"
                )

            if event == "actuator_timeout":
                check(
                    decision >= issued[j] + job["budget"] * 10**6,
                    "Early action timeout",
                )

            if event == "silence":
                check(decision >= epoch[j] + job["lease"] * 10**6, "Early silence")
            if event in ("vote_no", "bad_effect", "invariant"):
                check(
                    any(
                        not p["minimum" if prev == "prepare" else "post"]
                        <= seen[i]["value"]
                        <= p["maximum"]
                        for i, p in enumerate(peers)
                        if i in seen
                    ),
                    "No failed vote",
                )

            if event in ("replay", "wrong_fence"):
                check(
                    j == req["target"]
                    and req["fault"]
                    == ("fence" if event == "wrong_fence" else "replay"),
                    "Unexplained protocol fault",
                )

            recovered[j] = stamp
            reasons[j] = event
        elif phase in ("locked", "safe"):
            check(
                prev == "recover"
                and event
                in (
                    ["compensated"]
                    if phase == "safe"
                    else ["recovery_interrupted", "feedback_timeout"]
                ),
                "Recovery order",
            )

            if event == "recovery_interrupted":
                check(j in restored, "No interrupted recovery")
            else:
                check(
                    (decision < recovered[j] + job["recovery"] * 10**6)
                    == (phase == "safe"),
                    "Feedback deadline",
                )

            if phase == "safe":
                check(
                    plant[j]["secured"] == job["mask"]
                    and recovered[j] < plant[j]["secured_ns"] <= decision,
                    "Missing secure feedback",
                )
        elif phase == "denied":
            check(
                prev == "wait" and event in ("restart_cancel", "interlocked"),
                "Unexpected denial",
            )
            check((j in restored) == (event == "restart_cancel"), "Denial cause")

            if event == "interlocked":
                check(
                    any(
                        state[k] in ("safe", "locked", "recover")
                        and jobs[k]["mask"] & job["mask"]
                        for k in held
                    ),
                    "No interlock",
                )

            reasons[j] = event
        else:
            raise ValueError("Unknown event")
        check(
            r["round"] == rounds[j] and r["votes"] == sum(1 << i for i in seen),
            "Round or vote history lost",
        )
        state[j] = phase

    check(
        len(set(tokens.values())) == len(jobs) and wal == complete[0]["records"],
        "Incomplete ledger",
    )
    pulse_history(rows)
    check_pulses(complete[0], servers[-1], last_log)

    for j in ids:
        check_application(
            jobs[j],
            plant[j],
            events[j],
            req["fault"] if j == req["target"] else "clean",
        )

        check(state[j] in ("done", "safe", "locked", "denied"), "Open job")
        check(
            plant[j]["applications"] == int(j in grants)
            or (
                j in grants
                and plant[j]["applications"] == 0
                and reasons[j] in ("actuator_timeout", "unknown_outcome")
            ),
            "Command / plant mismatch",
        )

    return {
        "final": state,
        "reasons": reasons,
        "peak": peak,
        "certificates": certs,
        "actors": len(actors),
        "elapsed": t,
    }


class Guest:
    def __init__(self, alias):
        check(re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]*", alias), "SSH alias")
        self.alias = alias
        data = (HERE / "arena").read_bytes()
        self.sha = hashlib.sha256(data).hexdigest()
        self.folder = "arena-" + self.sha[:16]
        self.os = self.remote("uname -a").decode().strip()
        check(self.os.startswith("QNX ") and "8.0" in self.os, "Expected QNX 8")
        self.remote(
            f"umask 077; mkdir -p {self.folder} && cd {self.folder} && cat > pending && chmod 700 pending && mv pending arena",
            data,
        )
        check(self.remote(f"cat {self.folder}/arena") == data, "Binary readback")

    def remote(self, cmd, data=b"", status=0):
        r = subprocess.run(
            [*ssh(self.alias), cmd],
            input=data,
            check=False,
            capture_output=True,
            timeout=24,
        )

        if r.returncode != status:
            raise OSError(
                f"Guest exit {r.returncode} {r.stderr.decode(errors='replace')[:200]}"
            )
        return r.stdout

    def run(self, req, emit=None):
        wire = compile_plan(req)
        trial = "run-" + secrets.token_hex(8)
        cmd = f"umask 077; cd {self.folder} && mkdir {trial} && cd {trial} && ../arena"
        rows = []

        with subprocess.Popen(
            [*ssh(self.alias), cmd], stdin=subprocess.PIPE, stdout=subprocess.PIPE
        ) as child:
            timeout = Timer(24, child.kill)
            timeout.start()

            try:
                child.stdin.write(wire)
                child.stdin.close()
                for line in child.stdout:
                    row = json.loads(line)
                    rows.append(row)
                    if emit:
                        emit(row)

                check(child.wait() == 0, "Trial aborted on guest")
            finally:
                timeout.cancel()
                if child.poll() is None:
                    child.kill()

        info = {
            "os": self.os,
            "binary": self.sha,
            "trial": trial,
            "request": req,
            "rows": rows,
        }

        return dict(**info, sha256=digest(info), report=audit(req, rows))


def validate(record):
    info = {k: record[k] for k in ("os", "binary", "trial", "request", "rows")}
    check(
        record["sha256"] == digest(info)
        and record["report"] == audit(info["request"], info["rows"]),
        "Record mismatch",
    )

    return record
