import copy
import json
from pathlib import Path
import tempfile
import unittest

from scripts import windows_ci_shards as shards


def receipt(slot, case):
    return {
        "schema": "azhou-hub.unit-tests.v1",
        "platform": "Windows-test",
        "python": "3.11.9",
        "tests_run": 1,
        "failures": 0,
        "errors": 0,
        "expected_failures": 0,
        "unexpected_successes": 0,
        "skipped": [{"id": case, "reason": "platform"}] if slot == "a" else [],
        "timing": {"wall_ns": 30, "modules": []},
        "shard": {"slot": slot, "sha": "test-head", "run": "90", "attempt": "2",
                  "inventory": ["case_a", "case_b"], "started": [case]},
    }


class WindowsCiShardsTest(unittest.TestCase):
    identity = ("test-head", "90", "2")

    def setUp(self):
        self.reports = {"a": receipt("a", "case_a"), "b": receipt("b", "case_b")}

    def test_compatibility_report_preserves_counts_and_skips(self):
        report = shards.combine(self.reports, self.identity)
        self.assertEqual(set(self.reports["a"]) - {"shard"}, set(report))
        self.assertEqual("azhou-hub.unit-tests.v1", report["schema"])
        self.assertEqual(2, report["tests_run"])
        self.assertEqual(self.reports["a"]["skipped"], report["skipped"])

    def test_invalid_receipts_cannot_pass(self):
        mutations = (
            lambda r: r.pop("a"),
            lambda r: r["a"]["shard"].update(attempt="1"),
            lambda r: r["a"]["shard"].update(run="91"),
            lambda r: r["b"]["shard"].update(sha="another-head"),
            lambda r: r["a"]["shard"].update(slot="b"),
            lambda r: r["a"].update(errors=1),
            lambda r: r["a"].update(skipped=r["a"]["skipped"] * 2),
            lambda r: r["b"]["shard"].update(started=["case_a"]),
            lambda r: r["a"]["shard"].update(inventory=["case_a"]),
            lambda r: r["b"].update(tests_run=2),
            lambda r: r["b"].update(platform="Linux"),
            lambda r: r["b"].update(timing=None),
        )
        for mutate in mutations:
            with self.subTest(case=mutations.index(mutate)):
                broken = copy.deepcopy(self.reports)
                mutate(broken)
                with self.assertRaises(ValueError):
                    shards.combine(broken, self.identity)

    def test_cannot_use_previous_attempt_when_current_is_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for slot, attempt in (("a", "2"), ("b", "1")):
                path = root / f"windows-shard-{attempt}-{slot}" / "report.json"
                path.parent.mkdir()
                path.write_text(json.dumps(self.reports[slot]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Re-run all jobs"):
                shards.read_reports(root, attempt="2")

    def test_modules_are_partitioned_and_unknown_module_is_kept(self):
        class Cases(unittest.TestCase):
            def test_one(self):
                pass

            def test_two(self):
                pass

        suite = unittest.defaultTestLoader.loadTestsFromTestCase(Cases)
        a, inventory_a = shards.select(suite, "a")
        b, inventory_b = shards.select(suite, "b")
        self.assertEqual(0, a.countTestCases())
        self.assertEqual(2, b.countTestCases())
        self.assertEqual(inventory_a, inventory_b)
        self.assertEqual(2, len(inventory_a))
