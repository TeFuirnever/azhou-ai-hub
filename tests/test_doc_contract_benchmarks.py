"""Tests for the doc-contract skill benchmark wiring suites."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = (
    "super-brainstorming",
    "super-frontend-design",
    "super-grill-me",
    "super-margin-sieve",
    "super-sounding-line",
)


class DocContractBenchmarksTest(unittest.TestCase):
    def test_doc_contract_benchmark_suites_check_and_help(self) -> None:
        has_node = bool(shutil.which("node"))
        for skill in SKILLS:
            with self.subTest(skill=skill):
                suite = ROOT / "benchmarks" / skill
                manifest = json.loads((suite / "manifest.json").read_text(encoding="utf-8"))
                self.assertEqual(1, manifest["schema_version"])
                self.assertEqual(skill, manifest["skill"])
                self.assertEqual("doc-contract", manifest["category"])
                self.assertTrue(manifest["wiring_only"])
                self.assertEqual("fixtures prove verifier wiring only", manifest["note"])

                script = suite / "benchmark.py"
                help_res = subprocess.run(
                    [sys.executable, str(script), "--help"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=15,
                    check=False,
                )
                self.assertEqual(0, help_res.returncode, help_res.stderr)
                self.assertRegex(help_res.stdout + help_res.stderr, r"(?i)\busage\b")

                check_res = subprocess.run(
                    [sys.executable, str(script), "check"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=60,
                    check=False,
                )
                self.assertEqual(0, check_res.returncode, check_res.stdout + check_res.stderr)
                payload = json.loads(check_res.stdout)
                self.assertEqual(1, payload["schema_version"])
                self.assertEqual(skill, payload["skill"])
                self.assertEqual("fixtures prove verifier wiring only", payload["note"])
                self.assertTrue(payload["valid"])
                self.assertEqual([], payload["errors"])
                self.assertRegex(payload["package_digest"], r"^[0-9a-f]{64}$")
                self.assertEqual(manifest["checks"], [item["name"] for item in payload["checks"]])
                for item in payload["checks"]:
                    self.assertIn(item["status"], ("passed", "skipped"))
                    self.assertTrue(item["detail"])
                if skill == "super-brainstorming":
                    by_name = {item["name"]: item for item in payload["checks"]}
                    expected_status = "passed" if has_node else "skipped"
                    self.assertEqual(expected_status, by_name["node_server_smoke"]["status"])
                    self.assertEqual(expected_status, by_name["server_help_safe"]["status"])


if __name__ == "__main__":
    unittest.main()
