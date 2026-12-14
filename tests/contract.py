"""Exercise the semantic auditor independently of the record checksum."""

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "testbed"))
from engine import UI, audit, compile_plan, validate, digest


def load(fault, scene="bridge"):
    return validate(json.loads((UI / "records" / f"{scene}-{fault}.json").read_bytes()))


def event(rows, name):
    return next(row for row in rows if row.get("event") == name)


class ContractTests(unittest.TestCase):
    def test_every_single_row_deletion(self):
        count = 0
        for path in sorted((UI / "records").glob("*-*.json")):
            run = validate(json.loads(path.read_bytes()))
            rows = run["rows"]

            for i in range(len(rows)):
                with (
                    self.subTest(trial=path.stem, index=i),
                    self.assertRaises(ValueError),
                ):
                    audit(run["request"], rows[:i] + rows[i + 1 :])

                count += 1
        print(count, "single-row deletions rejected without using a digest")

    def test_units_after_import(self):
        record = load("clean")
        req = record["request"]
        peers = req["plan"]["jobs"][0]["peers"]
        self.assertEqual(sum(p["weight"] for p in peers), 2)
        compile_plan(req)
        peers[3]["weight"] = 1
        req["plan"]["jobs"][0]["capacity"] = 150
        with self.assertRaisesRegex(ValueError, "identical units"):
            audit(req, record["rows"])
        for p in peers:
            p["weight"] = 0
        with self.assertRaisesRegex(ValueError, "contributor"):
            compile_plan(req)

    def test_death_sequence(self):
        run = load("kill", "swarm")
        for row in run["rows"]:
            if row.get("event") in ("kill_before_proof", "restore") or "killed" in row:
                rows = run["rows"].copy()
                rows.remove(row)
                with self.assertRaises(ValueError):
                    audit(run["request"], rows)

        rows = run["rows"]
        i = rows.index(event(rows, "kill_before_proof"))
        rows[i], rows[i + 1] = rows[i + 1], rows[i]
        with self.assertRaises(ValueError):
            audit(run["request"], rows)

    def test_deadlines(self):
        for fault, start, stop, field in (
            ("slow", "dispatch_once", "actuator_timeout", "budget"),
            ("freeze", "reserved_all", "silence", "lease"),
            ("jam", "vote_no", "feedback_timeout", "recovery"),
        ):
            run = load(fault)
            req = run["request"]

            for offset in (-1, 0, 1):
                rows = deepcopy(run["rows"])
                deadline = (
                    event(rows, start)["stamp_ns"]
                    + req["plan"]["jobs"][0][field] * 10**6
                )
                event(rows, stop)["decision_ns"] = deadline + offset

                with self.subTest(fault=fault, offset=offset):
                    if offset < 0:
                        with self.assertRaises(ValueError):
                            audit(req, rows)
                    else:
                        audit(req, rows)

    def test_ack_boundary(self):
        run = load("clean")
        rows = run["rows"]
        req = run["request"]
        ack = event(rows, "await_effect")
        deadline = (
            event(rows, "dispatch_once")["stamp_ns"]
            + req["plan"]["jobs"][0]["budget"] * 10**6
        )
        # Shift the suffix as a unit to keep later confirmations causal.
        original = ack["ack_ns"]
        delta = deadline - 1 - original

        for r in rows[rows.index(ack) :]:
            if "event" not in r:
                continue
            for key in ("decision_ns", "log_ns", "stamp_ns", "ack_ns", "checked_ns"):
                if r[key] >= original:
                    r[key] += delta
            r["us"] = r["log_ns"] // 1000

        # Keep callback history aligned with the new end of the trace.
        summary = next(r for r in rows if "complete" in r)
        pulses = summary["pulse_ns"]
        summary["pulse_ns"] = [t + delta if t >= original else t for t in pulses]
        times = summary["pulse_ns"]
        summary["max_gap_us"] = max(b - a for a, b in zip(times, times[1:])) // 1000
        audit(req, rows)
        for offset in (0, 1):
            ack["decision_ns"] = ack["ack_ns"] = deadline + offset
            with self.assertRaisesRegex(ValueError, "Late driver reply"):
                audit(req, rows)

    def test_recovery_cause(self):
        for fault, original, fake in (
            ("late", "capacity", "margin"),
            ("slow", "actuator_timeout", "silence"),
            ("jam", "vote_no", "unknown_outcome"),
        ):
            run = load(fault)
            event(run["rows"], original)["event"] = fake
            with self.assertRaises(ValueError):
                audit(run["request"], run["rows"])

    def test_application_deadline(self):
        run = load("slow")
        rows = run["rows"]
        req = run["request"]
        plant = next(r for r in rows if "plant" in r)
        deadline = (
            event(rows, "dispatch_once")["stamp_ns"]
            + req["plan"]["jobs"][0]["budget"] * 10**6
        )
        # Use an uninstrumented timeout for the exact deadline comparison.
        from engine import check_application

        plant.update(
            injection=0, stall_begin_ns=0, stall_end_ns=0, rejection=0, rejected_ns=0
        )
        events = {r["event"]: r for r in rows if "event" in r}

        for offset in (-1, 0, 1):
            plant["applied_ns"] = deadline + offset
            if offset < 0:
                check_application(req["plan"]["jobs"][0], plant, events, "clean")
            else:
                with self.assertRaisesRegex(ValueError, "outside grant"):
                    check_application(req["plan"]["jobs"][0], plant, events, "clean")

    def test_rehashed_mutations(self):
        for fault, mutation in (
            ("slow", "application"),
            ("driver_stall", "label"),
            ("sync_stall", "pulse"),
            ("driver_stall", "marker"),
        ):
            run = load(fault)
            rows = run["rows"]
            plant = next(r for r in rows if "plant" in r)

            if mutation == "application":
                plant["applied_ns"] = event(rows, "compensated")["log_ns"] - 1
            elif mutation == "label":
                run["request"]["fault"] = "slow"
            elif mutation == "marker":
                plant["injection"] = 0
            else:
                next(r for r in rows if "complete" in r)["max_gap_us"] = 1

            run["sha256"] = digest(
                {k: run[k] for k in ("os", "binary", "trial", "request", "rows")}
            )
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate(run)

    def test_crash_markers(self):
        for fault, marker in (
            ("kill_before_write", "kill_before_write"),
            ("kill_armed", "kill_before_dispatch"),
            ("kill_recovery", "kill_in_recovery"),
        ):
            run = load(fault)
            rows = run["rows"]
            rows.remove(event(rows, marker))
            with self.assertRaises(ValueError):
                audit(run["request"], rows)

    def test_exported_witnesses(self):
        here = Path(__file__).resolve().parents[1] / "commission"
        sys.path.insert(0, str(here))
        from witness import materialize

        for suffix, error, reason in (("a", 0, "bad_effect"), ("b", 10, "margin")):
            folder = here / f"witness-{suffix}"
            case = materialize(
                here / "suction.csv",
                "grit-220",
                35,
                40,
                22,
                25,
                error,
                "signal",
                reason,
            )

            self.assertEqual(case, json.loads((folder / "mapping.json").read_bytes()))
            self.assertEqual(
                case["request"]["plan"], json.loads((folder / "plan.json").read_bytes())
            )
            self.assertEqual(
                {"wafer-clean": case["expect"]},
                json.loads((folder / "suite.json").read_bytes()),
            )
            run = validate(json.loads((folder / "wafer-clean.json").read_bytes()))
            self.assertEqual(case["request"], run["request"])
            self.assertEqual(load("clean")["binary"], run["binary"])

    def test_ambiguous_suite(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "commission"))
        from check import strict_json

        for body in (
            '{"a":{"final":["safe"]},"a":{"final":["done"]}}',
            '{"a":{"applications":[1],"applications":[0]}}',
        ):
            with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
                strict_json(body)

    def test_truncated_pulse_prefix(self):
        run = load("sync_stall", "swarm")
        summary = next(r for r in run["rows"] if "complete" in r)
        original = summary["pulse_ns"]
        cut = max(range(1, len(original)), key=lambda i: original[i] - original[i - 1])
        times = original[cut:]
        summary.update(
            ticks=len(times) - 1,
            pulse_ns=times,
            max_gap_us=max(b - a for a, b in zip(times, times[1:])) // 1000,
        )

        run["sha256"] = digest(
            {k: run[k] for k in ("os", "binary", "trial", "request", "rows")}
        )
        with self.assertRaisesRegex(ValueError, "Timer setup"):
            validate(run)

    def test_driver_receipt(self):
        for fault in ("clean", "slow"):
            run = load(fault)
            rows = run["rows"]
            next(r for r in rows if "plant" in r)["applied_ns"] = (
                event(rows, "dispatch_once")["stamp_ns"] + 1
            )
            run["sha256"] = digest(
                {k: run[k] for k in ("os", "binary", "trial", "request", "rows")}
            )
            with self.assertRaises(ValueError):
                validate(run)

    def test_controller_history(self):
        here = Path(__file__).resolve().parents[1] / "commission"
        sys.path.insert(0, str(here))
        from reconcile import reconcile

        run = load("slow")
        raw = (here / "history/bridge-slow.csv").read_bytes()
        reconcile(run, raw)
        for bad in (
            raw.replace(b"applied", b"expired"),
            raw.split(b"end,")[0],
            raw.replace(b"applied", b"applied,0"),
            (here / "history/bridge-driver_stall.csv").read_bytes(),
        ):
            with self.assertRaises(ValueError):
                reconcile(run, bad)

    def test_endpoint_evidence(self):
        for fault, field in (
            ("slow", "secured_ns"),
            ("slow", "rejected_ns"),
            ("driver_stall", "rejection"),
            ("kill", "endpoint"),
        ):
            run = load(fault)
            next(r for r in run["rows"] if "plant" in r)[field] = 0
            with self.assertRaises(ValueError):
                audit(run["request"], run["rows"])

    def test_strict_pulse_limit(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "commission"))
        from check import evaluate

        run = load("clean")
        summary = next(r for r in run["rows"] if "complete" in r)
        times = summary["pulse_ns"]
        largest = max(b - a for a, b in zip(times, times[1:]))
        # Translate the suffix to make the largest interval exactly one ns
        # longer than an integer microsecond without changing any job event.
        i = next(i for i in range(1, len(times)) if times[i] - times[i - 1] == largest)
        limit = largest // 1000 + 1
        times[i:] = [t + (limit * 1000 + 1 - largest) for t in times[i:]]
        summary["max_gap_us"] = limit
        run["sha256"] = digest(
            {k: run[k] for k in ("os", "binary", "trial", "request", "rows")}
        )
        self.assertTrue(evaluate(run, {"max_gap_us": limit})["errors"])
        self.assertFalse(evaluate(run, {"max_gap_us": limit + 1})["errors"])

    def test_ambiguous_signal(self):
        import tempfile

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "commission"))
        from replay import read

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "probe.csv"
            for data in (
                "surface,elapsed_ns,suction,suction\nx,0,25,25\nx,40000000,15,25",
                "surface,elapsed_ns,suction\nx,0,25\nx,40000000,25,15",
                "surface,elapsed_ns,suction\nx,0,25\nx,40000000,NaN",
                "surface,elapsed_ns,suction\n,0,25\n,40000000,25",
            ):
                path.write_text(data)
                with self.assertRaises(ValueError):
                    read(path)

    def test_decision_package(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "commission"))
        from decision import review
        import tempfile
        import shutil

        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp) / "case"
            shutil.copytree(
                Path(__file__).resolve().parents[1] / "commission/witness-c", case
            )

            for name in (
                "mapping.json",
                "plan.json",
                "suite.json",
                "wafer-clean.json",
                "endpoint.csv",
            ):
                file = case / name
                original = file.read_bytes()
                file.write_bytes(
                    original.replace(b"238", b"237") if name == "plan.json" else b"{}"
                )
                with self.assertRaises((ValueError, KeyError)):
                    review(case)
                file.write_bytes(original)

    def test_eligible_refusal(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "commission"))
        from replay import evaluate

        counts, _, eligible = evaluate([(0, 201), (40_000_000, 205)], 100, 40, 200)
        self.assertEqual((counts, eligible), ((1, 0, 0, 0, 1), 1))

    def test_intent_order(self):
        run = load("clean")
        rows = run["rows"]
        event(rows, "intent_synced")["stamp_ns"] = (
            event(rows, "dispatch_once")["stamp_ns"] + 100
        )
        with self.assertRaises(ValueError):
            audit(run["request"], rows)


if __name__ == "__main__":
    unittest.main()
