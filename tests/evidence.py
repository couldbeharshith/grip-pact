"""Run from the repository root with Python 3.11+ and no guest."""

import hashlib
import json
import sys
import unittest
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "tools"))
from audit import PROFILES, REASONS, verify
from sweep import check
from timing import summarize

data = root / "console" / "evidence"


class Evidence(unittest.TestCase):
    def test_sources(self):
        for line in (data / "sources.sha256").read_text().splitlines():
            expected, name = line.split("  ")
            content = (root / name).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(expected, hashlib.sha256(content).hexdigest(), name)

    def test_cases(self):
        for case in PROFILES:
            for fault in REASONS:
                with self.subTest(case=case, fault=fault):
                    run = verify(
                        json.loads((data / f"{case}-{fault}.json").read_bytes())
                    )
                    self.assertEqual((run["scenario"], run["fault"]), (case, fault))
                    run["events"][-1]["owner"] = "source"
                    with self.assertRaises(ValueError):
                        verify(run)

    def test_causal_order(self):
        run = json.loads((data / "wafer-clean.json").read_bytes())
        release, confirmation = run["events"][-2:]
        # Keep both samples within the modeled vacuum budget.
        release["input"]["age_ns"] = 2_000_000
        confirmation["input"]["values"][2] = 90
        confirmation["ns"] = release["ns"] + 20_000_000
        for delta in (0, 1_000_000):
            confirmation["input"]["age_ns"] = 20_000_000 + delta
            with self.assertRaises(ValueError):
                verify(run)

    def test_grid(self):
        grid = json.loads((root / "console/grid.json").read_bytes())
        self.assertEqual(
            check(grid),
            {"cases": 25600, "unsupported": [14320, 3160, 0], "withheld": [0, 0, 2679]},
        )
        grid["rows"][45][2] -= 1
        with self.assertRaises(ValueError):
            check(grid)

    def test_restart(self):
        journal = (data / "broker.txt").read_text()
        self.assertEqual(journal.count("transfer intent"), 1)
        self.assertIn("INTERLOCK", journal)
        self.assertIn("clamp confirmed", journal)

    def test_timing(self):
        for name in ("baseline", "loaded"):
            print(name, summarize((data / (name + ".jsonl")).read_bytes()))


if __name__ == "__main__":
    unittest.main()
