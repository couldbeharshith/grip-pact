"""Audit the measured-data experiment or repeat it on a QNX guest."""

import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys

from replay import read, evaluate, check
from transport import ssh

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXE = ROOT / "build/measured"
SOURCE = [
    "commission/suction.csv",
    "commission/extract.py",
    "commission/replay.py",
    "commission/measured.c",
    "commission/study.py",
    "testbed/protocol.h",
    "testbed/policy.c",
    "testbed/engine.py",
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fit(points):
    # Lowest integer loss rate with no lower-bound misses on this surface.
    lo, hi = -1, 1000
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if evaluate(points, mid * 10, 40, 200)[0][2]:
            lo = mid
        else:
            hi = mid

    check(not evaluate(points, hi * 10, 40, 200)[0][2], "No fit")
    return hi


def repeat(alias, wire):
    def run(cmd, data=b""):
        return subprocess.run(
            [*ssh(alias), cmd], input=data, capture_output=True, timeout=60, check=True
        ).stdout

    system = run("uname -a").decode().strip()
    check(system.startswith("QNX ") and "8.0" in system, "Expected QNX 8")
    folder = "signal-" + secrets.token_hex(8)
    binary = EXE.read_bytes()
    run(
        f"umask 077; mkdir {folder} && cat > {folder}/measured && chmod 700 {folder}/measured",
        binary,
    )
    check(run(f"cat {folder}/measured") == binary, "Deployment mismatch")
    return dict(
        os=system, binary=sha(binary), stdout=run(f"./{folder}/measured", wire).decode()
    )


def main():
    data = read(HERE / "suction.csv")
    check(len(data) == 10, "Missing surface")
    fitted = {name: fit(points) for name, points in data.items()}
    wire = [str(len(data))]
    expected = []

    for i, (name, points) in enumerate(data.items()):
        rate = max(value for key, value in fitted.items() if key != name)
        wire.append(f"{len(points)} {rate}")
        wire.extend(f"{t} {v}" for t, v in points)
        for loss in (0, 10, 100, rate):
            counts, _, _ = evaluate(points, loss * 10, 40, 200)
            expected.append([i, loss, *counts])
        print(name, "held-out rate", rate, "counts", counts)

    payload = ("\n".join(wire) + "\n").encode()
    path = HERE / "measured.json"
    sources = {
        file: sha((ROOT / file).read_bytes().replace(b"\r\n", b"\n")) for file in SOURCE
    }

    if len(sys.argv) == 2:
        record = dict(
            **repeat(sys.argv[1], payload), input_sha256=sha(payload), sources=sources
        )
    else:
        record = json.loads(path.read_bytes())

    check(
        sources == record["sources"] and sha(payload) == record["input_sha256"],
        "Study inputs changed",
    )
    check(
        [list(map(int, line.split())) for line in record["stdout"].splitlines()]
        == expected,
        "QNX comparison failed",
    )

    if len(sys.argv) == 2:
        path.write_text(json.dumps(record, indent=2) + "\n", newline="\n")
    for i, label in enumerate(
        ("unchanged", "10 units/s", "100 units/s", "leave-one-surface-out")
    ):
        print(label, list(map(sum, zip(*expected[i::4])))[2:])


if __name__ == "__main__":
    main()
