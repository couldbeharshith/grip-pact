"""Recreate the physics independently in Pa and verify QNX scheduler counters."""

import json
from itertools import product

from engine import check, compile_plan, request


def experiment(guest, folder):
    path = folder / "exploration.json"
    if guest:
        answer = json.loads(guest.remote(f"./{guest.folder}/arena --explore"))
        answer["binary"] = guest.sha
    else:
        answer = json.loads(path.read_bytes())

    check(
        (answer["sets"], answer["nodes"], answer["edges"], answer["leaves"])
        == (2401, 137863, 135462, 97059),
        "Reservation regression",
    )

    grid = []
    for rate, bias, action in product((240, 250, 260), (0, 1), (5, 20, 40)):
        good = unsupported = withheld = conservative = reclaimed = 0
        for leak in range(161, 481):
            support = rate * max(0, 400 + action - leak) <= 15000
            fresh = 80000 - rate * max(0, 405 - leak)
            retry = (
                fresh + 999
            ) // 1000 * 1000 + bias * 1000 - 2000 - 260 * action >= 65000

            for lag in range(80):
                good += support
                reading = 80000 - rate * max(0, 400 - lag - leak)
                reported = (reading + 999) // 1000 * 1000 + bias * 1000
                nominal = reported - 250 * (lag + action) >= 65000
                bounded = reported - 2000 - 260 * (lag + action) >= 65000
                unsupported += nominal and not support
                withheld += support and not nominal
                conservative += support and not bounded
                check(not bounded or support, "Unsupported bounded transfer")
                if not bounded and retry:
                    check(
                        rate * max(0, 405 + action - leak) <= 15000, "Unsupported retry"
                    )
                    reclaimed += 1

        grid.append(
            [
                rate,
                bias,
                action,
                good,
                unsupported,
                withheld,
                0,
                conservative,
                reclaimed,
            ]
        )

    check(grid == answer["grid"], "Pressure oracle disagrees with guest")
    if guest:
        path.write_text(json.dumps(answer, indent=1) + "\n", newline="\n")
    print(
        "97,059 scheduler paths. 460,800 pressure schedules. Column totals",
        list(map(sum, zip(*grid)))[3:],
    )


def restart_prefixes(guest):
    # Feed copies of every complete durable prefix into a fresh process.
    # Preserve the actual trial on disk. No command may be redelivered.
    req = request("bridge")
    trial = guest.run(req)["trial"]
    base = f"cd {guest.folder}/{trial} && "
    data = guest.remote(base + "cat ledger")
    check(len(data) == 6 * 32, "Journal format")

    for i, phase in enumerate(["denied", "safe", "safe", "safe", "safe", "done"], 1):
        guest.remote(
            base + f"mkdir prefix{i} && cat > prefix{i}/ledger", data[: i * 32]
        )
        raw = guest.remote(
            base + f"cd prefix{i} && ../../arena --recover", compile_plan(req)
        )
        rows = [json.loads(line) for line in raw.splitlines()]

        check(
            [r["state"] for r in rows if "event" in r][-1] == phase
            and all(
                r.get("applications", 0) == 0 and r.get("event") != "dispatch_once"
                for r in rows
            ),
            "Repeat after restart",
        )

    for name, bad in (
        ("torn", data[:-1]),
        ("corrupt", data[:8] + bytes([data[8] ^ 1]) + data[9:]),
    ):
        guest.remote(base + f"mkdir {name} && cat > {name}/ledger", bad)
        refusal = guest.remote(
            base + f"cd {name} && ../../arena --recover", compile_plan(req), 75
        )
        check(b"dispatch_once" not in refusal, "Damaged ledger dispatched")

    print(
        "All six durable prefixes recovered without dispatch. Torn and corrupt journals refused."
    )
