"""Run the complete offline evidence check with Python 3.11+."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = (
    ("testbed/verify.py", 0),
    ("tests/contract.py", 0),
    ("tests/evidence.py", 0),
    ("tests/scale.py", 0),
    ("tests/comparison.py", 0),
    ("commission/study.py", 0),
    ("commission/holdout.py", 0),
    ("commission/challenge.py", 0),
    ("commission/reconcile.py", 0),
    ("commission/decision.py", 0),
    ("commission/decision.py --require-fit", 1),
    (
        "commission/check.py commission/witness-a/suite.json --records commission/witness-a",
        0,
    ),
    (
        "commission/check.py commission/witness-b/suite.json --records commission/witness-b",
        0,
    ),
    ("commission/isolation.py", 0),
    ("commission/latency.py", 0),
    ("commission/replay.py --threshold 50000 --require-bound", 2),
    ("commission/check.py commission/acceptance.json", 0),
    ("commission/check.py commission/assumptions.json", 1),
    ("commission/replay.py --rate 35 --require-bound", 1),
)


def main():
    for command, expected in CASES:
        result = subprocess.run(
            [sys.executable, "-X", "utf8", *command.split()],
            cwd=ROOT,
            check=False,
            capture_output=True,
            encoding="utf-8",
        )

        valid = result.returncode == expected and "Traceback" not in result.stderr
        if "decision.py" in command:
            valid &= "REJECT" in result.stdout and "REGRESSION PASS" in result.stdout
        if "assumptions" in command:
            valid &= [
                line.split()[1]
                for line in result.stdout.splitlines()
                if line.startswith("FAIL ")
            ] == ["bridge-slow", "bridge-kill", "swarm-sync_stall"]

        if "--threshold 50000" in command:
            valid &= "Insufficient coverage" in result.stdout
        elif "--require-bound" in command:
            valid &= "ALL 62685 50024 5 0 469" in result.stdout
        if not valid:
            sys.exit(f"{command} failed\n{result.stdout}\n{result.stderr}")
        print("PASS", command, "(expected rejection)" if expected else "", flush=True)


if __name__ == "__main__":
    main()
