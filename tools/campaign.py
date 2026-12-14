"""Collect a complete target run in a new directory, preserving partial evidence."""

import datetime
import hashlib
import json
import re
import subprocess
import sys

from audit import PROFILES, REASONS, ROOT, verify
from transport import ssh


def remote(command):
    return subprocess.check_output([*ssh(sys.argv[1]), command], timeout=40)


def main():
    if len(sys.argv) != 2 or not re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", sys.argv[1]
    ):
        sys.exit("usage: python3 tools/campaign.py SSH_ALIAS")
    dest = (
        ROOT
        / "captures"
        / datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    )

    dest.mkdir(parents=True)
    system = remote("uname -a")
    (dest / "target.txt").write_bytes(system)
    if b"QNX" not in system or b"8.0" not in system or b"x86_64" not in system:
        sys.exit("Expected QNX 8.0 x86_64")
    (dest / "changes.txt").write_bytes(
        subprocess.check_output(["git", "status", "--short"], cwd=ROOT)
    )
    (dest / "revision.txt").write_bytes(
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT)
    )

    sources = [ROOT / "Makefile"] + sorted(
        p
        for d in ["src", "include", "tests", "tools"]
        for p in (ROOT / d).glob("*")
        if p.suffix in {".c", ".h", ".py"}
    )

    (dest / "sources.sha256").write_text(
        "".join(
            hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            + "  "
            + p.relative_to(ROOT).as_posix()
            + "\n"
            for p in sources
        )
    )

    folder = "gp-" + dest.name
    remote(f"umask 077; mkdir {folder}")
    for exe in ("grippact", "pact-test", "sweep", "broker", "load"):
        data = (ROOT / "build" / exe).read_bytes()
        path = folder + "/" + exe

        subprocess.run(
            [
                *ssh(sys.argv[1]),
                f"umask 077; cat > {path} && chmod 700 {path}",
            ],
            input=data,
            check=True,
            timeout=30,
        )

        if remote("cat " + path) != data:
            sys.exit("Deployment mismatch")
    (dest / "native.txt").write_bytes(remote(f"./{folder}/pact-test"))
    proof = remote(
        f"cd {folder} && ./broker && (./broker; test $? -eq 3) && cat W17.claim"
    )
    if proof.count(b"transfer intent") != 1 or b"INTERLOCK" not in proof:
        sys.exit("restart proof failed")
    (dest / "broker.txt").write_bytes(proof)
    grid = remote(f"./{folder}/sweep")
    from sweep import check

    print(check(json.loads(grid)))
    (dest / "sweep.data").write_bytes(grid)
    for case in PROFILES:
        for fault in REASONS:
            raw = remote(f"./{folder}/grippact {case} {fault}")
            path = dest / f"{case}-{fault}.json"
            path.write_bytes(raw)
            run = verify(json.loads(raw))
            if (case, fault) != (run["scenario"], run["fault"]):
                sys.exit("Wrong scenario")
            print(path.name, run["events"][-1]["state"], flush=True)

    from timing import summarize

    for name, command in [("baseline", "./grippact wafer stall"), ("loaded", "./load")]:
        batch = remote(
            f"cd {folder} && for i in 1 2 3 4 5 6 7 8 9 10; do {command} || exit 2; done"
        )
        (dest / (name + ".jsonl")).write_bytes(batch)
        print(name, summarize(batch), flush=True)

    files = sorted(dest.iterdir()) + [
        ROOT / "build" / f for f in ("grippact", "pact-test", "sweep", "broker", "load")
    ]
    (dest / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT).as_posix()}\n"
            for p in files
        )
    )

    print(dest)


if __name__ == "__main__":
    main()
