"""Map a held-out counterexample into two simulated QNX acceptance contracts."""

from copy import deepcopy
import json
from pathlib import Path
import sys

from replay import read, evaluate
from study import fit
from engine import UI, Guest, check, request, validate

HERE = Path(__file__).resolve().parent


def contracts():
    data = read(HERE / "suction.csv")
    surface = "grit-220"
    rate = 10 * max(fit(points) for name, points in data.items() if name != surface)
    _, worst, _ = evaluate(data[surface], rate, 40, 200)
    _, start, end, before, floor, after = worst
    check(after < 220 <= floor, "No counterexample at the challenge threshold")

    for error in (0, 10):
        req = deepcopy(request("wafer"))
        job = req["plan"]["jobs"][0]
        job.update(name="Signal challenge", budget=25)

        job["peers"][0].update(
            name="Recorded suction",
            unit="signal tenths",
            before=before,
            after=after,
            minimum=220,
            maximum=1000,
            post=220,
            loss=rate,
            error=error,
        )

        yield {
            "schema": 1,
            "surface": surface,
            "start_ns": start,
            "end_ns": end,
            "recorded_floor": floor,
            "request": req,
        }


def main():
    guest = Guest(sys.argv[1]) if len(sys.argv) > 1 else None
    binary = json.loads((UI / "records/exploration.json").read_bytes())["binary"]
    for i, case in enumerate(contracts()):
        path = HERE / f"challenge-{i}.json"
        if guest:
            saved = {"mapping": case, "run": guest.run(case["request"])}
        else:
            saved = json.loads(path.read_bytes())
        run = validate(saved["run"])

        check(
            saved["mapping"] == case
            and run["request"] == case["request"]
            and run["binary"] == binary,
            "Mapping or binary changed",
        )

        report = run["report"]
        plant = next(r for r in run["rows"] if "plant" in r)
        check(
            report["final"] == ["safe"]
            and report["reasons"] == [("bad_effect", "margin")[i]]
            and plant["applications"] == 1 - i
            and bool(report["certificates"]) == (i == 0),
            "Challenge result changed",
        )

        if guest:
            path.write_text(json.dumps(saved, indent=1) + "\n", newline="\n")
        print(
            path.name,
            report["reasons"][0],
            "applications",
            plant["applications"],
            "held",
            run["request"]["plan"]["resources"],
        )


if __name__ == "__main__":
    main()
