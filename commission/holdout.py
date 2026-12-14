"""Test a fixed low-dynamics fit on separately selected medium-dynamics runs."""

import argparse
import csv
import io
import json
import sys
import zipfile

import extract
from study import HERE, check, evaluate, fit, read, repeat, sha

PLAN = HERE / "holdout-plan.json"
DATA = HERE / "medium.csv"
RESULT = HERE / "holdout.json"


def subset(archive, suffix):
    # Reuse the exact plot reader and the same time and signal transformations.
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["surface", "elapsed_ns", "suction"])
    extract.SUFFIX = suffix

    with zipfile.ZipFile(archive) as z:
        names = sorted(
            n
            for n in z.namelist()
            if n.startswith("fera_piab/dynamic_test/") and n.endswith(suffix)
        )

        check(len(names) == 10, "Expected ten medium trials")
        for name in names:
            extract.extract(name, z.read(name), writer)
    return buf.getvalue().encode()


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", help="Verify CSV against the original ZIP")
    parser.add_argument(
        "--guest", help="Repeat on QNX and replace the comparison result"
    )
    args = parser.parse_args()
    compare(args.archive, args.guest)


def compare(archive=None, guest=None, log=print):
    plan = json.loads(PLAN.read_bytes())
    raw = DATA.read_bytes().replace(b"\r\n", b"\n")
    if archive:
        check(subset(archive, plan["suffix"]) == raw, "Source extraction mismatch")
    train = read(HERE / "suction.csv")
    test = read(DATA)
    check(set(train) == set(test) and len(test) == 10, "Unmatched surfaces")
    rate = max(fit(points) for points in train.values())
    check(
        (rate, plan["rate"], plan["threshold"], plan["error"], plan["horizon_ms"])
        == (42, 42, 20, 0, 40),
        "Frozen contract changed",
    )

    wire = [str(len(test))]
    expected = []
    stats = {r: [] for r in [*plan["comparators"], rate]}
    for i, (name, points) in enumerate(test.items()):
        wire.append(f"{len(points)} {rate}")
        wire.extend(f"{t} {v}" for t, v in points)

        # The existing QNX binary always includes 10 as an extra comparison.
        for loss in (0, 10, 100, rate, 35):
            counts, _, eligible = evaluate(points, loss * 10, 40, 200)
            if loss != 35:
                expected.append([i, loss, *counts])
            if loss in stats:
                stats[loss].append(counts)
            if loss == rate:
                log(name, "eligible", eligible, "counts", counts)

    payload = ("\n".join(wire) + "\n").encode()
    pins = {
        "plan": sha(PLAN.read_bytes().replace(b"\r\n", b"\n")),
        "csv": sha(raw),
        "wire": sha(payload),
    }

    if guest:
        record = dict(**repeat(guest, payload), pins=pins)
    else:
        record = json.loads(RESULT.read_bytes())

    check(
        record["pins"] == pins
        and record["binary"]
        == json.loads((HERE / "measured.json").read_bytes())["binary"],
        "Different binary or holdout input",
    )

    check(
        [list(map(int, line.split())) for line in record["stdout"].splitlines()]
        == expected,
        "Held-out C and Python counts disagree",
    )

    if guest:
        RESULT.write_text(json.dumps(record, indent=2) + "\n", newline="\n")
    for loss, results in stats.items():
        log(
            loss,
            list(map(sum, zip(*results))),
            "trials with misses",
            sum(bool(t[2]) for t in results),
        )

    return plan, record, list(map(sum, zip(*stats[rate])))


if __name__ == "__main__":
    run()
