import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_decision import ledger


SCORER = Path(__file__).with_name("benchmark.py")


def declarations():
    plan = {
        "tasks": ["one", "two"],
        "threshold": 2,
        "rubric_sha256": "a" * 64,
        "protocol_sha256": "b" * 64,
        "hard_checks": {"one": ["scope", "test"], "two": ["scope"]},
    }
    data = json.dumps(plan).encode()
    digest = hashlib.sha256(data).hexdigest()
    runs = ledger(tuple(plan["tasks"]), {("one", "B"): 7, ("two", "B"): 7})
    for run in runs:
        run["hard_checks"] = dict.fromkeys(plan["hard_checks"][run["task"]], True)
        run["audit_receipt_sha256"] = hashlib.sha256(
            f"{run['task']}:{run['arm']}:{run['replicate']}".encode()
        ).hexdigest()
    return data, digest, {
        "tasks": plan["tasks"], "runs": runs, "plan_sha256": digest,
        "rubric_sha256": plan["rubric_sha256"],
    }


class FrozenDecisionTest(unittest.TestCase):
    def run_cli(self, plan, digest, book):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "plan.json").write_bytes(plan)
            (root / "ledger.json").write_text(json.dumps(book), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(SCORER), "score-frozen", str(root / "plan.json"),
                 digest, str(root / "ledger.json")],
                text=True, encoding="utf-8", capture_output=True,
            )

    def test_exact_frozen_plan_binding_and_bounded_claim(self):
        plan, digest, book = declarations()
        result = self.run_cli(plan, digest, book)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["selected"], "B")
        self.assertEqual(report["expected"], 18)
        self.assertEqual(report["plan_sha256"], digest)
        self.assertFalse(report["chronology_verified"])
        self.assertFalse(report["audit_verified"])

    def test_changed_plan_or_rubric_binding_rejected(self):
        plan, digest, book = declarations()
        self.assertNotEqual(self.run_cli(plan + b" ", digest, book).returncode, 0)
        book["rubric_sha256"] = "d" * 64
        self.assertNotEqual(self.run_cli(plan, digest, book).returncode, 0)

    def test_missing_or_conflicting_hard_check_rejected(self):
        plan, digest, book = declarations()
        del book["runs"][0]["hard_checks"]["scope"]
        self.assertNotEqual(self.run_cli(plan, digest, book).returncode, 0)
        plan, digest, book = declarations()
        book["runs"][0]["hard_checks"]["scope"] = False
        self.assertNotEqual(self.run_cli(plan, digest, book).returncode, 0)

    def test_unknown_audit_and_missing_trial_hold(self):
        plan, digest, book = declarations()
        book["runs"][0]["audit"] = "unknown"
        result = self.run_cli(plan, digest, book)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["outcome"], "hold")
        book["runs"].pop()
        result = self.run_cli(plan, digest, book)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["observed"], 17)

    def test_declared_hard_failure_blocks_higher_scores(self):
        plan, digest, book = declarations()
        row = next(row for row in book["runs"] if row["arm"] == "B")
        row["hard_checks"]["scope"] = False
        row["hard_pass"] = False
        result = self.run_cli(plan, digest, book)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["selected"], "C")

    def test_duplicate_plan_keys_and_receipt_shape_fail_closed(self):
        plan, _, book = declarations()
        plan = b'{"threshold": 2,' + plan[1:]
        digest = hashlib.sha256(plan).hexdigest()
        book["plan_sha256"] = digest
        self.assertNotEqual(self.run_cli(plan, digest, book).returncode, 0)
        plan, digest, book = declarations()
        book["runs"][0]["audit_receipt_sha256"] = "../private.json"
        self.assertNotEqual(self.run_cli(plan, digest, book).returncode, 0)

    def test_default_threshold_and_task_roster_cannot_change_after_binding(self):
        original, _, book = declarations()
        plan = json.loads(original)
        plan["threshold"] = 1
        data = json.dumps(plan).encode()
        digest = hashlib.sha256(data).hexdigest()
        book["plan_sha256"] = digest
        self.assertNotEqual(self.run_cli(data, digest, book).returncode, 0)
        plan, digest, book = declarations()
        book["tasks"].reverse()
        self.assertNotEqual(self.run_cli(plan, digest, book).returncode, 0)

    def test_legacy_score_cli_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.json"
            path.write_text(json.dumps({"tasks": ["task"], "runs": ledger()}), encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCORER), "score", str(path)],
                                    text=True, encoding="utf-8", capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["selected"], "C")
            self.assertNotIn("plan_sha256", report)

    def test_distinct_replicates_require_distinct_declared_audit_receipts(self):
        plan, digest, book = declarations()
        book["runs"][1]["audit_receipt_sha256"] = book["runs"][0]["audit_receipt_sha256"]
        result = self.run_cli(plan, digest, book)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Duplicate declared audit receipt", result.stderr)
