"""Regression cases for an integrator's decision file."""

import json
from pathlib import Path
import tempfile
import unittest
from decision import HERE, custom
from reconcile import reconcile


class Decisions(unittest.TestCase):
    def test_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "cell.json"

            path.write_text(
                json.dumps(
                    dict(
                        csv="cell.csv",
                        rate=0,
                        threshold=20,
                        horizon_ms=40,
                        min_grants=1,
                    )
                )
            )

            for start, end, outcome in [
                (25, 25, "NO OBSERVED VIOLATION"),
                (10, 10, "INSUFFICIENT"),
                (25, 18, "REJECT"),
                (20, "19.99999999999999999999999999999", "REJECT"),
            ]:
                (path.parent / "cell.csv").write_text(
                    f"surface,elapsed_ns,suction\na,0,{start}\na,40000000,{end}\n"
                )
                self.assertEqual(custom(path)["disposition"], outcome)

    def test_clock(self):
        root = HERE / "witness-c"
        run = json.loads((root / "wafer-clean.json").read_bytes())
        raw = (root / "endpoint.csv").read_bytes()
        clock = dict(trial=run["trial"], offset_ns=0, uncertainty_ns=100)
        reconcile(run, raw, clock)

        for invalid in [
            dict(clock, trial="other"),
            dict(clock, uncertainty_ns=1000000),
            dict(clock, offset_ns=101),
        ]:
            with self.assertRaises(ValueError):
                reconcile(run, raw, invalid)

        with self.assertRaises(ValueError):
            reconcile(run, raw.split(b"secured")[0], clock)

    def test_binary(self):
        spec = json.loads((HERE / "example.json").read_bytes())
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "invalid.json"
            spec.update(
                csv=str(HERE / "medium.csv"),
                witness=str(HERE / "witness-c"),
                binary="0" * 64,
            )

            path.write_text(json.dumps(spec))
            with self.assertRaisesRegex(ValueError, "Arena binary"):
                custom(path)


if __name__ == "__main__":
    unittest.main()
