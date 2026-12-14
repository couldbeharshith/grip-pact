"""Two-clock experiment with a durable host-side surrogate controller."""

import json, secrets, sqlite3, subprocess, sys, time
from check import check, strict_json
from study import HERE, ROOT, sha, ssh


def sources():
    return {
        name: sha((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
        for name in [
            "src/pact.c",
            "include/grippact.h",
            "commission/link.c",
            "commission/link.py",
        ]
    }


def capture(alias):
    binary = (ROOT / "build/link").read_bytes()
    session = secrets.token_hex(12)
    name = "link-" + session
    guest = ssh(alias)

    reply = subprocess.run(
        [*guest, f"umask 077; cat > {name} && chmod 700 {name} && cat {name}"],
        input=binary,
        capture_output=True,
        check=True,
    )

    check(reply.stdout == binary, "Deployment mismatch")
    db = ROOT / "captures" / (name + ".sqlite")
    db.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(db)
    con.execute("PRAGMA synchronous=FULL")
    con.execute(
        "CREATE TABLE effects(session TEXT, token INTEGER PRIMARY KEY, at_ns INTEGER)"
    )
    runs = []

    for mode in ["late_ack", "late_receipt"] * 3:
        token = secrets.randbits(62) + 1
        with subprocess.Popen(
            [*guest, "./" + name], stdin=subprocess.PIPE, stdout=subprocess.PIPE
        ) as proc:

            def send(b):
                proc.stdin.write(b)
                proc.stdin.flush()

            def receive():
                return proc.stdout.readline().decode().strip()

            send(f"{token}\n".encode())
            pairs = []
            for _ in range(8):
                ping = receive()
                stamp = time.monotonic_ns()
                send(b"P")
                pairs.append([ping, stamp, receive()])

            grant = receive()
            check(grant.startswith(f"grant {token} "), "No authority")
            if mode == "late_receipt":
                time.sleep(0.075)
            receipt = time.monotonic_ns()
            lo, hi = bounds(pairs)
            issued = int(grant.split()[2])

            if receipt + hi < issued + 40000000 and receipt + lo >= issued:
                # Model effect at receipt. Durable counter is committed before ACK.
                with con:
                    con.execute(
                        "INSERT INTO effects VALUES(?,?,?)", (session, token, receipt)
                    )

            if mode == "late_ack":
                time.sleep(0.075)
            send(b"A")
            overrun = receive()
            locked = receive()
            check(proc.wait(timeout=5) == 0, "Guest did not lock")

            runs.append(
                dict(
                    mode=mode,
                    token=token,
                    session=session,
                    pairs=pairs,
                    grant=grant,
                    receipt=receipt,
                    overrun=overrun,
                    locked=locked,
                )
            )

    con.close()
    with sqlite3.connect(db) as con:
        effects = con.execute("SELECT * FROM effects ORDER BY at_ns").fetchall()
    return dict(
        session=session,
        binary=sha(binary),
        sources=sources(),
        runs=runs,
        effects=[list(row) for row in effects],
    )


def bounds(pairs):
    check(len(pairs) == 8, "Incomplete calibration")
    lo, hi = [], []
    prev = 0

    for ping, stamp, pong in pairs:
        a, b = int(ping.split()[1]), int(pong.split()[1])
        check(
            ping == f"ping {a}" and pong == f"pong {b}" and prev < a < b,
            "Invalid clock exchange",
        )
        prev = b
        lo.append(a - stamp)
        hi.append(b - stamp)

    check(max(lo) <= min(hi), "Clock discontinuity")
    return max(lo), min(hi)


def audit(data, log=print):
    check(data["sources"] == sources(), "Source mismatch")
    runs = data["runs"]
    check(len({r["token"] for r in runs}) == 6, "Repeated or missing token")
    expected = []

    for r, mode in zip(runs, ["late_ack", "late_receipt"] * 3, strict=True):
        check(r["mode"] == mode and r["session"] == data["session"], "Session reset")
        lo, hi = bounds(r["pairs"])
        token = r["token"]
        grant = int(r["grant"].split()[2])
        _, start, finish = r["overrun"].split()
        start, finish = int(start), int(finish)
        locked = int(r["locked"].split()[1])

        check(
            r["grant"] == f"grant {token} {grant}"
            and r["locked"] == f"locked {locked}"
            and r["overrun"].startswith("overrun ")
            and int(r["pairs"][-1][2].split()[1]) < start <= grant
            and finish >= start + 40000000
            and locked >= finish + 50000000,
            "Invalid guest result",
        )

        a, b = r["receipt"] + lo - start, r["receipt"] + hi - start
        check(grant - start <= a <= b < finish - start, "Outside callback")
        if mode == "late_ack":
            check(b < 40000000, "Ambiguous effect")
            expected.append([r["session"], token, r["receipt"]])
        else:
            check(a >= 40000000, "Ambiguous expiry")

        log(
            mode,
            round(a / 1e6, 3),
            round(b / 1e6, 3),
            "ms | return",
            round((finish - start) / 1e6, 3),
            "ms | LOCKED",
        )

    check(data["effects"] == expected, "Controller counter mismatch")


if __name__ == "__main__":
    path = HERE / "link.json"
    live = len(sys.argv) == 2
    data = capture(sys.argv[1]) if live else strict_json(path.read_bytes())
    audit(data)

    for mutate in ["reset", "drift", "loss"]:
        copy = json.loads(json.dumps(data))
        row = copy["runs"][0]
        if mutate == "reset":
            row["session"] = "another"
        elif mutate == "drift":
            row["pairs"][-1][1] += 100000000
        else:
            copy["effects"].pop()

        try:
            audit(copy,lambda *args:None)
        except ValueError:
            continue
        raise ValueError("Accepted " + mutate)

    if live:
        path.write_text(json.dumps(data, indent=2) + "\n", newline="\n")
